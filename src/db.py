"""SQLite data layer: schema, connection, read/write helpers, audit log.

All timestamps are stored as ISO 8601 strings in UTC. All lengths are metres.
Every write also adds an audit_log row. Write functions return a Status dict and turn database errors
into FAILED. Read functions return rows and can raise sqlite3.Error.
"""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from src.schemas import Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS stations (
    station_id       TEXT PRIMARY KEY,          -- e.g. CE-01
    name             TEXT NOT NULL,
    latitude         REAL,
    longitude        REAL,
    has_tide_gauge   INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS tide_readings (
    station_id       TEXT NOT NULL REFERENCES stations(station_id),
    observed_at      TEXT NOT NULL,             -- ISO 8601 UTC
    tide_m           REAL NOT NULL,
    PRIMARY KEY (station_id, observed_at)
);
CREATE TABLE IF NOT EXISTS observations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       TEXT,
    station_id       TEXT NOT NULL REFERENCES stations(station_id),
    observed_at      TEXT NOT NULL,             -- ISO 8601 UTC
    measure_type     TEXT NOT NULL,             -- shoreline | cliff_top | beach_elevation
    value_m          REAL NOT NULL,
    tide_m           REAL,
    status           TEXT NOT NULL,             -- CLEAN | FLAGGED | RESOLVED | DISCARDED
    flags_json       TEXT NOT NULL DEFAULT '[]',
    note             TEXT,
    seed_label       TEXT,                      -- seeded rows only: GOOD or the rule they should trip
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS field_reports (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       TEXT NOT NULL,
    status           TEXT NOT NULL,             -- PENDING_APPROVAL | ACCEPTED (REJECTED reserved for Phase II)
    observation_ids  TEXT NOT NULL,             -- JSON list
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    at               TEXT DEFAULT CURRENT_TIMESTAMP,
    action           TEXT NOT NULL,
    status           TEXT NOT NULL,             -- a schemas.Status value
    detail           TEXT
);
"""


def db_path() -> str:
    """Read at call time so tests (and .env) can point to another file."""
    return os.getenv("DB_PATH", "data/coastal.db")


def connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def to_utc_iso(time_iso: str) -> str:
    """Any ISO time with offset -> 'YYYY-MM-DDTHH:MM:SS+00:00' (sortable as text)."""
    return datetime.fromisoformat(time_iso).astimezone(timezone.utc).replace(microsecond=0).isoformat()


def audit(conn: sqlite3.Connection, action: str, status: Status, detail: str) -> None:
    conn.execute("INSERT INTO audit_log (action, status, detail) VALUES (?, ?, ?)", (action, str(status), detail))


def _row_to_obs(r: sqlite3.Row) -> dict:
    return {"id": r["id"], "station": r["station_id"], "time": r["observed_at"], "type": r["measure_type"],
            "value_m": r["value_m"], "tide_m": r["tide_m"], "status": r["status"],
            "flags": json.loads(r["flags_json"] or "[]"), "note": r["note"], "session_id": r["session_id"]}


# ---------- reads ----------

def station_exists(station_id: str) -> bool:
    with closing(connect()) as conn:
        return conn.execute("SELECT 1 FROM stations WHERE station_id = ?", (station_id,)).fetchone() is not None


def list_stations() -> list[str]:
    with closing(connect()) as conn:
        return [r[0] for r in conn.execute("SELECT station_id FROM stations ORDER BY station_id")]


def recent_observations(station_id: str, limit: int = 5) -> list[dict]:
    """Last `limit` non-discarded observations for a station, newest first."""
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM observations WHERE station_id = ? AND status != 'DISCARDED' "
            "ORDER BY observed_at DESC, id DESC LIMIT ?", (station_id, limit)).fetchall()
    return [_row_to_obs(r) for r in rows]


def validation_history(obs: dict, duplicate_window: timedelta) -> list[dict]:
    """Find nearby readings and the previous accepted reading of the same type."""
    timestamp = to_utc_iso(obs["time"])
    at = datetime.fromisoformat(timestamp)
    with closing(connect()) as conn:
        rows = conn.execute(
            """WITH comparable AS (
                   SELECT * FROM observations
                   WHERE station_id = ? AND measure_type = ? AND status != 'DISCARDED' AND id != ?
               ), previous AS (
                   SELECT id FROM comparable WHERE observed_at < ? AND status IN ('CLEAN', 'RESOLVED')
                   ORDER BY observed_at DESC, id DESC LIMIT 1
               )
               SELECT * FROM comparable
               WHERE observed_at BETWEEN ? AND ? OR id = (SELECT id FROM previous)
               ORDER BY observed_at DESC, id DESC""",
            (obs["station"], obs["type"], obs.get("id", 0), timestamp,
             (at - duplicate_window).isoformat(), (at + duplicate_window).isoformat()),
        ).fetchall()
        return [_row_to_obs(row) for row in rows]


def get_observation(obs_id: int) -> dict | None:
    with closing(connect()) as conn:
        r = conn.execute("SELECT * FROM observations WHERE id = ?", (obs_id,)).fetchone()
    return _row_to_obs(r) if r else None


def session_observations(session_id: str) -> list[dict]:
    with closing(connect()) as conn:
        rows = conn.execute("SELECT * FROM observations WHERE session_id = ? AND status != 'DISCARDED' "
                            "ORDER BY id", (session_id,)).fetchall()
    return [_row_to_obs(r) for r in rows]


# ---------- writes (each returns a Status dict, database errors become FAILED) ----------

def _write(action: str, fn, *, immediate: bool = False) -> dict:
    try:
        with closing(connect()) as conn, conn:
            if immediate:
                conn.execute("BEGIN IMMEDIATE")
            result = fn(conn)
            if not result.get("already_saved"):
                audit(conn, action, Status.SUCCESS, json.dumps(result, default=str))
        return {"status": Status.SUCCESS, **result}
    except (sqlite3.Error, ValueError, KeyError) as exc:
        try:
            with closing(connect()) as conn, conn:
                audit(conn, action, Status.FAILED, str(exc))
        except sqlite3.Error:
            pass  # the database itself is unavailable. The caller still gets FAILED
        return {"status": Status.FAILED, "reason": f"database error: {exc}"}


def save_observation(obs: dict, tide: dict, flags: list[dict], session_id: str | None = None) -> dict:
    """Save an observation once per session. Fields are station, time, type and value_m.

    An exact retry within the same session returns the existing active row with already_saved=True.
    """
    def insert(conn):
        timestamp = to_utc_iso(obs["time"])
        if session_id is not None:
            previous = conn.execute(
                "SELECT id FROM observations WHERE session_id = ? AND station_id = ? AND observed_at = ? "
                "AND measure_type = ? AND value_m = ? AND status != 'DISCARDED' ORDER BY id LIMIT 1",
                (session_id, obs["station"], timestamp, obs["type"], obs["value_m"]),
            ).fetchone()
            if previous:
                return {"id": previous["id"], "already_saved": True}
        cur = conn.execute(
            "INSERT INTO observations (session_id, station_id, observed_at, measure_type, value_m, tide_m, "
            "status, flags_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, obs["station"], timestamp, obs["type"], obs["value_m"],
             tide.get("tide_m"), "FLAGGED" if flags else "CLEAN", json.dumps(flags)))
        return {"id": cur.lastrowid}
    return _write("save_observation", insert, immediate=session_id is not None)


def update_observation(obs_id: int, value_m: float, flags: list[dict], reason: str) -> dict:
    """Correct a value. The old value is kept in the audit log."""
    def update(conn):
        old = conn.execute("SELECT value_m FROM observations WHERE id = ?", (obs_id,)).fetchone()
        if old is None:
            raise ValueError(f"observation {obs_id} not found")
        conn.execute("UPDATE observations SET value_m = ?, flags_json = ?, status = ? WHERE id = ?",
                     (value_m, json.dumps(flags), "FLAGGED" if flags else "CLEAN", obs_id))
        return {"id": obs_id, "old_value_m": old["value_m"], "new_value_m": value_m, "reason": reason}
    return _write("correct_observation", update)


NOTE_CANNOT_RESOLVE = {"RANGE", "FUTURE_TIME"}  # impossible values: only a correction or discard clears them


def resolve_observation(obs_id: int, note: str) -> dict:
    """Keep a flagged observation with the surveyor's explanation; its flags stop blocking the report.

    RANGE and FUTURE_TIME flags cannot be resolved with a note.
    """
    obs = get_observation(obs_id)
    blocking = sorted({f["rule"] for f in obs["flags"]} & NOTE_CANNOT_RESOLVE) if obs else []
    if blocking:
        return {"status": Status.FAILED,
                "reason": f"{' and '.join(blocking)} cannot be resolved with a note. Send the corrected value or 'discard'"}
    def resolve(conn):
        conn.execute("UPDATE observations SET status = 'RESOLVED', note = ? WHERE id = ? AND status = 'FLAGGED'",
                     (note, obs_id))
        if conn.execute("SELECT changes()").fetchone()[0] != 1:
            raise ValueError(f"observation {obs_id} has no open flags")
        return {"id": obs_id, "note": note}
    return _write("resolve_flags", resolve)


def discard_observation(obs_id: int) -> dict:
    """Soft delete: the row stays for the audit trail but is ignored everywhere else."""
    def discard(conn):
        conn.execute("UPDATE observations SET status = 'DISCARDED' WHERE id = ?", (obs_id,))
        if conn.execute("SELECT changes()").fetchone()[0] != 1:
            raise ValueError(f"observation {obs_id} not found")
        return {"id": obs_id}
    return _write("discard_observation", discard)


def save_report(session_id: str, report_status: str, obs_ids: list[int]) -> dict:
    def insert(conn):
        cur = conn.execute("INSERT INTO field_reports (session_id, status, observation_ids) VALUES (?, ?, ?)",
                           (session_id, report_status, json.dumps(obs_ids)))
        return {"report_id": cur.lastrowid, "report_status": report_status}
    return _write("submit_report", insert)
