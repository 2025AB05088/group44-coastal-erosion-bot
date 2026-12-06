"""Recognise the user's intent and extract and normalise measurement details.

The parser uses deterministic rules and regular expressions that can be tested
without a network connection or GPU. It reads times in the team's local time
zone (TIMEZONE in .env) and returns ISO 8601 timestamps with an offset.
Phase I runs with the optional LLM API fallback (LLM_ENABLED in .env) disabled.
"""

import re
from datetime import datetime, timedelta

from src.schemas import REQUIRED_SLOTS, local_tz, now_utc
from src.units import UNIT_WORDS, normalise_unit

_UNIT_RE = "|".join(re.escape(u) for u in UNIT_WORDS)
_NUM = r"-?\d+(?:\.\d+)?"

STATION_RE = re.compile(r"\b(?:ce|station)\s*[-_]?\s*(\d{1,2})\b")
VALUE_RE = re.compile(rf"(?<![\w:.\-])({_NUM})\s*({_UNIT_RE})\b")
BARE_NUMBER_RE = re.compile(rf"^\s*({_NUM})\s*$")
TIME_24_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*(am|pm)?\b")
TIME_12_RE = re.compile(r"\b(1[0-2]|0?[1-9])\s*(am|pm)\b")
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DMY_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
NOW_RE = re.compile(r"\b(just now|right now|now)\b")
TARGET_RE = re.compile(r"#\s*(\d+)")  # "discard #12" refers to observation 12.

# Check the measurement types in this order.
TYPE_PATTERNS = (
    (
        "beach_elevation",
        re.compile(r"\bbeach\s*(?:elevation|level|height|profile)\b|\bsand\s*level\b|\belevation\b"),
    ),
    ("cliff_top", re.compile(r"\bcliff")),
    ("shoreline", re.compile(r"\bshore\s*line\b|\bshoreline\b|\bwater\s*line\b|\bshore\b")),
)

HELP_RE = re.compile(r"\b(help|what can you do|how does this work|commands)\b|^\s*(hi|hello|hey)\b")
SUBMIT_RE = re.compile(r"\b(submit|finali[sz]e|send)\b.*\breport\b|\breport\b.*\b(submit|send)\b|^\s*submit\b")
HISTORY_RE = re.compile(r"\b(history|previous|last|recent|show|list|what did|readings)\b")
CORRECT_RE = re.compile(r"\b(correct|correction|should be|actually|change|fix|update|wrong|re-?measured)\b")
DISCARD_RE = re.compile(r"^\s*(discard|delete|drop|remove)\b")
NOTE_RE = re.compile(r"^\s*(?:add\s+(?:a\s+)?)?note\b[\s:,-]*(.*)$", re.IGNORECASE)


def _station(t: str) -> list[str]:
    return [f"CE-{int(n):02d}" for n in STATION_RE.findall(t)]


def _values(t: str) -> list[tuple[float, str]]:
    return [(float(v), normalise_unit(u)) for v, u in VALUE_RE.findall(t)]


def _types(t: str) -> list[str]:
    return [name for name, rx in TYPE_PATTERNS if rx.search(t)]


def _date(t: str, today):
    if "yesterday" in t:
        return today - timedelta(days=1)
    if "today" in t or "this morning" in t:
        return today
    try:
        if m := ISO_DATE_RE.search(t):
            return datetime(int(m[1]), int(m[2]), int(m[3])).date()
        if m := DMY_DATE_RE.search(t):  # Indian dates put the day before the month.
            return datetime(int(m[3]), int(m[2]), int(m[1])).date()
    except ValueError:
        return None
    return None


def _clock(t: str) -> tuple[int, int] | None:
    if m := TIME_24_RE.search(t):
        hour, minute, ampm = int(m[1]), int(m[2]), m[3]
    elif m := TIME_12_RE.search(t):
        hour, minute, ampm = int(m[1]), 0, m[2]
    else:
        return None
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    return hour, minute


def _time(t: str, context: dict) -> tuple[str | None, str | None]:
    """Return the timestamp in the first slot, or a date on its own in the second."""
    tz = local_tz()
    now_local = (context.get("now") or now_utc()).astimezone(tz)
    if NOW_RE.search(t):
        return now_local.replace(second=0, microsecond=0).isoformat(), None
    day = _date(t, now_local.date())
    clock = _clock(t)
    if clock is None:
        return None, day.isoformat() if day else None
    if day is None:
        # For a time like "10:40", use the date given earlier or default to today.
        pending = context.get("pending_date")
        day = datetime.fromisoformat(pending).date() if pending else now_local.date()
    dt = datetime(day.year, day.month, day.day, clock[0], clock[1], tzinfo=tz)
    return dt.isoformat(), None


def _one(options: list, slot: str, ambiguous: dict):
    """Return the only distinct option. If several were found, record them and return None."""
    distinct = list(dict.fromkeys(options))
    if len(distinct) > 1:
        ambiguous[slot] = distinct
        return None
    return distinct[0] if distinct else None


def parse(text: str, context: dict) -> dict:
    """Turn one user message into structured fields.

    Example:
        parse("CE-03 shoreline 42.7 m at 10:40 today", {}) ->
        {"intent": "log_observation", "station": "CE-03", "time": "2026-11-28T10:40:00+05:30",
         "type": "shoreline", "value": 42.7, "unit": "m", "missing": [], ...}

    The dialogue state in `context` lets short replies like "CE-01" or "cm"
    fill the slot the bot asked for. The parser keeps the measurement in the
    user's unit, and the dialogue converts it to metres. Missing fields are None
    and appear in "missing". Conflicting mentions, such as two stations or two
    values, go in "ambiguous".
    """
    target = int(m[1]) if (m := TARGET_RE.search(text)) else None
    text = TARGET_RE.sub(" ", text)
    t = " ".join(text.lower().split())
    awaiting = context.get("awaiting")
    ambiguous: dict = {}

    station = _one(_station(t), "station", ambiguous)
    measure_type = _one(_types(t), "type", ambiguous)
    pair = _one(_values(t), "value", ambiguous)
    value, unit = pair if pair else (None, None)
    if value is None and "value" not in ambiguous and awaiting == "value" and (m := BARE_NUMBER_RE.match(t)):
        value = float(m[1])  # The bot asked for the value and will ask for the unit next.
    if unit is None and awaiting == "unit":
        unit = normalise_unit(t)
    time_iso, date_only = _time(t, context)

    out = {"station": station, "time": time_iso, "type": measure_type, "value": value, "unit": unit}
    has_slot = any(v is not None for v in out.values()) or date_only is not None

    note, action = None, None
    if DISCARD_RE.search(t):
        intent, action = "resolve_flag", "discard"
    elif (m := NOTE_RE.match(text.strip())) and not has_slot:
        # Read the note from the original text to keep the user's capitalisation.
        intent, action, note = "resolve_flag", "note", m[1].strip()
    elif SUBMIT_RE.search(t):
        intent = "submit_report"
    elif CORRECT_RE.search(t) and value is not None:
        intent = "correct_value"
    elif HISTORY_RE.search(t) and value is None:
        intent = "query_history"
    elif has_slot or ambiguous:
        intent = "log_observation"
    elif HELP_RE.search(t):
        intent = "help"
    else:
        intent = "unknown"

    return {
        "intent": intent,
        **out,
        "missing": [s for s in REQUIRED_SLOTS if out[s] is None],
        "date": date_only,
        "ambiguous": ambiguous,
        "target_id": target,  # The observation number the user gave, such as "#12".
        "action": action,  # Only set for resolve_flag, to "discard" or "note".
        "note": note,
    }
