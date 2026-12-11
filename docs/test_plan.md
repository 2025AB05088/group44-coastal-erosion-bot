# Test Plan & Results (D4)

Run everything with `pytest -v` (103 tests). Tests that use SQLite build temporary synthetic databases.
Run `python -m src.demo` to generate the six use-case transcripts.

The local run on 11 December 2026 passed all 103 tests in 3.01 s with the pinned dependencies
on Python 3.12.16. The earlier Prayogshala screenshot shows the 69-test run.

## Scenario, multi-turn, negative and recovery tests

| ID | Type | Use case | Input | Expected | Actual | Pass? | pytest test |
|---|---|---|---|---|---|---|---|
| T1 | Scenario | UC1 | "CE-02 cliff top 18.3 m at 07:15 yesterday" | Saved CLEAN, tide shown | Saved CLEAN, tide line SUCCESS | ✅ | `test_T1_complete_observation_saved_with_tide` |
| T2 | Multi-turn memory | UC2 | "Shoreline 40.1 m" → "CE-01" → "yesterday hh:mm" | Station and time asked once each, value never re-asked, saved | As expected; slots cleared after save | ✅ | `test_T2_multi_turn_memory_never_reasks` |
| T3 | Scenario | UC3 | Shoreline at yesterday's high water | `TIDE_WINDOW` flag | Saved FLAGGED with TIDE_WINDOW | ✅ | `test_T3_tide_window_flag` |
| T4 | Scenario | UC4 | "CE-06 cliff top 1180 m ..." → "correct it to 11.8 m" | RANGE flag with cm hint; correction clean; old value audited | As expected | ✅ | `test_T4_unit_mixup_flagged_then_corrected` |
| T5 | Scenario | UC3/UC5 | Flagged reading → submit → note → submit | PENDING_APPROVAL + SIMULATED, then ACCEPTED | As expected | ✅ | `test_T5_report_pending_then_accepted` |
| T6 | Ambiguity | — | "CE-01 or CE-02 shoreline 40 m" | Asks which station | Asks; keeps type and value | ✅ | `test_ambiguous_station_asks_which_one` |
| N1 | Negative | UC6 | "asdf ###" | Clarifying reply, no crash | "Sorry, I didn't understand ... help" | ✅ | `test_N1_gibberish_gets_clarifying_reply` |
| N2 | Negative | UC6 | Unknown station CE-99 | FAILED with reason, nothing saved | FAILED; row count unchanged | ✅ | `test_N2_unknown_station_fails_honestly` |
| N3 | Edge | UC6 | CE-05 (tide gauge offline) | Tide FAILED shown, TIDE_UNAVAILABLE flag | As expected | ✅ | `test_N3_tide_unavailable_is_flagged_not_hidden` |
| N4 | Negative | — | "discard" with nothing saved; "discard #1" (other session) | FAILED, no change | As expected | ✅ | `test_resolve_without_observation_fails`, `test_cannot_edit_other_sessions_records` |
| R1 | Graceful recovery | — | Database raises an exception during save | FAILED, "Nothing was saved", chat continues | As expected | ✅ | `test_R1_database_crash_reports_failed_and_saves_nothing` |
| R2 | Graceful recovery | — | Database returns "database is locked" | FAILED, no SUCCESS claimed | As expected | ✅ | `test_R2_database_locked_returns_failed_status` |
| N5 | Timestamp validation | UC6 | Impossible numeric or written-out date, invalid clock, two times, or conflicting dates | Ask for clarification, keep known fields and wait before saving | As expected | ✅ | `test_invalid_date_requires_an_explicit_date_before_saving`, `test_written_out_invalid_date_cannot_be_saved_as_today`, `test_clock_clarification_keeps_the_given_date`, `test_multiple_dates_clear_an_earlier_timestamp` |
| T7 | Four-digit times | UC2 | Field note with `at 1040`, or a time reply of `2460` then `1000` | Read valid times as 10:40 and 10:00, ask again after 2460, keep the date already given | As expected | ✅ | `test_compact_clock_after_at`, `test_compact_time_reply_keeps_date_after_invalid_time` |
| R3 | Data preservation | — | Start with stale tides in a database containing a saved observation and report | Extend tide coverage and preserve existing data and audit entries | As expected | ✅ | `test_startup_refresh_preserves_existing_data` |
| N6 | Date clarification | — | `2 days ago at 13:00`, `last Monday 10:00`, or `last Sunday 1345` | Keep the clock time and ask for the date before saving | As expected | ✅ | `test_unsupported_relative_date_asks_for_date_and_keeps_clock`, `test_compact_clock_after_weekday_is_carried_to_the_confirmed_date` |
| N7 | Saved reading protection | — | Discard at a different station or request a station change after saving | Keep the saved reading and explain how to select or replace it | As expected | ✅ | `test_discard_requires_a_matching_station`, `test_saved_station_correction_does_not_start_a_new_reading` |
| N8 | Repeated submissions | — | Repeat an observation using equivalent units, including concurrent database writes | Return one saved ID and leave the stored status intact | As expected | ✅ | `test_exact_repeat_reuses_the_saved_id_even_with_different_units`, `test_concurrent_exact_observation_saves_return_one_id` |
| N9 | Date and value parsing | — | Revise a draft clock, enter `31/11`, or supply a comma-formatted value | Keep the known date, reject the invalid date, and read the whole measurement or ask for clarification | As expected | ✅ | `test_draft_clock_changes_preserve_the_date`, `test_invalid_short_date_does_not_fall_back_to_today`, `test_grouped_measurement_keeps_the_whole_number` |
| N10 | Command scope | — | Discard with conflicting selectors, request a time-filtered report, or submit with a draft open | Explain the available command and preserve the saved rows | As expected | ✅ | `test_discard_requires_one_id_and_matching_details`, `test_scope_requests_and_unfinished_draft_cannot_submit_a_partial_report` |
| N11 | Historical validation | — | Log an older reading near a prior one, or look up an exact tide at the coverage boundary | Flag the possible double entry and return the recorded tide | As expected | ✅ | `test_historical_reading_checks_nearby_observations_even_with_newer_rows`, `test_tide_uses_an_exact_reading_at_the_end_of_coverage` |
| N12 | Report confirmation | — | Ask about submission or say `don't submit the report` | Wait for a direct submission command | As expected | ✅ | `test_report_questions_and_negations_require_an_explicit_command` |
| N13 | Follow-up safety | — | Malformed observation ID, `last night`, `last evening`, cancellation shorthand, or a correction without a unit | Preserve saved readings until a valid command or clarification is supplied | As expected | ✅ | `test_malformed_observation_references_never_fall_back_to_latest`, `test_last_night_and_evening_wait_for_explicit_date`, `test_cancel_shorthand_clears_only_the_unfinished_reading`, `test_unitless_correction_asks_for_unit_and_keeps_the_target` |

Module tests: 30 NLU sentences + unit conversion (M2, `test_nlu.py`), schema/seed/tide/DB (M3, `test_data.py`),
one test per validation rule + report workflow (M4, `test_validation.py`).

## Conversational-quality checklist
- [x] Handles ambiguous requests (two stations or two values → asks which one)
- [x] Asks an appropriate clarifying question (one question per missing slot, with an example)
- [x] Retains context across turns (slots, a date given without a time, last observation)
- [x] Never re-asks for information already supplied (T2)
- [x] Responds honestly when it cannot fulfil a request (FAILED with reason, never false SUCCESS)

## Metrics

| Metric | How measured | Result |
|---|---|---|
| Field-extraction accuracy | Correct fields / checked fields on 30 test sentences (`test_extraction_accuracy_metric`) | 83/83 = 100% |
| Flag precision / recall | Re-validate 20 seeded records (16 good, 4 deliberately bad) | Precision 100%, recall 100% |
| Task success rate | Use cases completed / attempted (`python -m src.demo`) | 6/6 |
| Avg. clarification turns | Questions about missing or ambiguous observation fields before each save in the recorded replay | 4 questions across 7 saves, about 0.57 per save |
| Test suite runtime | Full local `pytest` run, including temporary DB setup | 3.01 s for 103 tests |

## Known defects / limitations
- Rules-based NLU: unusual phrasing ("the sea edge sat at forty metres") is not understood; the bot asks for the missing slots instead.
- Corrections to saved readings apply to the measurement value only. Use the last reading or specify
  its ID. To change the station, measurement type, date or time, discard the reading by ID and log it again.
- History is limited to the five latest readings per station. Reports cover the current session.
- Supervisor approval is SIMULATED; there is no reviewer screen in Phase I (REJECTED is reserved for Phase II).
- Tide data is a synthetic sine wave, not real tide predictions; plausibility thresholds are illustrative.
- Single-user SQLite; concurrent writers are not supported.
