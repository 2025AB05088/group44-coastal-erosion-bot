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


@pytest.mark.parametrize(("messages", "hour"), [
    (["CE-01 cliff top 12.3 m 2 days ago at 13:00"], 13),
    (["CE-01 cliff top 12.3 m", "last monday 10:00"], 10),
])
def test_unsupported_relative_date_asks_for_date_and_keeps_clock(seeded_db, messages, hour):
    replies, state = chat(*messages)
    assert f"What date was the {hour}:00 reading taken?" in replies[-1]
    assert count_obs() == 20

    observed_on = datetime.now(local_tz()).date() - timedelta(days=2)
    reply, state = handle_turn(observed_on.isoformat(), state)
    assert reply.startswith("[SUCCESS] Saved observation")
    saved = db.get_observation(state["last_obs_id"])
    measured_at = datetime.fromisoformat(saved["time"]).astimezone(local_tz())
    assert measured_at.date() == observed_on
    assert (measured_at.hour, measured_at.minute) == (hour, 0)


def test_compact_clock_after_weekday_is_carried_to_the_confirmed_date(seeded_db):
    (reply,), state = chat("ce02 last sunday 1345, 10 cm")
    assert "What date was the 13:45 reading taken?" in reply
    assert state["slots"] == {"station": "CE-02", "value": 10.0, "unit": "cm"}
    assert count_obs() == 20

    today = datetime.now(local_tz()).date()
    sunday = today - timedelta(days=today.weekday() + 1)
    reply, state = handle_turn(sunday.isoformat(), state)
    assert "What did you measure" in reply
    assert count_obs() == 20

    reply, state = handle_turn("cliff top", state)
    assert reply.startswith("[SUCCESS] Saved observation")
    saved = db.get_observation(state["last_obs_id"])
    measured_at = datetime.fromisoformat(saved["time"]).astimezone(local_tz())
    assert measured_at.date() == sunday
    assert (measured_at.hour, measured_at.minute) == (13, 45)
    assert saved["value_m"] == 0.1


def test_written_out_invalid_date_cannot_be_saved_as_today(seeded_db):
    replies, state = chat("CE-02 cliff top 18.3 m", "November 32", "November 32 14:40", "14:40")
    assert "date is invalid" in replies[1] and "date is invalid" in replies[2]
    assert "still need the observation date" in replies[3]
    assert "time" not in state["slots"] and count_obs() == 20

    now = datetime.now(local_tz())
    date_only = f"November 30, {now.year - 1}"
    reply, state = handle_turn(date_only, state)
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


def test_discard_requires_a_matching_station(seeded_db):
    _, state = chat("CE-03 cliff top 12.3 m yesterday 08:00")
    earlier = state["last_obs_id"]
    _, state = chat("CE-01 cliff top 12.3 m yesterday 08:00", state=state)
    latest = state["last_obs_id"]
    assert earlier is not None and latest is not None and earlier != latest

    replies, state = chat("discard CE-03 reading", f"discard #{latest} CE-03",
                          "discard CE-01 or CE-03", state=state)
    assert all(reply.startswith("[FAILED]") for reply in replies)
    assert f"#{latest} is at CE-01" in replies[0]
    assert db.get_observation(latest)["status"] != "DISCARDED"
    assert db.get_observation(earlier)["status"] != "DISCARDED"

    (reply,), _ = chat(f"discard #{earlier} CE-03", state=state)
    assert reply.startswith("[SUCCESS] Discarded")
    assert db.get_observation(earlier)["status"] == "DISCARDED"
    assert db.get_observation(latest)["status"] != "DISCARDED"


def test_saved_station_correction_does_not_start_a_new_reading(seeded_db):
    _, state = chat("CE-01 cliff top 12.3 m yesterday 08:00")
    obs_id = state["last_obs_id"]
    replies, state = chat("actually the station was CE-02",
                          "actually the station was CE-02 and the value was 11.5 m", state=state)
    assert all(reply.startswith("[FAILED] Only the measurement value") for reply in replies)
    assert state["slots"] == {} and count_obs() == 21
    assert db.get_observation(obs_id)["station"] == "CE-01"
    assert db.get_observation(obs_id)["value_m"] == 12.3

    (reply,), _ = chat("correct CE-01 to 11.5 m", state=state)
    assert reply.startswith("[SUCCESS] Corrected")
    assert db.get_observation(obs_id)["value_m"] == 11.5


def test_unsaved_station_can_still_be_corrected(seeded_db):
    replies, state = chat("CE-01 cliff top 12.3 m", "actually the station was CE-02", "yesterday 08:00")
    assert replies[-1].startswith("[SUCCESS] Saved observation")
    assert db.get_observation(state["last_obs_id"])["station"] == "CE-02"


def test_exact_repeat_reuses_the_saved_id_even_with_different_units(seeded_db):
    replies, state = chat("CE-01 cliff top 40 m 24 February 2023 12:34",
                          "CE-01 cliff top 4000 cm 24/02/2023 12:34")
    (saved,) = db.session_observations(state["session_id"])
    assert replies[0].startswith("[SUCCESS] Saved observation")
    assert f"Already saved as observation #{saved['id']}" in replies[1]
    assert saved["status"] == "CLEAN"


def test_draft_clock_changes_preserve_the_date(seeded_db):
    replies, state = chat("CE-02 cliff top yesterday 07:15", "actually 08:15",
                          "08:15 or 09:15", "08:15", "18.3 m")
    assert "more than one time" in replies[2]
    (saved,) = db.session_observations(state["session_id"])
    local = datetime.fromisoformat(saved["time"]).astimezone(local_tz())
    assert local.date() == datetime.now(local_tz()).date() - timedelta(days=1)
    assert (local.hour, local.minute) == (8, 15)


def test_invalid_short_date_does_not_fall_back_to_today(seeded_db):
    (reply,), state = chat("CE-03 cliff top 18.3 m at 08:00 on 31/11")
    assert "date is invalid" in reply
    assert not db.session_observations(state["session_id"])


def test_grouped_measurement_keeps_the_whole_number(seeded_db):
    replies, state = chat("CE-03 cliff top 12,3 m yesterday 08:00", "1,250 cm")
    assert "decimal point" in replies[0]
    assert "12.50 m" in replies[1]
    (saved,) = db.session_observations(state["session_id"])
    assert saved["value_m"] == 12.5


def test_discard_requires_one_id_and_matching_details(seeded_db):
    _, state = chat("CE-01 cliff top 40 m 24 February 2023 12:34",
                    "CE-01 cliff top 41 m 24 February 2023 16:00")
    first, second = db.session_observations(state["session_id"])
    replies, state = chat(f"discard #{first['id']} or #{second['id']}",
                          "discard CE-01 on 24 February 2023 at 12:34",
                          "discard #0", state=state)
    assert "one observation ID" in replies[0]
    assert "does not match" in replies[1]
    assert "not found" in replies[2]
    assert db.session_observations(state["session_id"]) == [first, second]


def test_scope_requests_and_unfinished_draft_cannot_submit_a_partial_report(seeded_db):
    replies, state = chat("CE-01 cliff top 40 m 24 February 2023 12:34",
                          "submit today's report", "history CE-01 last week",
                          "CE-03 cliff top 12.3 m", "submit report", "discard", "cancel reading")
    assert all(replies[i].startswith("[FAILED]") for i in (1, 2, 4, 5))
    assert "cleared the unfinished reading" in replies[6]
    assert len(db.session_observations(state["session_id"])) == 1
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM field_reports").fetchone()[0] == 0

    (reply,), _ = chat("submit report", state=state)
    assert "ACCEPTED with 1 observation" in reply


def test_report_questions_and_negations_require_an_explicit_command(seeded_db):
    _, state = chat("CE-01 cliff top 40 m 24 February 2023 12:34")
    replies, state = chat("don't submit the report", "don’t submit the report",
                          "is it safe to submit the report?", "should i submit the report",
                          "submit report?", "yes", state=state)
    assert all("To confirm submission, type 'submit report'" in reply for reply in replies[:-1])
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM field_reports").fetchone()[0] == 0

    (reply,), _ = chat("please submit the report", state=state)
    assert "ACCEPTED" in reply
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM field_reports").fetchone()[0] == 1


def test_malformed_observation_references_never_fall_back_to_latest(seeded_db):
    _, state = chat("CE-01 cliff top 140 m 24 February 2023 12:34")
    obs_id = state["last_obs_id"]
    replies, state = chat("correct #abc to 3 m", f"correct #{obs_id}abc to 3 m",
                          "correct # to 3 m", "discard #abc", "note #abc: test", state=state)
    assert all("numeric observation ID" in reply for reply in replies)
    saved = db.get_observation(obs_id)
    assert saved["value_m"] == 140.0 and saved["status"] == "FLAGGED"
    assert state["slots"] == {}


@pytest.mark.parametrize(("phrase", "clock"), [("last night", "23:00"), ("last evening", "18:00")])
def test_last_night_and_evening_wait_for_explicit_date(seeded_db, phrase, clock):
    (reply,), state = chat(f"CE-02 cliff top 18.3 m {phrase} {clock}")
    assert f"What date was the {clock} reading taken?" in reply
    assert not db.session_observations(state["session_id"])

    observed_on = datetime.now(local_tz()).date() - timedelta(days=1)
    (reply,), state = chat(observed_on.isoformat(), state=state)
    assert reply.startswith("[SUCCESS] Saved observation")
    (saved,) = db.session_observations(state["session_id"])
    local = datetime.fromisoformat(saved["time"]).astimezone(local_tz())
    assert local.date() == observed_on and local.strftime("%H:%M") == clock


@pytest.mark.parametrize("command", ["cancel", "never mind"])
def test_cancel_shorthand_clears_only_the_unfinished_reading(seeded_db, command):
    _, state = chat("CE-01 cliff top 40 m 24 February 2023 12:34")
    saved = db.session_observations(state["session_id"])
    replies, state = chat("CE-02 cliff top 18.3 m last night 23:00", command, state=state)
    assert "cleared the unfinished reading" in replies[1]
    assert not state["slots"] and not state["awaiting"] and not state["pending_clock"]
    assert db.session_observations(state["session_id"]) == saved


def test_unitless_correction_asks_for_unit_and_keeps_the_target(seeded_db):
    _, state = chat("CE-01 cliff top 40 m 24 February 2023 12:34",
                    "CE-02 cliff top 18.3 m 24 February 2023 12:34")
    older, latest = db.session_observations(state["session_id"])
    replies, state = chat("correct it to 41", "cancel", f"correct #{older['id']} to 41",
                          "kg", "submit report", state=state)
    assert f"Which unit is 41 in for observation #{latest['id']}" in replies[0]
    assert "cancelled the pending correction" in replies[1]
    assert all(f"Which unit is 41 in for observation #{older['id']}" in reply for reply in replies[2:4])
    assert "correction is waiting for a unit" in replies[4]
    assert db.session_observations(state["session_id"]) == [older, latest]

    (reply,), state = chat("cm", state=state)
    assert f"Corrected #{older['id']}" in reply and "0.41 m" in reply
    assert db.get_observation(older["id"])["value_m"] == 0.41
    assert db.get_observation(latest["id"]) == latest
    assert state["pending_correction"] is None


def test_historical_reading_checks_nearby_observations_even_with_newer_rows(seeded_db):
    original = {"station": "CE-01", "time": "2023-02-24T12:34:00+05:30", "type": "cliff_top", "value_m": 40.0}
    first = db.save_observation(original, {}, [], "historical")
    for day in range(1, 24):
        newer = {**original, "time": f"2023-03-{day:02d}T10:00:00+05:30"}
        assert db.save_observation(newer, {}, [], "historical")["status"] == Status.SUCCESS

    (reply,), _ = chat("CE-01 cliff top 39 m 24 February 2023 12:38")
    assert "DUPLICATE" in reply and f"#{first['id']}" in reply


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


def test_error_after_a_save_names_the_saved_observation(seeded_db, monkeypatch):
    def broken(flags):
        raise RuntimeError("display error")
    monkeypatch.setattr(dialogue, "_flags_block", broken)
    before = count_obs()
    replies, state = chat("CE-02 cliff top 18.3 m yesterday 07:15")
    assert count_obs() == before + 1
    assert replies[0].startswith(f"[{Status.FAILED}]") and "Nothing was saved" not in replies[0]
    assert f"observation #{state['last_obs_id']} was saved" in replies[0]
    assert "turn_writes" not in state


def test_backend_replies_carry_a_status_label(seeded_db):
    replies, _ = chat("CE-02 cliff top 18.3 m yesterday 07:15", "CE-02 cliff top 18.3 m yesterday 07:15",
                      "history CE-05")
    assert replies[1].startswith(f"[{Status.SUCCESS}] Already saved as observation #")
    assert replies[2] == f"[{Status.SUCCESS}] No observations recorded for CE-05 yet."


def test_negated_save_and_discard_change_nothing(seeded_db):
    before = count_obs()
    replies, state = chat("CE-01 shoreline 40.6 m yesterday 06:30 do not save")
    assert count_obs() == before and "did not save" in replies[0] and not state["slots"]
    replies, state = chat(f"CE-03 shoreline 42.7 m {yesterday_at('CE-03', low=False)}", "discard nothing")
    assert "Discarded" not in replies[1]
    assert db.get_observation(state["last_obs_id"])["status"] == "FLAGGED"


def test_note_cannot_accept_an_impossible_value(seeded_db):
    replies, _ = chat("CE-06 cliff top 1180 m yesterday 10:00", "note: ok", "submit report",
                      "correct it to 11.8 m", "submit report")
    assert replies[1].startswith(f"[{Status.FAILED}]") and "RANGE" in replies[1]
    assert replies[2].startswith(f"[{Status.PENDING_APPROVAL}]")
    assert "ACCEPTED" in replies[4]
