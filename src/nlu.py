"""Language understanding: intent detection + entity extraction + normalisation.

Owner: M2
Approach (planned): rules/regex + dateparser first; optional LLM API fallback (LLM_ENABLED=true)
that must return the same JSON shape. If the API call fails, fall back to the rule result.
"""
from src.schemas import REQUIRED_SLOTS


def parse(text: str, context: dict) -> dict:
    """Turn one user message into structured fields.

    Example:
        parse("CE-03 shoreline 42.7 m at 10:40 today", {}) ->
        {"intent": "log_observation", "station": "CE-03", "time": "2026-11-28T10:40:00+05:30",
         "type": "shoreline", "value": 42.7, "unit": "m", "missing": []}

    `context` is the dialogue state, so short answers like "CE-01" can fill a slot the bot asked for.
    Fields that are not found must be None and listed in "missing".

    TODO(M2): intent rules, station regex (CE-\\d{2}), dateparser for time, measurement keywords,
              value + unit extraction, units.to_metres(), optional LLM fallback.
    """
    return {"intent": "unknown", **{slot: None for slot in REQUIRED_SLOTS}, "missing": list(REQUIRED_SLOTS)}
