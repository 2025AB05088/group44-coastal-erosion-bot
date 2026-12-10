"""Replay the use-case conversations (UC1-UC6) and save the transcripts as evidence.

Run from the repo root:  python -m src.demo

Writes evidence/transcripts/UC1.txt ... UC6.txt. 

Each run uses a fresh temporary database so the output is repeatable.

Times are picked from the synthetic tide table (yesterday's low / high water) so each scenario shows the behaviour it is meant to show on any day you run it.
"""
import os
import platform
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import load_dotenv

load_dotenv()

from data.seed import build, tide_extreme  # noqa: E402
from src.dialogue import handle_turn, new_state  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402
from src.schemas import local_tz  # noqa: E402

OUT = Path("evidence/transcripts")


def _hhmm(station: str, low: bool) -> str:
    yesterday = datetime.now(local_tz()).date() - timedelta(days=1)
    return f"yesterday {tide_extreme(station, yesterday, low):%H:%M}"


def scenarios() -> dict[str, tuple[str, list[str]]]:
    return {
        "UC1": ("Log a complete observation",
                ["CE-02 cliff top 18.3 m at 07:15 yesterday"]),
        "UC2": ("Missing information, multi-turn clarification",
                ["Shoreline 40.1 m", "CE-01", _hhmm("CE-01", low=True)]),
        "UC3": ("Tide-window violation, then field report blocked and accepted after resolution",
                [f"CE-03 shoreline 42.7 m {_hhmm('CE-03', low=False)}",
                 "submit report",
                 "note: storm surge survey requested by supervisor, 42.7 m reading intended",
                 "submit report"]),
        "UC4": ("Inconsistent measurement (unit mix-up) and correction",
                ["CE-06 cliff top 1180 m yesterday 10:00", "correct it to 11.8 m", "history CE-06"]),
        "UC5": ("Submit a clean field report",
                [f"CE-04 beach elevation 150 cm {_hhmm('CE-04', low=True)}", "submit report"]),
        "UC6": ("Negative cases: unknown station, gibberish, unavailable tides and invalid timestamps",
                ["What did CE-99 record last week?", "asdf ###",
                 "CE-05 shoreline 38 m yesterday 08:00", "discard", "submit report",
                 "CE-02 cliff top 18.3 m November 32 14:40", "yesterday 07:15 or 08:15", "08:15"]),
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    setup_logging()
    previous_db = os.environ.get("DB_PATH")
    with TemporaryDirectory(prefix="coastal-demo-") as directory:
        os.environ["DB_PATH"] = str(Path(directory) / "demo.db")
        try:
            build()
            _replay()
        finally:
            if previous_db is None:
                os.environ.pop("DB_PATH", None)
            else:
                os.environ["DB_PATH"] = previous_db


def _replay() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    header = f"Run at {datetime.now(local_tz()):%Y-%m-%d %H:%M %Z} | Python {platform.python_version()}"
    for uc, (title, turns) in scenarios().items():
        state = new_state()
        lines = [f"{uc}: {title}", header, "-" * 80]
        for text in turns:
            reply, state = handle_turn(text, state)
            lines += [f"you> {text}", "bot> " + reply.replace("\n", "\n     "), ""]
        (OUT / f"{uc}.txt").write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
    print(f"Transcripts written to {OUT}/")


if __name__ == "__main__":
    main()
