"""Validation rules, flag precision/recall on seeded bad records, report workflow."""

from datetime import datetime, timedelta, timezone

from src import db
from src.report import submit_report
from src.schemas import Status
from src.tide import get_tide
from src.validation import validate

OK_TIDE = {"status": Status.SUCCESS, "tide_m": 0.4, "trend": "falling"}
T = "2026-11-28T10:40:00+05:30"


def obs(**kw):
    return {"station": "CE-01", "time": T, "type": "shoreline", "value_m": 40.0, **kw}


def hist(value, days_before, status="CLEAN", id=1, type="shoreline"):
    t = datetime.fromisoformat(T) - timedelta(days=days_before)
    return {"id": id, "station": "CE-01", "time": t.isoformat(), "type": type, "value_m": value, "status": status}


def rules(flags):
    return {f["rule"] for f in flags}


def test_clean_observation_has_no_flags():
    assert validate(obs(), OK_TIDE, [hist(40.3, 7)]) == []


def test_future_time():
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert rules(validate(obs(time=future), OK_TIDE, [])) == {"FUTURE_TIME"}


def test_range_and_unit_mixup_hint():
    flags = validate(obs(value_m=4270.0), OK_TIDE, [])
    assert rules(flags) == {"RANGE"} and "centimetres" in flags[0]["message"]


def test_tide_window():
    assert rules(validate(obs(), {**OK_TIDE, "tide_m": 1.9}, [])) == {"TIDE_WINDOW"}


def test_tide_window_ignored_for_cliffs():
    assert validate(obs(type="cliff_top", value_m=18.0), {**OK_TIDE, "tide_m": 1.9}, []) == []


def test_tide_unavailable():
    assert rules(validate(obs(), {"status": Status.FAILED, "reason": "offline"}, [])) == {"TIDE_UNAVAILABLE"}


def test_jump_vs_last_accepted_reading():
    assert rules(validate(obs(value_m=46.0), OK_TIDE, [hist(40.0, 1)])) == {"JUMP"}
    assert validate(obs(value_m=41.5), OK_TIDE, [hist(40.0, 1)]) == []           # 1.5 m in a day is fine
    assert validate(obs(value_m=46.0), OK_TIDE, [hist(40.0, 1, status="FLAGGED")]) == []  # bad rows ignored


def test_duplicate_within_ten_minutes():
    near = {**hist(40.0, 0), "time": "2026-11-28T10:35:00+05:30"}
    assert rules(validate(obs(), OK_TIDE, [near])) == {"DUPLICATE"}


def test_flag_precision_and_recall_on_seeded_records(seeded_db):
    """Re-validate every seeded observation against the records before it; compare with its label."""
    rows = db.connect().execute("SELECT * FROM observations WHERE session_id = 'seed' ORDER BY observed_at").fetchall()
    tp = fp = fn = 0
    for i, r in enumerate(rows):
        candidate = {"id": r["id"], "station": r["station_id"], "time": r["observed_at"],
                     "type": r["measure_type"], "value_m": r["value_m"]}
        history = [{"id": h["id"], "time": h["observed_at"], "type": h["measure_type"], "value_m": h["value_m"],
                    "status": h["status"], "station": h["station_id"]}
                   for h in rows[:i] if h["station_id"] == r["station_id"]]
        flags = validate(candidate, get_tide(r["station_id"], r["observed_at"]), history)
        bad = r["seed_label"] != "GOOD"
        if bad:
            assert r["seed_label"] in rules(flags), f"#{r['id']} should trip {r['seed_label']}, got {rules(flags)}"
        tp += bad and bool(flags)
        fp += (not bad) and bool(flags)
        fn += bad and not flags
    precision, recall = tp / (tp + fp), tp / (tp + fn)
    print(f"\nFlag precision {precision:.0%}, recall {recall:.0%} on {len(rows)} seeded records")
    assert precision == 1.0 and recall == 1.0


def test_report_fails_with_no_observations(seeded_db):
    result = submit_report("empty-session")
    assert result["status"] == Status.FAILED


def test_report_blocked_then_accepted_after_resolution(seeded_db):
    saved = db.save_observation(obs(), OK_TIDE, [{"rule": "TIDE_WINDOW", "severity": "flag", "message": "x"}], "s1")
    blocked = submit_report("s1")
    assert blocked["status"] == Status.PENDING_APPROVAL
    assert blocked["report_status"] != "ACCEPTED" and blocked["open_flags"]
    assert blocked["notification"] == Status.SIMULATED

    db.resolve_observation(saved["id"], "supervisor approved high-water survey")
    accepted = submit_report("s1")
    assert accepted["status"] == Status.SUCCESS and accepted["report_status"] == "ACCEPTED"
    assert accepted["open_flags"] == []


def test_report_stays_on_hold_when_a_note_targets_an_impossible_value(seeded_db):
    saved = db.save_observation(obs(value_m=4000.0), OK_TIDE,
                                [{"rule": "RANGE", "severity": "flag", "message": "x"}], "s-range")
    assert db.resolve_observation(saved["id"], "ok")["status"] == Status.FAILED
    held = submit_report("s-range")
    assert held["status"] == Status.PENDING_APPROVAL and held["open_flags"][0]["rule"] == "RANGE"
