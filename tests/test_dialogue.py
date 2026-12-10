"""End-to-end conversation tests: scenarios, multi-turn memory, negatives, graceful recovery."""
from datetime import datetime, timedelta

import pytest

from data.seed import tide_extreme
from src import db, dialogue
from src.dialogue import handle_turn, new_state
from src.schemas import Status, local_tz


def yesterday_at(station, low):
    day = datetime.now(local_tz()).date() - timedelta(days=1)
    return f"yesterday {tide_extreme(station, day, low):%H:%M}"


def chat(*messages, state=None):
    state = state or new_state()
    replies = []
    for m in messages:
        reply, state = handle_turn(m, state)
        replies.append(reply)
    return replies, state


def count_obs():
    return db.connect().execute("SELECT COUNT(*) FROM observations").fetchone()[0]


def test_turn_never_crashes():
    reply, _ = handle_turn("hello", new_state())
    assert isinstance(reply, str) and reply


# --- T1-T5: scenario tests (use cases UC1-UC5) ---

def test_T1_complete_observation_saved_with_tide(seeded_db):
    (reply,), _ = chat("CE-02 cliff top 18.3 m at 07:15 yesterday")
    assert reply.startswith("[SUCCESS] Saved observation") and "as CLEAN" in reply
    assert "Tide" in reply and "[SUCCESS]" in reply


def test_T2_multi_turn_memory_never_reasks(seeded_db):
    replies, state = chat("Shoreline 40.1 m", "CE-01", yesterday_at("CE-01", low=True))
    assert "Which station" in replies[0] and "What time" in replies[1]
    assert "What was the reading" not in " ".join(replies)          # value given in turn 1, never asked again
    assert sum("Which station" in r for r in replies) == 1
    assert replies[2].startswith("[SUCCESS]") and "40.10 m" in replies[2]
    assert state["slots"] == {}                                     # cleared after saving


def test_T3_tide_window_flag(seeded_db):
    (reply,), _ = chat(f"CE-03 shoreline 42.7 m {yesterday_at('CE-03', low=False)}")
    assert "as FLAGGED" in reply and "TIDE_WINDOW" in reply


def test_T4_unit_mixup_flagged_then_corrected(seeded_db):
    (flagged, corrected), state = chat("CE-06 cliff top 1180 m yesterday 10:00", "correct it to 11.8 m")
    assert "RANGE" in flagged and "centimetres" in flagged
    assert corrected.startswith("[SUCCESS] Corrected") and "clean" in corrected
    audit = db.connect().execute("SELECT detail FROM audit_log WHERE action = 'correct_observation'").fetchone()
    assert "1180" in audit["detail"]                                # old value kept for the audit trail


def test_T5_report_pending_then_accepted(seeded_db):
    replies, _ = chat(f"CE-03 shoreline 42.7 m {yesterday_at('CE-03', low=False)}", "submit report",
                      "note: storm survey requested by supervisor, 42.7 m intended", "submit report")
    assert replies[1].startswith("[PENDING_APPROVAL]") and "[SIMULATED]" in replies[1]
    assert replies[2].startswith("[SUCCESS] Kept")
    assert replies[3].startswith("[SUCCESS]") and "ACCEPTED" in replies[3]


def test_invalid_date_requires_an_explicit_date_before_saving(seeded_db):
    replies, state = chat("CE-02 cliff top 18.3 m at 07:15 on 31/11/2026", "07:15")
    assert "date is invalid" in replies[0]
    assert "still need the observation date" in replies[1]
    assert count_obs() == 20

    response, state = handle_turn("yesterday 07:15", state)
    assert response.startswith("[SUCCESS]") and "CE-02 cliff top 18.30 m" in response
    saved = db.get_observation(state["last_obs_id"])
    yesterday = datetime.now(local_tz()).date() - timedelta(days=1)
    assert datetime.fromisoformat(saved["time"]).astimezone(local_tz()).date() == yesterday


def test_written_out_invalid_date_cannot_be_saved_as_today(seeded_db):
    replies, state = chat("CE-02 cliff top 18.3 m", "November 32", "November 32 14:40", "14:40")
    assert "date is invalid" in replies[1] and "date is invalid" in replies[2]
    assert "still need the observation date" in replies[3]
    assert "time" not in state["slots"] and count_obs() == 20

    now = datetime.now(local_tz())
    date_only = f"November 30, {now.year - 1}"
    reply, state = handle_turn(date_only, state)
    assert "What time on 30 Nov" in reply
    reply, state = handle_turn("14:40", state)
    assert reply.startswith("[SUCCESS]") and f"30 Nov {now.year - 1} 14:40" in reply


@pytest.mark.parametrize("entered, question", [
    ("07:15 or 8am yesterday", "more than one time"),
    ("25:99 yesterday", "time is invalid"),
])
def test_clock_clarification_keeps_the_given_date(seeded_db, entered, question):
    (reply,), state = chat(f"CE-02 cliff top 18.3 m at {entered}")
    assert question in reply
    assert count_obs() == 20

    reply, state = handle_turn("08:00", state)
    assert reply.startswith("[SUCCESS]")
    saved = db.get_observation(state["last_obs_id"])
    measured_at = datetime.fromisoformat(saved["time"]).astimezone(local_tz())
    assert measured_at.date() == datetime.now(local_tz()).date() - timedelta(days=1)
    assert (measured_at.hour, measured_at.minute) == (8, 0)


def test_multiple_dates_clear_an_earlier_timestamp(seeded_db):
    replies, state = chat("CE-02 cliff top yesterday 07:15",
                          "Actually it was yesterday or today, 18.3 m")
    assert "more than one date" in replies[1] and count_obs() == 20
    reply, state = handle_turn("yesterday 08:00", state)
    assert reply.startswith("[SUCCESS]")


def test_compact_time_reply_keeps_date_after_invalid_time(seeded_db):
    replies, state = chat("CE-02 cliff top 18.3 m yesterday", "2460")
    assert "What time on" in replies[0] and "1040" in replies[0]
    assert "That time is invalid" in replies[1] and "1040" in replies[1]
    assert count_obs() == 20

    reply, state = handle_turn("1000", state)
    assert reply.startswith("[SUCCESS]")
    saved = db.get_observation(state["last_obs_id"])
    measured_at = datetime.fromisoformat(saved["time"]).astimezone(local_tz())
    assert measured_at.date() == datetime.now(local_tz()).date() - timedelta(days=1)
    assert (measured_at.hour, measured_at.minute) == (10, 0)


def test_ambiguous_station_asks_which_one(seeded_db):
    replies, state = chat("CE-01 or CE-02 shoreline 40 m", "CE-01")
    assert "more than one station" in replies[0]
    assert state["slots"]["station"] == "CE-01" and "What time" in replies[1]


# --- N1-N3: negative / edge cases ---

def test_N1_gibberish_gets_clarifying_reply(seeded_db):
    (reply,), _ = chat("asdf ###")
    assert "didn't understand" in reply and "help" in reply


def test_N2_unknown_station_fails_honestly(seeded_db):
    replies, state = chat("CE-99 shoreline 40 m yesterday 08:00")
    assert replies[0].startswith("[FAILED]") and "CE-99" in replies[0]
    assert "station" not in state["slots"] and count_obs() == 20     # nothing saved


def test_N3_tide_unavailable_is_flagged_not_hidden(seeded_db):
    (reply,), _ = chat("CE-05 shoreline 38 m yesterday 08:00")
    assert "Tide lookup [FAILED]" in reply and "TIDE_UNAVAILABLE" in reply


def test_resolve_without_observation_fails(seeded_db):
    (reply,), _ = chat("discard")
    assert reply.startswith("[FAILED]")


def test_cannot_edit_other_sessions_records(seeded_db):
    (reply,), _ = chat("discard #1")
    assert reply.startswith("[FAILED]") and "another session" in reply


# --- R1-R2: graceful recovery ---

def test_R1_database_crash_reports_failed_and_saves_nothing(seeded_db, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("disk I/O error")
    monkeypatch.setattr(dialogue.db, "save_observation", broken)
    (reply,), state = chat("CE-02 cliff top 18.3 m at 07:15 yesterday")
    assert reply.startswith(f"[{Status.FAILED}]") and "Nothing was saved" in reply
    assert count_obs() == 20
    (reply2,), _ = chat("help", state=state)                        # conversation continues
    assert "Log:" in reply2


def test_R2_database_locked_returns_failed_status(seeded_db, monkeypatch):
    monkeypatch.setattr(dialogue.db, "save_observation",
                        lambda *a, **k: {"status": Status.FAILED, "reason": "database is locked"})
    (reply,), _ = chat("CE-02 cliff top 18.3 m at 07:15 yesterday")
    assert reply.startswith("[FAILED] Could not save") and "SUCCESS" not in reply
