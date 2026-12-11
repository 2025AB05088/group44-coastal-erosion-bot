"""Terminal chat: fallback when the Streamlit page cannot be opened (e.g. on Prayogshala).

Run from the repo root:  python -m src.cli
"""
import logging
import sqlite3
import sys

from dotenv import load_dotenv

load_dotenv()

from data.seed import ensure_ready  # noqa: E402
from src.dialogue import handle_turn, new_state  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    setup_logging()
    try:
        ensure_ready()
    except (OSError, sqlite3.Error):
        logging.getLogger("coastal").exception("Could not prepare the database")
        raise SystemExit("[FAILED] Could not open or refresh the observation database.")
    state = new_state()
    print("Coastal-Erosion Field Coordinator. Type 'help' for examples, 'quit' to exit.")
    while True:
        try:
            text = input("you> ").strip()
        except EOFError:
            return
        if text.lower() in {"quit", "exit"}:
            return
        if text:
            reply, state = handle_turn(text, state)
            print("bot>", reply.replace("\n", "\n     "))


if __name__ == "__main__":
    main()
