"""Validation rules engine: flag inconsistent measurements before a report is accepted.

Each rule is a function (obs, tide, history) -> flag dict or None, e.g.
    {"rule": "TIDE_WINDOW", "severity": "flag",
     "message": "shoreline measured at 1.9 m tide; the survey protocol requires tide <= 1.0 m."}

obs:     {"id"?: int, "station": "CE-03", "time": ISO with offset, "type": "shoreline", "value_m": 42.7}
tide:    the result of tide.get_tide()
history: comparable observations from db.validation_history() (UTC times)
Station existence is checked by the dialogue manager before validation (unknown station = nothing to save).
"""
from datetime import datetime, timedelta

from src.schemas import Status, now_utc

# Plausible values in metres per measurement type (outside = probably a unit mix-up or typo).
RANGES = {"shoreline": (0.0, 300.0), "cliff_top": (0.0, 100.0), "beach_elevation": (-3.0, 10.0)}
TIDE_LIMIT_M = 1.0                       # team-defined low-water threshold on the synthetic datum
TIDE_DEPENDENT = {"shoreline", "beach_elevation"}
MAX_CHANGE_M_PER_DAY = 2.0               # screening threshold: faster change is flagged for review
MAX_CHANGE_M = 5.0                       # cap on the allowed change, however long the gap
DUPLICATE_WINDOW = timedelta(minutes=10)
FUTURE_GRACE = timedelta(minutes=5)


def _flag(rule: str, message: str) -> dict:
    return {"rule": rule, "severity": "flag", "message": message}


def _t(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def not_in_future(obs, tide, history):
    if _t(obs["time"]) > now_utc() + FUTURE_GRACE:
        return _flag("FUTURE_TIME", "Observation time is in the future. Check the date and time.")


def unit_and_range(obs, tide, history):
    low, high = RANGES[obs["type"]]
    value = obs["value_m"]
    if not low <= value <= high:
        hint = " It looks like centimetres entered as metres." if low <= value / 100 <= high else ""
        return _flag("RANGE", f"{value} m is outside the plausible range for {obs['type']} ({low} to {high} m).{hint}")


def tide_window(obs, tide, history):
    if obs["type"] in TIDE_DEPENDENT and tide.get("status") == Status.SUCCESS and tide["tide_m"] > TIDE_LIMIT_M:
        return _flag("TIDE_WINDOW", f"{obs['type']} measured at {tide['tide_m']} m tide; "
                                    f"the survey protocol requires tide <= {TIDE_LIMIT_M} m.")


def tide_available(obs, tide, history):
    if obs["type"] in TIDE_DEPENDENT and tide.get("status") != Status.SUCCESS:
        return _flag("TIDE_UNAVAILABLE", f"Tide could not be confirmed ({tide.get('reason', 'no data')}), "
                                         "so the low-water rule cannot be checked.")


def plausibility_vs_last(obs, tide, history):
    t = _t(obs["time"])
    earlier = [h for h in history if h["type"] == obs["type"] and h.get("id") != obs.get("id")
               and h["status"] in ("CLEAN", "RESOLVED") and _t(h["time"]) < t]
    if not earlier:
        return None
    last = max(earlier, key=lambda h: h["time"])
    days = max((t - _t(last["time"])).total_seconds() / 86400, 1.0)
    change = abs(obs["value_m"] - last["value_m"])
    allowed = min(MAX_CHANGE_M_PER_DAY * days, MAX_CHANGE_M)
    if change > allowed:
        return _flag("JUMP", f"Changed {change:.2f} m in {days:.0f} day(s) since the last accepted reading "
                             f"({last['value_m']} m); the limit is {allowed:.1f} m.")


def duplicate(obs, tide, history):
    t = _t(obs["time"])
    for h in history:
        if (h["type"] == obs["type"] and h.get("id") != obs.get("id") and h["status"] != "DISCARDED"
                and abs(_t(h["time"]) - t) <= DUPLICATE_WINDOW):
            measure = obs["type"].replace("_", " ")
            return _flag("DUPLICATE", f"A {measure} reading for {obs['station']} already exists within "
                                      f"10 minutes (#{h['id']}, {h['value_m']} m).")


RULES = [not_in_future, unit_and_range, tide_window, tide_available, plausibility_vs_last, duplicate]


def validate(obs: dict, tide: dict, history: list[dict]) -> list[dict]:
    """Run every rule. An empty list means the observation is clean."""
    return [flag for rule in RULES if (flag := rule(obs, tide, history))]
