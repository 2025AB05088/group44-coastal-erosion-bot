# Test Plan & Results (D4)

Run everything with `pytest -v` (69 tests). Each test builds its own temporary synthetic database,
so results do not depend on `data/coastal.db`. Use-case transcripts: `python -m src.demo`.

> Results below are from a local run (05 Dec 2026). **Re-run on Prayogshala before submission**,
> save the output as `evidence/logs/pytest_prayogshala.txt` and take a screenshot.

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
| Avg. clarification turns | Extra turns per completed observation across UC1-UC6 | 0.33 (UC2 needs 2, others 0) |
| Latency | Full `pytest` run, 69 tests incl. DB re-seeding | ~2 s total (rules only, no LLM) |

## Known defects / limitations
- Rules-based NLU: unusual phrasing ("the sea edge sat at forty metres") is not understood; the bot asks for the missing slots instead.
- Only the last observation (or `#id`) can be corrected; no bulk edits.
- Supervisor approval is SIMULATED; there is no reviewer screen in Phase I (REJECTED is reserved for Phase II).
- Tide data is a synthetic sine wave, not real tide predictions; plausibility thresholds are illustrative.
- Single-user SQLite; concurrent writers are not supported.
