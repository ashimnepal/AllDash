"""Keep WhatsApp Web, geckodriver, and the price-alert checker running on Windows.

Run at interactive logon so Firefox can display WhatsApp's login screen. Firefox
must remain signed in, and the computer must stay awake. Logs are written to
%LOCALAPPDATA%\\AllDash. Neither a submitted message nor this watchdog guarantees
that WhatsApp delivered it to the recipient.
"""

import argparse
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler

from nepse_watchdog import CHECK_INTERVAL, Watchdog


LOGGER = logging.getLogger("whatsapp_alerts_watchdog")


class AlertWatchdog:
    def __init__(self, project_dir, log_dir, firefox, profile, geckodriver):
        self.project_dir = Path(project_dir)
        self.log_dir = Path(log_dir)
        self.services = Watchdog(project_dir, log_dir)
        self.services.services = {
            "Firefox": (2828, [str(firefox), "-no-remote", "-marionette", "-profile",
                               str(profile), "https://web.whatsapp.com"]),
            "geckodriver": (4444, [str(geckodriver), "--marionette-port", "2828",
                                    "--connect-existing", "--port", "4444"]),
        }
        self.checker = None

    def check(self):
        self.services.check()
        if self.checker is not None and self.checker.poll() is None:
            return
        if self.checker is not None:
            LOGGER.warning("Alert checker exited with code %s", self.checker.returncode)
        try:
            with (self.log_dir / "price-alert-checker.log").open("a", encoding="utf-8") as output:
                self.checker = subprocess.Popen(
                    [sys.executable, "-u", str(self.project_dir / "manage.py"),
                     "check_price_alerts", "--interval", "60"],
                    cwd=self.project_dir, stdout=output, stderr=subprocess.STDOUT,
                )
            LOGGER.info("Started alert checker (PID %s)", self.checker.pid)
        except OSError:
            LOGGER.exception("Could not start alert checker; will retry")
            self.checker = None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firefox", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--geckodriver", type=Path, required=True)
    args = parser.parse_args()
    project_dir = Path(__file__).resolve().parent
    log_dir = Path(os.environ["LOCALAPPDATA"]) / "AllDash"
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(log_dir / "whatsapp-alerts-watchdog.log", maxBytes=1_000_000, backupCount=2)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    for logger in (LOGGER, logging.getLogger("nepse_watchdog")):
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    LOGGER.info("Starting WhatsApp alert watchdog")
    watchdog = AlertWatchdog(project_dir, log_dir, args.firefox, args.profile, args.geckodriver)
    while True:
        watchdog.check()
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
