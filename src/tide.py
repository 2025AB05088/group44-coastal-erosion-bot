"""Tide-context tool: tide level at a station and time.

Owner: M3
"""
from src.schemas import Status


def get_tide(station_id: str, time_iso: str) -> dict:
    """Tide height at `time_iso`, interpolated between the two nearest readings.

    Returns {"status": Status.SUCCESS, "tide_m": 1.9, "trend": "rising"}
         or {"status": Status.FAILED, "reason": "no tide data within 1 h of ..."}

    TODO(M3): query tide_readings, linear interpolation, trend from the slope,
              FAILED when the station is unknown or readings are missing.
    """
    return {"status": Status.FAILED, "reason": "tide lookup not implemented yet"}
