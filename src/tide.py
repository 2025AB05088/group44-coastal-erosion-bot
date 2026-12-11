"""Tide-context tool: tide level at a station and time, from the (synthetic) tide table.

"""
import sqlite3
from contextlib import closing
from datetime import datetime

from src import db
from src.schemas import Status

MAX_GAP_S = 3600  # refuse to interpolate across a gap longer than 1 h either side


def _context(level: float, trend: str) -> dict:
    return {"status": Status.SUCCESS, "tide_m": round(level, 2), "trend": trend,
            "source": "synthetic tide table"}


def get_tide(station_id: str, time_iso: str) -> dict:
    """Tide height at `time_iso`, linearly interpolated between the readings either side.

    Returns {"status": Status.SUCCESS, "tide_m": 1.9, "trend": "rising", "source": "..."}
         or {"status": Status.FAILED, "reason": "..."}   (unknown station, gauge offline, no data)
    """
    try:
        t = db.to_utc_iso(time_iso)
        target = datetime.fromisoformat(t)
        with closing(db.connect()) as conn:
            station = conn.execute("SELECT has_tide_gauge FROM stations WHERE station_id = ?",
                                   (station_id,)).fetchone()
            if station is None:
                return {"status": Status.FAILED, "reason": f"unknown station {station_id}"}
            if not station["has_tide_gauge"]:
                return {"status": Status.FAILED, "reason": f"tide gauge at {station_id} is offline (no tide data)"}
            before = conn.execute("SELECT observed_at, tide_m FROM tide_readings WHERE station_id = ? "
                                  "AND observed_at <= ? ORDER BY observed_at DESC LIMIT 1", (station_id, t)).fetchone()
            after = conn.execute("SELECT observed_at, tide_m FROM tide_readings WHERE station_id = ? "
                                 "AND observed_at > ? ORDER BY observed_at ASC LIMIT 1", (station_id, t)).fetchone()
            if (before and before["observed_at"] == t
                    and (after is None or (datetime.fromisoformat(after["observed_at"]) - target).total_seconds() > MAX_GAP_S)):
                earlier = conn.execute("SELECT observed_at, tide_m FROM tide_readings WHERE station_id = ? "
                                       "AND observed_at < ? ORDER BY observed_at DESC LIMIT 1", (station_id, t)).fetchone()
                trend = "unknown"
                if earlier and (target - datetime.fromisoformat(earlier["observed_at"])).total_seconds() <= MAX_GAP_S:
                    trend = "rising" if before["tide_m"] > earlier["tide_m"] else "falling"
                return _context(before["tide_m"], trend)
    except (sqlite3.Error, ValueError) as exc:
        return {"status": Status.FAILED, "reason": f"tide lookup error: {exc}"}

    if before is None or after is None:
        return {"status": Status.FAILED, "reason": f"no tide data around {t} for {station_id}"}
    t0, t1 = datetime.fromisoformat(before["observed_at"]), datetime.fromisoformat(after["observed_at"])
    if (target - t0).total_seconds() > MAX_GAP_S or (t1 - target).total_seconds() > MAX_GAP_S:
        return {"status": Status.FAILED, "reason": f"no tide data within 1 h of {t} for {station_id}"}

    frac = (target - t0).total_seconds() / (t1 - t0).total_seconds()
    tide_m = before["tide_m"] + frac * (after["tide_m"] - before["tide_m"])
    return _context(tide_m, "rising" if after["tide_m"] > before["tide_m"] else "falling")
