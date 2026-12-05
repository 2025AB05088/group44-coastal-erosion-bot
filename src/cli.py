"""Terminal chat: fallback when the Streamlit page cannot be opened (e.g. on Prayogshala).

Owner: M1
Run from the repo root:  python -m src.cli
"""
import sys

from dotenv import load_dotenv

load_dotenv()

from src.dialogue import handle_turn, new_state  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    setup_logging()
    state = new_state()
    print("Coastal-Erosion Field Coordinator. Type 'help' for examples, 'quit' to exit.")
    while (text := input("you> ").strip()).lower() not in {"quit", "exit"}:
        if text:
            reply, state = handle_turn(text, state)
            print("bot>", reply.replace("\n", "\n     "))


if __name__ == "__main__":
    main()
