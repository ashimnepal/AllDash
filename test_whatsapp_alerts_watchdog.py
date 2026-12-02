import tempfile
import unittest
from unittest.mock import Mock, patch

from whatsapp_alerts_watchdog import AlertWatchdog


class AlertWatchdogTests(unittest.TestCase):
    def test_checker_starts_once_and_restarts_after_exit(self):
        with tempfile.TemporaryDirectory() as log_dir:
            watchdog = AlertWatchdog(".", log_dir, "firefox", "profile", "geckodriver")
            first = Mock(pid=1, returncode=1)
            first.poll.side_effect = [None, 1]
            second = Mock(pid=2)
            with patch.object(watchdog.services, "check"), patch(
                "whatsapp_alerts_watchdog.subprocess.Popen", side_effect=[first, second]
            ) as popen:
                watchdog.check()
                watchdog.check()
                watchdog.check()
            self.assertEqual(popen.call_count, 2)
            self.assertIn("check_price_alerts", popen.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
