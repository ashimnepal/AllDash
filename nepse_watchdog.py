"""Keep the local NEPSE REST and WebSocket servers running after they exit.

Run with the NEPSE API project directory as the argument. On Windows, a logon
scheduled task can run this script using AllDash's virtual environment. The
watchdog checks ports every 30 seconds; it does not kill existing processes or
repair upstream internet failures. Logs are written to %LOCALAPPDATA%\\AllDash.
"""

import argparse
import logging
import os
from pathlib import Path
import socket
import subprocess
import time
from logging.handlers import RotatingFileHandler


LOGGER = logging.getLogger("nepse_watchdog")
CHECK_INTERVAL = 30


class Watchdog:
    def __init__(self, project_dir, log_dir):
        self.project_dir = Path(project_dir)
        self.log_dir = Path(log_dir)
        python = self.project_dir / "venv" / "Scripts" / "python.exe"
        self.services = {
            "REST API": (8000, [str(python), "-m", "uvicorn", "server:app",
                                "--host", "0.0.0.0", "--port", "8000"]),
            "WebSocket": (5555, [str(python), "socketServer.py"]),
        }
        self.processes = {}
        self.unavailable = set()

    @staticmethod
    def is_listening(port):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                return True
        except OSError:
            return False

    def check(self):
        for name, (port, command) in self.services.items():
            process = self.processes.get(name)
            if process is not None and process.poll() is not None:
                LOGGER.warning("%s process exited with code %s", name, process.returncode)
                del self.processes[name]
                process = None

            if self.is_listening(port):
                if name in self.unavailable:
                    LOGGER.info("%s is listening again on port %s", name, port)
                    self.unavailable.remove(name)
                continue

            if name not in self.unavailable:
                LOGGER.warning("%s is not listening on port %s", name, port)
                self.unavailable.add(name)
            if process is not None:
                LOGGER.warning("%s process is still running but not listening; not restarting it", name)
                continue
            try:
                log_path = self.log_dir / f"nepse-{name.lower().replace(' ', '-')}.log"
                with log_path.open("a", encoding="utf-8") as output:
                    self.processes[name] = subprocess.Popen(
                        command, cwd=self.project_dir, stdout=output,
                        stderr=subprocess.STDOUT,
                    )
                LOGGER.info("Started %s (PID %s)", name, self.processes[name].pid)
            except OSError:
                LOGGER.exception("Could not start %s; will retry", name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", type=Path, help="Path to the NEPSE API project")
    args = parser.parse_args()

    log_dir = Path(os.environ["LOCALAPPDATA"]) / "AllDash"
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(log_dir / "nepse-watchdog.log", maxBytes=1_000_000, backupCount=2)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    LOGGER.info("Starting NEPSE watchdog for %s", args.project_dir)
    watchdog = Watchdog(args.project_dir, log_dir)
    while True:
        watchdog.check()
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
