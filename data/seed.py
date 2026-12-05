"""Create the SQLite database and fill it with SYNTHETIC data (no real or personal data).

Owner: M3
Run from the repo root:  python data/seed.py
Re-run every Prayogshala session: the lab machine is wiped when it stops.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

load_dotenv()

from src import db  # noqa: E402

RANDOM_SEED = 44  # fixed seed -> identical data on every run (reproducibility)


def main() -> None:
    Path(db.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect()
    db.init_db(conn)
    # TODO(M3): insert 6-8 stations (CE-01 .. CE-08)
    # TODO(M3): 30 days of tide readings per station, every 15 min
    #           (sine wave, period ~12.42 h, amplitude ~1.5 m, plus small noise)
    # TODO(M3): past observations, including deliberately BAD ones for M4's tests
    #           (wrong tide window, implausible jump, cm/m mix-up, duplicate)
    conn.close()
    print(f"Database ready at {db.DB_PATH}")


if __name__ == "__main__":
    main()
