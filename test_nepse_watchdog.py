import socket
import sys
import time
import unittest
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory

from nepse_watchdog import Watchdog


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.log_dir = TemporaryDirectory()
        self.addCleanup(self.log_dir.cleanup)
        self.watchdog = Watchdog("nepse-project", self.log_dir.name)

    @patch("nepse_watchdog.subprocess.Popen")
    def test_existing_listeners_are_not_restarted(self, popen):
        with patch.object(self.watchdog, "is_listening", return_value=True):
            self.watchdog.check()
        popen.assert_not_called()

    @patch("nepse_watchdog.subprocess.Popen")
    def test_missing_service_is_started_and_restarted_after_exit(self, popen):
        process = Mock(pid=42, returncode=1)
        process.poll.side_effect = [None, 1]
        popen.return_value = process
        with patch.object(self.watchdog, "is_listening", side_effect=lambda port: port == 5555):
            self.watchdog.check()
            self.watchdog.check()
            self.watchdog.check()
        self.assertEqual(popen.call_count, 2)
        self.assertEqual(popen.call_args.args[0][1:4], ["-m", "uvicorn", "server:app"])

    @patch("nepse_watchdog.subprocess.Popen", side_effect=OSError("cannot start"))
    def test_start_failure_is_retried(self, popen):
        with patch.object(self.watchdog, "is_listening", side_effect=lambda port: port == 5555):
            self.watchdog.check()
            self.watchdog.check()
        self.assertEqual(popen.call_count, 2)

    def test_starts_a_real_missing_listener(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.watchdog.project_dir = self.log_dir.name
        self.watchdog.services = {
            "test": (port, [sys.executable, "-m", "http.server", str(port),
                            "--bind", "127.0.0.1"]),
        }
        self.watchdog.check()
        process = self.watchdog.processes["test"]
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and not self.watchdog.is_listening(port):
                time.sleep(0.1)
            self.assertTrue(self.watchdog.is_listening(port))
            self.watchdog.check()
            self.assertIs(self.watchdog.processes["test"], process)
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
