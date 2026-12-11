# Test Plan & Results (D4)

Run everything with `pytest -v` (110 tests). Tests that use SQLite build temporary synthetic databases.
Run `python -m src.demo` to generate the six use-case transcripts.

The final run passed all 110 tests (log: `evidence/logs/pytest_final.txt`). The earlier Prayogshala
screenshot shows the 69-test run from 8 December 2026, before the later fixes.

## Scenario, multi-turn, negative and recovery tests

| ID | Type | Use case | Input | Expected | Actual | Pass? | pytest test |
|---|---|---|---|---|---|---|---|
| T1 | Scenario | UC1 | "CE-02 cliff top 18.3 m at 07:15 yesterday" | Saved CLEAN, tide shown | Saved CLEAN, tide line SUCCESS | ✅ | `test_T1_complete_observation_saved_with_tide` |
| T2 | Multi-turn memory | UC2 | "Shoreline 40.1 m" → "CE-01" → "yesterday hh:mm" | Station and time asked once each, value never re-asked, saved | "Which station was this?", then "What time was it measured?". The value was not asked again. "[SUCCESS] Saved ... as CLEAN" and the slots were cleared | ✅ | `test_T2_multi_turn_memory_never_reasks` |
| T3 | Scenario | UC3 | Shoreline at yesterday's high water | `TIDE_WINDOW` flag | Saved FLAGGED with TIDE_WINDOW | ✅ | `test_T3_tide_window_flag` |
| T4 | Scenario | UC4 | "CE-06 cliff top 1180 m ..." → "correct it to 11.8 m" | RANGE flag with cm hint and JUMP flag, then a clean correction with the old value audited | RANGE (cm hint) and JUMP raised, then "[SUCCESS] Corrected #24: 1180.00 m -> 11.80 m (old value kept in the audit log)" with no flags | ✅ | `test_T4_unit_mixup_flagged_then_corrected` |
| T5 | Scenario | UC3/UC5 | Flagged reading → submit → note → submit | PENDING_APPROVAL + SIMULATED, then ACCEPTED | "[PENDING_APPROVAL] Field report #1 is on hold" with "[SIMULATED] Supervisor notified", then "[SUCCESS] Field report #2 ACCEPTED" | ✅ | `test_T5_report_pending_then_accepted` |
| T6 | Ambiguity | n/a | "CE-01 or CE-02 shoreline 40 m" | Asks which station | "You mentioned more than one station (CE-01, CE-02). Which one is right?" Type and value kept | ✅ | `test_ambiguous_station_asks_which_one` |
| N1 | Negative | UC6 | "asdf ###" | Clarifying reply, no crash | "Sorry, I didn't understand ... help" | ✅ | `test_N1_gibberish_gets_clarifying_reply` |
| N2 | Negative | UC6 | Unknown station CE-99 | FAILED with reason, nothing saved | "[FAILED] CE-99 is not a registered station ..." Row count unchanged | ✅ | `test_N2_unknown_station_fails_honestly` |
| N3 | Edge | UC6 | CE-05 (tide gauge offline) | Tide FAILED shown, TIDE_UNAVAILABLE flag | "Tide lookup [FAILED]: tide gauge at CE-05 is offline" and saved FLAGGED with TIDE_UNAVAILABLE | ✅ | `test_N3_tide_unavailable_is_flagged_not_hidden` |
| N4 | Negative | n/a | "discard" with nothing saved, and "discard #1" (another session) | FAILED, no change | "[FAILED] There is no observation in this conversation to change yet." and "[FAILED] Observation #1 belongs to another session." | ✅ | `test_resolve_without_observation_fails`, `test_cannot_edit_other_sessions_records` |
| R1 | Graceful recovery | n/a | Database raises an exception during save | FAILED, "Nothing was saved", chat continues | "[FAILED] Sorry, something went wrong (disk I/O error). Nothing was saved." Row count unchanged and "help" still answered | ✅ | `test_R1_database_crash_reports_failed_and_saves_nothing` |
| R2 | Graceful recovery | n/a | Database returns "database is locked" | FAILED, no SUCCESS claimed | "[FAILED] Could not save ...: database is locked. Nothing was saved." | ✅ | `test_R2_database_locked_returns_failed_status` |
| N5 | Timestamp validation | UC6 | Impossible numeric or written-out date, invalid clock, two times, or conflicting dates | Ask for clarification, keep known fields and wait before saving | "[FAILED] That date is invalid. What date and time was this measured?" and "You mentioned more than one time (07:15, 08:15). Which one is right?". Nothing saved until clarified | ✅ | `test_invalid_date_requires_an_explicit_date_before_saving`, `test_written_out_invalid_date_cannot_be_saved_as_today`, `test_clock_clarification_keeps_the_given_date`, `test_multiple_dates_clear_an_earlier_timestamp` |
| T7 | Four-digit times | UC2 | Field note with `at 1040`, or a time reply of `2460` then `1000` | Read valid times as 10:40 and 10:00, ask again after 2460, keep the date already given | "at 1040" saved at 10:40. "2460" gave "[FAILED] That time is invalid. What time on 10 Dec?", then "1000" saved at 10:00 on the same date | ✅ | `test_compact_clock_after_at`, `test_compact_time_reply_keeps_date_after_invalid_time` |
| R3 | Data preservation | n/a | Start with stale tides in a database containing a saved observation and report | Extend tide coverage and preserve existing data and audit entries | Tide coverage extended. The saved observation, report and audit rows are unchanged | ✅ | `test_startup_refresh_preserves_existing_data` |
| N6 | Date clarification | n/a | `2 days ago at 13:00`, `last Monday 10:00`, or `last Sunday 1345` | Keep the clock time and ask for the date before saving | "[FAILED] I couldn't determine the date from that phrase. What date was the 13:00 reading taken?" The clock time is kept | ✅ | `test_unsupported_relative_date_asks_for_date_and_keeps_clock`, `test_compact_clock_after_weekday_is_carried_to_the_confirmed_date` |
| N7 | Saved reading protection | n/a | Discard at a different station or request a station change after saving | Keep the saved reading and explain how to select or replace it | "[FAILED] Observation #23 is at CE-02. Use 'discard #<id>' ..." and "[FAILED] Only the measurement value of saved observation #23 can be corrected." The reading is kept | ✅ | `test_discard_requires_a_matching_station`, `test_saved_station_correction_does_not_start_a_new_reading` |
| N8 | Repeated submissions | n/a | Repeat an observation using equivalent units, including concurrent database writes | Return one saved ID and leave the stored status intact | "[SUCCESS] Already saved as observation #24 ... No new observation was added." Two concurrent saves return one ID | ✅ | `test_exact_repeat_reuses_the_saved_id_even_with_different_units`, `test_concurrent_exact_observation_saves_return_one_id` |
| N9 | Date and value parsing | n/a | Revise a draft clock, enter `31/11`, or supply a comma-formatted value | Keep the known date, reject the invalid date, and read the whole measurement or ask for clarification | "31/11" gave "[FAILED] That date is invalid.", "1,240 cm" was saved as 12.40 m, and a clock change kept the date | ✅ | `test_draft_clock_changes_preserve_the_date`, `test_invalid_short_date_does_not_fall_back_to_today`, `test_grouped_measurement_keeps_the_whole_number` |
| N10 | Command scope | n/a | Discard with conflicting selectors, request a time-filtered report, or submit with a draft open | Explain the available command and preserve the saved rows | "[FAILED] A reading is still unfinished. Finish it or say 'cancel reading' before submitting the report." Saved rows unchanged | ✅ | `test_discard_requires_one_id_and_matching_details`, `test_scope_requests_and_unfinished_draft_cannot_submit_a_partial_report` |
| N11 | Historical validation | n/a | Log an older reading near a prior one, or look up an exact tide at the coverage boundary | Flag the possible double entry and return the recorded tide | The older reading got a DUPLICATE flag, and the exact tide reading at the end of coverage was returned with SUCCESS | ✅ | `test_historical_reading_checks_nearby_observations_even_with_newer_rows`, `test_tide_uses_an_exact_reading_at_the_end_of_coverage` |
| N12 | Report confirmation | n/a | Ask about submission or say `don't submit the report` | Wait for a direct submission command | "The report is still unsubmitted. To confirm submission, type 'submit report'." No report row created | ✅ | `test_report_questions_and_negations_require_an_explicit_command` |
| N13 | Follow-up safety | n/a | Malformed observation ID, `last night`, `last evening`, cancellation shorthand, or a correction without a unit | Preserve saved readings until a valid command or clarification is supplied | "[FAILED] Give a numeric observation ID, for example #21." A unitless correction asks "Which unit is 18.1 in for observation #26?", "last night" asks for the date, and "cancel" clears only the pending item | ✅ | `test_malformed_observation_references_never_fall_back_to_latest`, `test_last_night_and_evening_wait_for_explicit_date`, `test_cancel_shorthand_clears_only_the_unfinished_reading`, `test_unitless_correction_asks_for_unit_and_keeps_the_target` |
| N14 | Negated commands | n/a | "discard nothing" after a flagged reading, and a complete reading ending "do not save" | Nothing discarded or saved | "Sorry, I didn't understand that." (reading stays FLAGGED) and "OK, I did not save that reading. Nothing is pending." Row count unchanged | ✅ | `test_negated_discard_and_save_are_not_commands`, `test_negated_save_and_discard_change_nothing` |
| N15 | Impossible value | UC4 | "CE-06 cliff top 1180 m ..." → "note: ok" → "submit report" | Note refused, report held | "[FAILED] Could not save the note: RANGE cannot be resolved with a note. Send the corrected value or 'discard'.", then "[PENDING_APPROVAL]" | ✅ | `test_note_cannot_accept_an_impossible_value`, `test_note_cannot_resolve_an_impossible_value`, `test_report_stays_on_hold_when_a_note_targets_an_impossible_value` |
| N16 | Status labels | n/a | The same reading sent twice, and "history CE-05" with no rows | Both replies labelled | "[SUCCESS] Already saved as observation #21 ... No new observation was added." and "[SUCCESS] No observations recorded for CE-05 yet." | ✅ | `test_backend_replies_carry_a_status_label` |
| R4 | Graceful recovery | n/a | An error after the observation was written | FAILED that names the saved observation | "[FAILED] Sorry, something went wrong (display error) after observation #21 was saved. Check the station history before sending it again." Row count +1 | ✅ | `test_error_after_a_save_names_the_saved_observation` |

Module tests: 30 NLU sentences + unit conversion (M2, `test_nlu.py`), schema/seed/tide/DB (M3, `test_data.py`),
one test per validation rule + report workflow (M4, `test_validation.py`).

## Conversational-quality checklist
- [x] Handles ambiguous requests (two stations or two values → asks which one)
- [x] Asks an appropriate clarifying question (one question per missing slot, with an example)
- [x] Retains context across turns (slots, a date given without a time, last observation)
- [x] Never re-asks for information already supplied (T2)
- [x] Responds honestly when it cannot fulfil a request (the tested failure paths N2, R1, R2 and R4 return FAILED with a reason)

## Metrics

| Metric | How measured | Result | Why this metric fits the application |
|---|---|---|---|
| Field-extraction accuracy | Correct fields ÷ checked fields on 30 team-written sentences, no held-out set (`test_extraction_accuracy_metric`) | 83/83 = 100% | Every later step uses the extracted station, value, unit and time. One wrong field saves a wrong record that still looks valid |
| Flag precision / recall | Re-validate 20 seeded records: TP 4, FP 0, FN 0, TN 16 | 100% / 100% | Recall: a bad reading must not reach a field report. Precision: false alarms train surveyors to ignore flags |
| Task success rate | UC1 to UC6 replayed with `python -m src.demo`, each judged against its success criterion in the report | 6/6 | Checks the end-to-end flows a surveyor needs, not just single functions |
| Clarification questions per saved observation | Questions about missing or ambiguous fields ÷ observations saved in the replay | 4 ÷ 7 = 0.57 | Surveyors type in the field, so each question costs time. It should be 0 for a complete note and 1 per missing field otherwise |
| Test-suite pass rate (not response latency) | Full `pytest` run at the final commit, including temporary DB setup | 110/110 passed | Shows every requirement test still passes after each change. Run time is recorded in the log |

## Defects found and fixed
- A note could resolve a RANGE flag, so a report with a 1180 m cliff reading was accepted. Fixed in `db.resolve_observation` (N15).
- "discard nothing" discarded the latest reading, and a reading ending "do not save" was saved. Fixed in `nlu.py` and `dialogue.py` (N14).
- An error after a save replied "Nothing was saved" although the row existed. Fixed in `dialogue.py` (R4).
- A repeated reading and an empty history reply had no status label. Fixed in `dialogue.py` (N16).

## Known defects / limitations
- Rules-based NLU misses unusual phrasing. "The sea edge sat at forty metres at CE-01 yesterday 09:00" keeps the station and time but asks for the measurement type, and written-out numbers such as "forty metres" are not read as values.
- Corrections to saved readings apply to the measurement value only. Use the last reading or specify
  its ID. To change the station, measurement type, date or time, discard the reading by ID and log it again.
- History is limited to the five latest readings per station. Reports cover the current session.
- A surveyor's note resolves a flag (self-resolution, not supervisor approval). The supervisor notice is SIMULATED, and there is no reviewer screen or REJECTED path in Phase I.
- Tide data is a synthetic sine wave, not real tide predictions. The tide, range and jump thresholds are team-defined screening values, not survey standards.
- Built and tested for one user at a time. SQLite serialises writes, but multi-user workflows were not validated.
