from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests
from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.keys import Keys
from urllib3.exceptions import MaxRetryError

from nodis_app.models import AlertRecipient, PriceAlert, PriceAlertDelivery
from nodis_app.views import PORTFOLIO_PRICE_CACHE_KEY, NEPSE_STALE_CACHE_SUFFIX, evaluate_price_alerts
from nodis_app.whatsapp_web import send_whatsapp_message


class WhatsAppConnectionTests(SimpleTestCase):
    @override_settings(WHATSAPP_TARGET_NUMBER="+9779800000000")
    @patch("nodis_app.whatsapp_web._attach_driver")
    def test_driver_connection_failure_can_be_retried(self, attach_driver):
        attach_driver.side_effect = MaxRetryError(None, "/session")
        with self.assertLogs("nodis_app.whatsapp_web", level="ERROR"):
            self.assertFalse(send_whatsapp_message("Test alert"))

    @patch("nodis_app.whatsapp_web.time.sleep")
    @patch("nodis_app.whatsapp_web.WebDriverWait")
    @patch("nodis_app.whatsapp_web._find_whatsapp_tab", return_value=True)
    @patch("nodis_app.whatsapp_web._attach_driver")
    def test_submits_the_message_for_the_selected_number(self, attach, find_tab, wait, sleep):
        driver = attach.return_value
        message_box = MagicMock()
        wait.return_value.until.side_effect = [TimeoutException(), message_box, True]
        self.assertTrue(send_whatsapp_message("BUY test", phone_number="+9779800000000"))
        self.assertIn("phone=9779800000000", driver.get.call_args.args[0])
        message_box.send_keys.assert_called_once_with(Keys.ENTER)
        driver.quit.assert_called_once()

    @patch("nodis_app.whatsapp_web.WebDriverWait")
    @patch("nodis_app.whatsapp_web._find_whatsapp_tab", return_value=True)
    @patch("nodis_app.whatsapp_web._attach_driver")
    def test_missing_compose_box_does_not_click_an_unverified_send_button(self, attach, find_tab, wait):
        wait.return_value.until.side_effect = TimeoutException()
        with self.assertLogs("nodis_app.whatsapp_web", level="WARNING"):
            self.assertFalse(send_whatsapp_message("test", phone_number="+9779800000000"))
        attach.return_value.find_element.assert_not_called()
        attach.return_value.quit.assert_called_once()


@override_settings(WHATSAPP_TARGET_NUMBER="")
class PriceAlertTests(TestCase):
    def setUp(self):
        self.first = AlertRecipient.objects.create(name="First", phone_number="+9779800000001")
        self.second = AlertRecipient.objects.create(name="Second", phone_number="+9779800000002")
        self.price = {"TEST": {"price": 90, "name": "Test"}}

    @patch("nodis_app.views.send_whatsapp_message")
    @patch("nodis_app.views.get_nepse_price_map")
    def test_selected_recipients_receive_correct_action_and_failed_recipient_retries(self, prices, send):
        prices.return_value = self.price
        response = self.client.post(reverse("price_alert_add"), {
            "symbol": "TEST", "action": "sell", "target_price": "100",
            "recipients": [self.first.pk, self.second.pk],
        })
        self.assertEqual(response.status_code, 200)
        alert = PriceAlert.objects.get()
        self.assertEqual(set(alert.recipients.values_list("pk", flat=True)), {self.first.pk, self.second.pk})

        prices.return_value = {"TEST": {"price": 105, "name": "Test"}}
        send.side_effect = [True, False, True]
        triggered = evaluate_price_alerts()
        self.assertEqual(len(triggered), 1)
        self.assertEqual(send.call_count, 2)
        self.assertEqual({call.kwargs["phone_number"] for call in send.call_args_list},
                         {self.first.phone_number, self.second.phone_number})
        for call in send.call_args_list:
            self.assertIn("TEST SELL ALERT", call.args[0])
            self.assertIn("crossed above Rs 100.00", call.args[0])
        alert.refresh_from_db()
        self.assertTrue(alert.is_triggered)
        self.assertFalse(alert.message_sent)

        evaluate_price_alerts()
        self.assertEqual(send.call_count, 3)
        self.assertEqual(send.call_args.kwargs["phone_number"], self.second.phone_number)
        alert.refresh_from_db()
        self.assertTrue(alert.message_sent)
        evaluate_price_alerts()
        self.assertEqual(send.call_count, 3)

    @patch("nodis_app.views.send_whatsapp_message", return_value=True)
    @patch("nodis_app.views.get_nepse_price_map", return_value={"TEST": {"price": 100, "name": "Test"}})
    def test_exact_target_and_edit_rearm(self, prices, send):
        alert = PriceAlert.objects.create(
            symbol="TEST", action=PriceAlert.BUY, target_price=100, last_price=100,
            is_triggered=True, triggered_direction=PriceAlert.UP, message_sent=True,
        )
        response = self.client.post(reverse("price_alert_update", args=[alert.pk]), {
            "symbol": "TEST", "action": "buy", "target_price": "100",
            "recipients": [self.first.pk],
        })
        self.assertEqual(response.status_code, 200)
        alert.refresh_from_db()
        self.assertFalse(alert.message_sent)
        evaluate_price_alerts()
        alert.refresh_from_db()
        self.assertEqual(alert.triggered_direction, PriceAlert.AT)
        self.assertIn("TEST BUY ALERT", send.call_args.args[0])
        self.assertIn("reached Rs 100.00", send.call_args.args[0])

    @patch("nodis_app.views.get_nepse_price_map", return_value={})
    def test_recipient_required_when_no_default(self, prices):
        response = self.client.post(reverse("price_alert_add"), {
            "symbol": "TEST", "action": "buy", "target_price": "100",
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("recipients", response.json()["errors"])

    @patch("nodis_app.views.send_whatsapp_message", return_value=True)
    @patch("nodis_app.views.get_nepse_price_map", return_value={"TEST": {"price": 95}})
    def test_downward_crossing_deduplicates_same_phone(self, prices, send):
        duplicate = AlertRecipient.objects.create(name="Duplicate", phone_number="977 9800000001")
        alert = PriceAlert.objects.create(
            symbol="TEST", action=PriceAlert.BUY, target_price=100, last_price=110,
            use_default_recipient=False,
        )
        alert.recipients.add(self.first, duplicate)
        evaluate_price_alerts()
        send.assert_called_once()
        self.assertIn("BUY ALERT", send.call_args.args[0])
        self.assertIn("dropped below Rs 100.00", send.call_args.args[0])

    @override_settings(WHATSAPP_TARGET_NUMBER="+9779800000003")
    @patch("nodis_app.views.send_whatsapp_message")
    @patch("nodis_app.views.get_nepse_price_map", return_value={"TEST": {"price": 100}})
    def test_deleted_selected_recipient_does_not_send_to_default(self, prices, send):
        alert = PriceAlert.objects.create(
            symbol="TEST", target_price=100, last_price=90, use_default_recipient=False,
        )
        alert.recipients.add(self.first)
        self.first.delete()
        with self.assertLogs("nodis_app.views", level="ERROR"):
            evaluate_price_alerts()
        alert.refresh_from_db()
        self.assertTrue(alert.is_triggered)
        send.assert_not_called()


    @patch("nodis_app.views.send_whatsapp_message", return_value=True)
    @patch("nodis_app.views.get_nepse_price_map", return_value={})
    def test_in_progress_delivery_is_not_sent_twice_and_expired_claim_retries(self, prices, send):
        alert = PriceAlert.objects.create(
            symbol="TEST", target_price=100, last_price=101,
            is_triggered=True, triggered_direction=PriceAlert.UP,
        )
        delivery = PriceAlertDelivery.objects.create(
            alert=alert, phone_number=self.first.phone_number, claimed_at=timezone.now(),
        )
        evaluate_price_alerts()
        send.assert_not_called()
        delivery.claimed_at = timezone.now() - timedelta(minutes=6)
        delivery.save(update_fields=["claimed_at"])
        evaluate_price_alerts()
        send.assert_called_once()

    @patch("nodis_app.views.send_whatsapp_message")
    @patch("nodis_app.views.get_nepse_price_map", return_value={})
    def test_invalid_legacy_direction_is_logged_without_blocking_checker(self, prices, send):
        alert = PriceAlert.objects.create(
            symbol="TEST", target_price=100, is_triggered=True, triggered_direction="",
        )
        delivery = PriceAlertDelivery.objects.create(alert=alert, phone_number=self.first.phone_number)
        with self.assertLogs("nodis_app.views", level="ERROR"):
            evaluate_price_alerts()
        delivery.refresh_from_db()
        self.assertIsNone(delivery.claimed_at)
        send.assert_not_called()

    @patch("nodis_app.views.send_whatsapp_message")
    @patch("nodis_app.views._nepse_get_json", side_effect=requests.ConnectionError("offline"))
    def test_stale_price_does_not_trigger_alert(self, get_json, send):
        alert = PriceAlert.objects.create(symbol="TEST", target_price=100, last_price=90)
        alert.recipients.add(self.first)
        cache.clear()
        self.addCleanup(cache.clear)
        cache.set(PORTFOLIO_PRICE_CACHE_KEY + NEPSE_STALE_CACHE_SUFFIX, {"TEST": {"price": 110}}, 60)
        with self.assertLogs("nodis_app.views", level="WARNING"):
            evaluate_price_alerts()
        alert.refresh_from_db()
        self.assertFalse(alert.is_triggered)
        self.assertEqual(alert.last_price, 90)
        send.assert_not_called()


class AlertMigrationTests(TransactionTestCase):
    def test_existing_recipients_and_pending_delivery_are_preserved(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("nodis_app", "0010_pricealert_holder")])
        old_apps = executor.loader.project_state([("nodis_app", "0010_pricealert_holder")]).apps
        Recipient = old_apps.get_model("nodis_app", "AlertRecipient")
        OldAlert = old_apps.get_model("nodis_app", "PriceAlert")
        recipient = Recipient.objects.create(name="Legacy", phone_number="+9779800000000")
        alert = OldAlert.objects.create(
            symbol="TEST", target_price=100, last_price=101, recipient=recipient,
            is_triggered=True, triggered_direction="up", message_sent=False,
        )
        try:
            executor = MigrationExecutor(connection)
            executor.migrate([("nodis_app", "0013_pricealert_use_default_recipient")])
            migrated = PriceAlert.objects.get(pk=alert.pk)
            self.assertEqual(list(migrated.recipients.values_list("pk", flat=True)), [recipient.pk])
            self.assertFalse(migrated.use_default_recipient)
            delivery = migrated.deliveries.get()
            self.assertEqual(delivery.phone_number, recipient.phone_number)
            self.assertFalse(delivery.message_sent)
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
