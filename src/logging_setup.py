"""One logging setup for the app, the CLI and the demo: turns go to evidence/logs/app.log."""
import logging
from pathlib import Path

LOG_FILE = Path("evidence/logs/app.log")


def setup_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=LOG_FILE, level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
