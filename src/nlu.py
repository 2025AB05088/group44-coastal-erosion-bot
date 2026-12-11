"""Recognise the user's intent and extract and normalise measurement details.

The parser uses deterministic rules and regular expressions that can be tested
without a network connection or GPU. It reads times in the team's local time
zone (TIMEZONE in .env) and returns ISO 8601 timestamps with an offset.
Phase I makes no LLM calls. The LLM_* settings in .env are reserved for Phase II.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from src.schemas import REQUIRED_SLOTS, local_tz, now_utc
from src.units import UNIT_WORDS, normalise_unit

_UNIT_RE = "|".join(re.escape(u) for u in UNIT_WORDS)
_NUM = r"-?\d+(?:,\d+)*(?:\.\d+)?"
_GROUPED_NUMBER_RE = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?")

STATION_RE = re.compile(r"\b(?:ce|station)\s*[-_]?\s*(\d{1,2})\b")
VALUE_RE = re.compile(rf"(?<![\w:.,\-])({_NUM})\s*({_UNIT_RE})\b")
BARE_NUMBER_RE = re.compile(rf"^\s*({_NUM})\s*$")
CLOCK_RE = re.compile(r"(?<![\w:])(\d{1,2})(?::(\d{1,2})\s*(am|pm)?|\s*(am|pm))\b")
BARE_COMPACT_CLOCK_RE = re.compile(r"^(\d{2})(\d{2})$")
DATE_RE = re.compile(r"\b(today|yesterday|this morning|\d{4}-\d{1,2}-\d{1,2}"
                     r"|\d{1,2}/\d{1,2}(?:/\d{1,4})?)\b(?!/)")
_WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
UNSUPPORTED_DATE_RE = re.compile(
    rf"\b(?:(?:last|next|this|previous|on)\s+)?{_WEEKDAY}\b"
    r"|\b(?:last|next|this|previous)\s+(?:week|month|year|mon|tue|wed|thu|fri|sat|sun)\b"
    r"|\blast\s+(?:night|evening)\b"
    r"|\b(?:minutes?|hours?|days?|weeks?|months?|years?)\s+(?:ago|back)\b"
    r"|\b(?:tomorrow|day before yesterday|the other day)\b"
)
COMPACT_CLOCK_RE = re.compile(
    rf"((?:\b(?:at|today|yesterday|this morning)\b|{UNSUPPORTED_DATE_RE.pattern})\s+)"
    rf"(\d{{2}})(\d{{2}})(?![\w:/+-]|\.\d|\s*(?:{_UNIT_RE})\b)"
)
_MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july", "august", "september",
                "october", "november", "december")
_MONTH_NUMBER = {alias: number for number, name in enumerate(_MONTH_NAMES, start=1)
                 for alias in (name, name[:3])}
_MONTH_NUMBER["sept"] = 9
_MONTH = "|".join(_MONTH_NUMBER)
_DAY_SUFFIX = r"(?:st|nd|rd|th)?"
NAMED_DATE_RE = re.compile(
    rf"(?<![\w:/.])(?:(?P<month_first>{_MONTH})\.?\s+(?P<day_after>\d{{1,2}}){_DAY_SUFFIX}"
    rf"|(?P<day_first>\d{{1,2}}){_DAY_SUFFIX}\s+(?:of\s+)?(?P<month_after>{_MONTH})\.?)"
    r"(?:,?\s+(?P<year>\d{4}))?(?![\w:/]|\.\d)"
)
NOW_RE = re.compile(r"\b(just now|right now|now)\b")
_TARGET_NUMBER = r"(\d+)(?![\w/-]|\.\d)"
TARGET_RE = re.compile(rf"#\s*{_TARGET_NUMBER}")  # "discard #12" refers to observation 12.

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
SUBMIT_RE = re.compile(r"\b(submit|finali[sz]e|send)\b.*\breport\b|\breport\b.*\b(submit|send)\b"
                       r"|^submit\b|\bsubmit[.!?]?$")
SUBMIT_COMMAND_RE = re.compile(
    r"(?:please )?(?:submit|finali[sz]e|send)"
    r"(?: (?:(?:the|my|our|this|today's|yesterday's) )?(?:(?:field|session) )?report)?"
    r"(?: (?:now|please))?[.!]?"
)
HISTORY_RE = re.compile(r"\b(history|previous|last|recent|show|list|what did|readings)\b")
CORRECT_RE = re.compile(r"\b(correct|correction|should be|actually|change|fix|update|wrong|re-?measured)\b")
CORRECTION_NUMBER_RE = re.compile(
    rf"^(?:(?:please )?(?:correct|change|update|fix)\b.*?\bto"
    rf"|actually|(?:actually )?(?:it )?should be)\s+({_NUM})[.!]?$"
)
DISCARD_RE = re.compile(r"^\s*(discard|delete|drop|remove)\b(?!\s+(?:nothing|none|no|not)\b)")
NO_SAVE_RE = re.compile(r"\b(?:do not|don't|dont|never|no need to)\s+(?:save|log|record|store)\b")
CANCEL_RE = re.compile(r"(?:cancel(?: (?:the |this )?(?:draft|reading|observation))?|never ?mind)[.!]?")
_NOTE_START = r"^\s*(?:add\s+(?:a\s+)?)?note"
NOTE_RE = re.compile(rf"{_NOTE_START}\b(?:\s+#\s*{_TARGET_NUMBER})?[\s:,-]*(.*)$",
                     re.IGNORECASE)
NOTE_REF_START_RE = re.compile(rf"{_NOTE_START}\s+#", re.IGNORECASE)


def _station(t: str) -> list[str]:
    return [f"CE-{int(n):02d}" for n in STATION_RE.findall(t)]


def _number(text: str) -> float:
    if "," in text and not _GROUPED_NUMBER_RE.fullmatch(text):
        raise ValueError("Enter the value with a decimal point or leave out the commas (e.g. 12.3 m or 1250 cm).")
    return float(text.replace(",", ""))


def _types(t: str) -> list[str]:
    return [name for name, rx in TYPE_PATTERNS if rx.search(t)]


def _date(text: str, today: date) -> date:
    if text == "yesterday":
        return today - timedelta(days=1)
    if text in ("today", "this morning"):
        return today
    if "/" in text:  # Indian dates put the day before the month.
        day, month, *year = text.split("/")
        if year and len(year[0]) != 4:
            raise ValueError("Use a four-digit year")
        return date(int(year[0]) if year else today.year, int(month), int(day))
    year, month, day = map(int, text.split("-"))
    return date(year, month, day)


def _named_date(match: re.Match, default_year: int) -> date:
    month = match["month_first"] or match["month_after"]
    day = int(match["day_first"] or match["day_after"])
    year = int(match["year"]) if match["year"] else default_year
    return date(year, _MONTH_NUMBER[month], day)


def _clock(match: re.Match) -> str:
    hour = int(match[1])
    suffix = match[3] or match[4]
    if suffix:
        if not 1 <= hour <= 12:
            raise ValueError("Invalid 12-hour clock")
        hour = hour % 12 + (12 if suffix == "pm" else 0)
    return time(hour, int(match[2] or 0)).isoformat(timespec="minutes")


@dataclass(frozen=True)
class _ParsedTime:
    timestamp: str | None = None
    date_only: str | None = None
    error: str | None = None
    needs_date: bool = False
    pending_clock: str | None = None


def _time(t: str, context: dict, ambiguous: dict) -> _ParsedTime:
    """Resolve the timestamp or return the part that can be carried into a clarification."""
    tz = local_tz()
    now_local = (context.get("now") or now_utc()).astimezone(tz).replace(second=0, microsecond=0)
    is_now = bool(NOW_RE.search(t))
    unsupported_date = bool(UNSUPPORTED_DATE_RE.search(t))
    pending_clock = context.get("pending_clock")
    try:
        dates = [_date(text, now_local.date()).isoformat() for text in DATE_RE.findall(t)]
        dates.extend(_named_date(match, now_local.year).isoformat() for match in NAMED_DATE_RE.finditer(t))
    except ValueError:
        return _ParsedTime(error="That date is invalid.", needs_date=True, pending_clock=pending_clock)
    if is_now:
        dates.append(now_local.date().isoformat())
    day = _one(dates, "date", ambiguous)
    if "date" in ambiguous:
        return _ParsedTime(needs_date=True, pending_clock=pending_clock)
    if unsupported_date:
        day = None
    needs_date = day is None and (unsupported_date or context.get("needs_date", False))
    draft_date = context.get("pending_date")
    if draft_timestamp := context.get("slots", {}).get("time"):
        draft_date = datetime.fromisoformat(draft_timestamp).date().isoformat()
    if needs_date:
        draft_date = None

    # A time cue or a relative date makes four bare digits a clock.
    clock_text = COMPACT_CLOCK_RE.sub(r"\1\2:\3", t)
    if context.get("awaiting") == "time":
        clock_text = BARE_COMPACT_CLOCK_RE.sub(r"\1:\2", clock_text)
    try:
        clocks = [_clock(match) for match in CLOCK_RE.finditer(clock_text)]
    except ValueError:
        return _ParsedTime(date_only=day or draft_date, error="That time is invalid.", needs_date=needs_date)
    if is_now:
        clocks.append(now_local.strftime("%H:%M"))
    clock = _one(clocks, "time", ambiguous)
    if unsupported_date:
        return _ParsedTime(error="I couldn't determine the date from that phrase.",
                           needs_date=True, pending_clock=clock)
    if "time" in ambiguous:
        return _ParsedTime(date_only=day or draft_date, needs_date=needs_date)
    if day and clock is None:
        clock = pending_clock
    if clock is None:
        return _ParsedTime(date_only=day, needs_date=needs_date, pending_clock=pending_clock)
    if day is None:
        if needs_date:
            return _ParsedTime(error="I still need the observation date.", needs_date=True, pending_clock=clock)
        day = draft_date or now_local.date().isoformat()
    timestamp = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=tz)
    return _ParsedTime(timestamp=timestamp.isoformat())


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
    note_match = NOTE_RE.fullmatch(text.strip())
    ambiguous: dict = {}
    if note_match:
        target = int(note_match[1]) if note_match[1] else None
        invalid_target = target is None and bool(NOTE_REF_START_RE.match(text))
    else:
        target = _one([int(number) for number in TARGET_RE.findall(text)], "target_id", ambiguous)
        invalid_target = "#" in TARGET_RE.sub(" ", text)
    # Keep the original wording to verify that a submission is a direct command.
    command = " ".join(text.lower().replace("’", "'").split())
    t = " ".join(TARGET_RE.sub(" ", command).split())
    awaiting = context.get("awaiting")
    is_correction = bool(CORRECT_RE.search(t))
    pending = context.get("pending_correction")
    correction_unit = normalise_unit(t.rstrip(".!")) if pending else None
    correction_reply = pending and (correction_unit or VALUE_RE.fullmatch(t.rstrip(".!")))

    station = _one(_station(t), "station", ambiguous)
    measure_type = _one(_types(t), "type", ambiguous)
    value, unit, value_error = None, None, None
    try:
        pairs = [(_number(number), normalise_unit(unit_text)) for number, unit_text in VALUE_RE.findall(t)]
        pair = _one(pairs, "value", ambiguous)
        if pair:
            value, unit = pair
        elif is_correction and (m := CORRECTION_NUMBER_RE.search(t)):
            value = _number(m[1])
        elif awaiting == "value" and (m := BARE_NUMBER_RE.fullmatch(t)):
            value = _number(m[1])
    except ValueError as exc:
        value_error = str(exc)
    if unit is None and awaiting == "unit":
        unit = normalise_unit(t)
    if correction_reply:
        target = pending["target_id"]
        if correction_unit:
            value, unit = pending["value"], correction_unit
    parsed_time = _time(t, context, ambiguous)

    out = {"station": station, "time": parsed_time.timestamp, "type": measure_type, "value": value, "unit": unit}
    has_details = (any(v is not None for v in out.values()) or parsed_time.date_only or ambiguous
                   or parsed_time.error or value_error)

    note, action = None, None
    if DISCARD_RE.search(t):
        intent, action = "resolve_flag", "discard"
    elif note_match:
        intent, action, note = "resolve_flag", "note", note_match[2].strip()
    elif SUBMIT_RE.search(t):
        intent = "submit_report"
    elif CANCEL_RE.fullmatch(t):
        intent = "cancel_draft"
    elif NO_SAVE_RE.search(t):
        intent = "skip_save"
    elif correction_reply or (is_correction and (has_details or target is not None or invalid_target)):
        intent = "correct_value"
    elif value is None and HISTORY_RE.search(UNSUPPORTED_DATE_RE.sub(" ", t)):
        intent = "query_history"
    elif has_details:
        intent = "log_observation"
    elif HELP_RE.search(t):
        intent = "help"
    else:
        intent = "unknown"

    return {
        "intent": intent,
        **out,
        "missing": [s for s in REQUIRED_SLOTS if out[s] is None],
        "date": parsed_time.date_only,
        "time_error": parsed_time.error,
        "value_error": value_error,
        "needs_date": parsed_time.needs_date,
        "pending_clock": parsed_time.pending_clock,
        "ambiguous": ambiguous,
        "target_id": target,  # The observation number the user gave, such as "#12".
        "invalid_target": invalid_target,
        "submit_confirmed": bool(SUBMIT_COMMAND_RE.fullmatch(command)),
        "action": action,  # Only set for resolve_flag, to "discard" or "note".
        "note": note,
    }
