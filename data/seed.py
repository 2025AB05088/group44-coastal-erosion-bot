"""Create the SQLite database and fill it with SYNTHETIC data (no real or personal data).

Tides: semi-diurnal sine wave (period 12.42 h, mean 1.2 m, amplitude 1.5 m) + small noise, every 15 min,
from 30 days ago to 2 days ahead, so "today" and "yesterday" always have tide data.
Observations: a short clean history per station plus deliberately bad records (labelled in seed_label)
that the validation rules must catch.
"""
import json
import math
import random
import sys
from contextlib import closing
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from src import db  # noqa: E402
from src.schemas import local_tz  # noqa: E402

RANDOM_SEED = 44  # fixed seed: the same noise for the same run date (tide times follow the clock)
EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)
PERIOD_H, MEAN_M, AMPLITUDE_M = 12.42, 1.2, 1.5
STEP = timedelta(minutes=15)

# id, name, lat, lon, tide phase (hours), has tide gauge.  All synthetic.
STATIONS = [
    ("CE-01", "North Spit", 15.512, 73.761, 0.0, 1),
    ("CE-02", "Lighthouse Bluff", 15.468, 73.779, 0.4, 1),
    ("CE-03", "Harbour Beach", 15.421, 73.795, 0.8, 1),
    ("CE-04", "Dune Ridge", 15.377, 73.812, 1.2, 1),
    ("CE-05", "River Mouth", 15.333, 73.829, 1.6, 0),  # gauge offline: demonstrates tide FAILED
    ("CE-06", "South Cliffs", 15.289, 73.846, 2.0, 1),
]
PHASE = {s[0]: s[4] for s in STATIONS}


def tide_model(station_id: str, at: datetime) -> float:
    hours = (at - EPOCH).total_seconds() / 3600 + PHASE[station_id]
    return MEAN_M + AMPLITUDE_M * math.cos(2 * math.pi * hours / PERIOD_H)


def tide_extreme(station_id: str, day, low: bool) -> datetime:
    """Local time between 06:00 and 18:00 on `day` with the lowest (or highest) modelled tide."""
    start = datetime.combine(day, time(6, 0), tzinfo=local_tz())
    candidates = [start + timedelta(minutes=5 * i) for i in range(12 * 12)]
    return (min if low else max)(candidates, key=lambda t: tide_model(station_id, t))


def build(path: str | None = None, now: datetime | None = None) -> str:
    """Create the database if needed and add missing synthetic tide readings."""
    path = path or db.db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    rng = random.Random(RANDOM_SEED)

    start = (now - timedelta(days=30)).replace(minute=0, second=0, microsecond=0)
    steps = int(timedelta(days=32) / STEP)
    tides = [(sid, (start + i * STEP).isoformat(), round(tide_model(sid, start + i * STEP) + rng.gauss(0, 0.03), 3))
             for sid, *_rest, gauge in STATIONS if gauge for i in range(steps)]
    with closing(db.connect(path)) as conn, conn:
        db.init_db(conn)
        conn.execute("BEGIN IMMEDIATE")
        conn.executemany("INSERT INTO stations VALUES (?, ?, ?, ?, ?) ON CONFLICT(station_id) DO NOTHING",
                         [(s[0], s[1], s[2], s[3], s[5]) for s in STATIONS])
        added = conn.executemany("INSERT INTO tide_readings VALUES (?, ?, ?) "
                                 "ON CONFLICT(station_id, observed_at) DO NOTHING", tides).rowcount
        if conn.execute("SELECT 1 FROM observations WHERE session_id = 'seed' LIMIT 1").fetchone() is None:
            seeded = _seed_history(conn, now.astimezone(local_tz()).date())
            db.audit(conn, "seed", "SUCCESS", f"{len(STATIONS)} stations, {added} tide readings, {seeded} observations")
        elif added:
            db.audit(conn, "refresh_tides", "SUCCESS", f"{added} synthetic tide readings added")
    return path


def ensure_ready(now: datetime | None = None) -> bool:
    """Refresh at startup if any online station lacks at least an hour of future coverage."""
    now = now or datetime.now(timezone.utc)
    path = db.db_path()
    if Path(path).exists():
        cutoff = db.to_utc_iso((now + timedelta(hours=1)).isoformat())
        with closing(db.connect(path)) as conn:
            has_tides = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tide_readings'")
            if has_tides.fetchone() and all(
                conn.execute("SELECT 1 FROM tide_readings WHERE station_id = ? AND observed_at >= ? LIMIT 1",
                             (sid, cutoff)).fetchone()
                for sid, *_rest, gauge in STATIONS if gauge
            ):
                return False
    build(path, now)
    return True


def _seed_history(conn, today) -> int:
    def day(n):
        return today - timedelta(days=n)
    def at(n, hh, mm=0):
        return datetime.combine(day(n), time(hh, mm), tzinfo=local_tz())

    low, high = (lambda sid, n: tide_extreme(sid, day(n), True)), (lambda sid, n: tide_extreme(sid, day(n), False))
    history = [  # (station, time, type, value_m, label)
        *[("CE-01", low("CE-01", n), "shoreline", v, "GOOD") for n, v in ((28, 41.6), (21, 41.3), (14, 41.0), (7, 40.7))],
        ("CE-01", low("CE-01", 3), "shoreline", 4070.0, "RANGE"),            # cm typed as m
        *[("CE-02", at(n, 9), "cliff_top", v, "GOOD") for n, v in ((28, 18.9), (21, 18.7), (14, 18.6), (7, 18.4))],
        *[("CE-03", low("CE-03", n), "shoreline", v, "GOOD") for n, v in ((21, 43.5), (14, 43.2), (7, 42.9))],
        ("CE-03", high("CE-03", 2), "shoreline", 42.8, "TIDE_WINDOW"),       # measured at high tide
        *[("CE-04", low("CE-04", n), "beach_elevation", v, "GOOD") for n, v in ((21, 1.6), (14, 1.5), (7, 1.5))],
        ("CE-04", low("CE-04", 7) + timedelta(minutes=5), "beach_elevation", 1.5, "DUPLICATE"),
        *[("CE-06", at(n, 10), "cliff_top", v, "GOOD") for n, v in ((14, 12.1), (7, 12.0))],
        ("CE-06", at(6, 10), "cliff_top", 15.4, "JUMP"),                     # +3.4 m in one day
    ]
    for sid, t, mtype, value, label in history:
        tide = round(tide_model(sid, t), 2)
        flags = [] if label == "GOOD" else [{"rule": label, "severity": "flag", "message": "seeded known-bad record"}]
        conn.execute(
            "INSERT INTO observations (session_id, station_id, observed_at, measure_type, value_m, tide_m, status, "
            "flags_json, seed_label) VALUES ('seed', ?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, db.to_utc_iso(t.isoformat()), mtype, value, tide, "FLAGGED" if flags else "CLEAN",
             json.dumps(flags), label))
    return len(history)


def main() -> None:
    path = build()
    print(f"Database ready at {path} (synthetic data, seed {RANDOM_SEED})")


if __name__ == "__main__":
    main()
