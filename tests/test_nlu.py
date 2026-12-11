"""Check what the parser extracts from 30 team-written test sentences and tally its accuracy."""
from datetime import datetime, timezone

import pytest

from src.nlu import parse
from src.schemas import INTENTS, REQUIRED_SLOTS
from src.units import normalise_unit, to_metres

NOW = datetime(2026, 11, 28, 4, 30, tzinfo=timezone.utc)  # 28 Nov 2026 10:00 IST
CTX = {"now": NOW}

# (input, extra context, expected fields). Only the listed fields are checked.
CASES = [
    ("CE-03 shoreline 42.7 m at 10:40 today", {}, dict(intent="log_observation", station="CE-03", type="shoreline",
                                                       value=42.7, unit="m", time="2026-11-28T10:40:00+05:30")),
    ("Shoreline 40.1 m", {}, dict(station=None, time=None, type="shoreline", value=40.1, unit="m")),
    ("ce 1, 6:50am", {}, dict(station="CE-01", time="2026-11-28T06:50:00+05:30", value=None)),
    ("station 2 cliff top 1830 cm yesterday 07:15", {}, dict(station="CE-02", type="cliff_top", value=1830.0,
                                                             unit="cm", time="2026-11-27T07:15:00+05:30")),
    ("CE-04 beach level -0.4 m 27/11/2026 4:05 pm", {}, dict(station="CE-04", type="beach_elevation", value=-0.4,
                                                             unit="m", time="2026-11-27T16:05:00+05:30")),
    ("cliff edge at CE6 is 12.1 metres, measured 2026-11-26 09:00", {},
     dict(station="CE-06", type="cliff_top", value=12.1, unit="m", time="2026-11-26T09:00:00+05:30")),
    ("waterline 43 meters CE-03 now", {}, dict(station="CE-03", type="shoreline", value=43.0,
                                               time="2026-11-28T10:00:00+05:30")),
    ("CE-01 shoreline 4270cm", {}, dict(value=4270.0, unit="cm", time=None)),
    ("sand level 150 mm at CE-04 8am", {}, dict(type="beach_elevation", value=150.0, unit="mm",
                                                time="2026-11-28T08:00:00+05:30")),
    ("CE-02 cliff 60 ft yesterday 5pm", {}, dict(type="cliff_top", value=60.0, unit="ft",
                                                 time="2026-11-27T17:00:00+05:30")),
    ("help", {}, dict(intent="help")),
    ("what can you do?", {}, dict(intent="help")),
    ("hello there", {}, dict(intent="help")),
    ("submit report", {}, dict(intent="submit_report")),
    ("please submit today's report", {}, dict(intent="submit_report")),
    ("show history for CE-03", {}, dict(intent="query_history", station="CE-03")),
    ("What did CE-99 record last week?", {}, dict(intent="query_history", station="CE-99")),
    ("actually it should be 41.2 m", {}, dict(intent="correct_value", value=41.2, unit="m")),
    ("correct #12 to 18.3 m", {}, dict(intent="correct_value", target_id=12, value=18.3)),
    ("discard", {}, dict(intent="resolve_flag", action="discard")),
    ("discard #7", {}, dict(intent="resolve_flag", action="discard", target_id=7)),
    ("note: Marker moved after the storm", {}, dict(intent="resolve_flag", action="note",
                                                    note="Marker moved after the storm")),
    ("asdf ###", {}, dict(intent="unknown", station=None, value=None)),
    ("CE-01 or CE-02 shoreline 40 m", {}, dict(station=None, ambiguous={"station": ["CE-01", "CE-02"]})),
    ("CE-03 shoreline 42.7 m or 43 m", {}, dict(value=None, intent="log_observation")),
    ("42.5", {"awaiting": "value"}, dict(value=42.5, unit=None)),
    ("cm", {"awaiting": "unit"}, dict(unit="cm")),
    ("10:40", {"pending_date": "2026-11-26"}, dict(time="2026-11-26T10:40:00+05:30")),
    ("yesterday", {}, dict(time=None, date="2026-11-27", intent="log_observation")),
    ("CE-05 shoreline 38 m 25:99", {}, dict(station="CE-05", time=None)),
]


@pytest.mark.parametrize("text,extra,expected", CASES, ids=[c[0][:30] for c in CASES])
def test_extraction_case(text, extra, expected):
    out = parse(text, {**CTX, **extra})
    for field, value in expected.items():
        assert out[field] == value, f"{field}: got {out[field]!r}, expected {value!r}"


def test_extraction_accuracy_metric():
    """Field-extraction accuracy over all checked fields (reported in docs/test_plan.md)."""
    checked = correct = 0
    for text, extra, expected in CASES:
        out = parse(text, {**CTX, **extra})
        checked += len(expected)
        correct += sum(out[k] == v for k, v in expected.items())
    accuracy = correct / checked
    print(f"\nField-extraction accuracy: {correct}/{checked} = {accuracy:.1%}")
    assert accuracy >= 0.95


def test_parse_returns_contract_shape():
    out = parse("CE-03 shoreline 42.7 m at 10:40 today", CTX)
    assert out["intent"] in INTENTS
    assert all(slot in out for slot in REQUIRED_SLOTS)
    assert out["missing"] == []


def test_missing_lists_unfilled_slots():
    assert parse("Shoreline 40.1 m", CTX)["missing"] == ["station", "time"]


@pytest.mark.parametrize(("message", "expected"), [
    ("November 26 at 14:40", "2026-11-26T14:40:00+05:30"),
    ("14:40 on the 26th of Nov. 2025", "2025-11-26T14:40:00+05:30"),
    ("Nov 26, 2025 2:40pm", "2025-11-26T14:40:00+05:30"),
])
def test_written_out_dates(message, expected):
    assert parse(message, CTX)["time"] == expected


def test_compact_clock_after_at():
    valid = parse("CE-03 shoreline 42.7 m at 1040 today", CTX)
    assert valid["time"] == "2026-11-28T10:40:00+05:30"
    assert valid["value"] == 42.7

    invalid = parse("CE-03 shoreline 42.7 m at 2460 today", CTX)
    assert invalid["time"] is None and invalid["time_error"] == "That time is invalid."


def test_compact_clock_leaves_dates_and_values_intact():
    iso_date = parse("CE-03 shoreline 42.7 m at 2026-11-26 10:40", CTX)
    assert iso_date["time"] == "2026-11-26T10:40:00+05:30"

    measurement = parse("CE-03 shoreline at 1000 cm", CTX)
    assert measurement["value"] == 1000 and measurement["time"] is None
    assert parse("1000", {**CTX, "awaiting": "value"})["value"] == 1000

    weekday_measurement = parse("CE-03 shoreline last Sunday 1345 cm", CTX)
    assert weekday_measurement["value"] == 1345 and weekday_measurement["pending_clock"] is None


def test_unit_conversion():
    assert to_metres(4270, "cm") == 42.7
    assert to_metres(150, "mm") == 0.15
    assert to_metres(10, "ft") == 3.048
    assert to_metres(5, "furlongs") is None  # unknown unit is never guessed
    assert normalise_unit("Metres") == "m"


def test_negated_discard_and_save_are_not_commands():
    assert parse("discard nothing", CTX)["intent"] != "resolve_flag"
    assert parse("discard #12", CTX)["action"] == "discard"
    assert parse("CE-01 shoreline 40.6 m yesterday 06:30 do not save", CTX)["intent"] == "skip_save"
    assert parse("don't log this: CE-01 shoreline 40.6 m", CTX)["intent"] == "skip_save"
