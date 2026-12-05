"""SQLite data layer: schema, connection, read/write helpers, audit log.

Owner: M3
All timestamps are ISO 8601 strings in UTC. All lengths are metres.
"""
import os
import sqlite3

from src.schemas import Status

DB_PATH = os.getenv("DB_PATH", "data/coastal.db")

# Proposed schema from the design phase. M3: review, then own it.
SCHEMA = """
CREATE TABLE IF NOT EXISTS stations (
    station_id       TEXT PRIMARY KEY,          -- e.g. CE-01
    name             TEXT NOT NULL,
    latitude         REAL,
    longitude        REAL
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
    observed_at      TEXT NOT NULL,
    measure_type     TEXT NOT NULL,             -- shoreline | cliff_top | beach_elevation
    value_m          REAL NOT NULL,
    tide_m           REAL,
    status           TEXT NOT NULL,             -- CLEAN | FLAGGED | RESOLVED
    flags_json       TEXT,
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS field_reports (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       TEXT NOT NULL,
    status           TEXT NOT NULL,             -- DRAFT | PENDING_APPROVAL | ACCEPTED | REJECTED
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


def connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def recent_observations(station_id: str, limit: int = 5) -> list[dict]:
    """Last `limit` observations for a station, newest first (used by validation).

    TODO(M3)
    """
    return []


def save_observation(obs: dict, tide: dict, flags: list[dict]) -> dict:
    """Insert one observation and an audit_log row.

    Returns {"status": Status.SUCCESS, "id": <row id>} or {"status": Status.FAILED, "reason": "..."}.
    TODO(M3)
    """
    return {"status": Status.FAILED, "reason": "save_observation not implemented yet"}
