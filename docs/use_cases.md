# Use Cases (D1)

The bot is for field surveyors, field supervisors and reviewers, and coastal research data managers.

The bot uses only synthetic data and runs without real sensors or notifications. The supervisor alert is marked `SIMULATED`.

| # | Use case | Example user input | Expected behaviour | Expected output | Success criteria |
|---|---|---|---|---|---|
| UC1 | Log a complete observation | "CE-02 cliff top 18.3 m at 07:15 yesterday" | Parse all the fields, look up the tide, then validate and save the observation | `[SUCCESS] Saved observation #n as CLEAN` with a tide line | The saved row has the value in metres and includes `tide_m` |
| UC2 | Fill in missing details over several turns | "Shoreline 40.1 m" → "CE-01" → "yesterday 09:10" | Ask one question per missing field and keep the details already given | The observation is saved after the third turn | Each missing field is asked for once, and the saved record is correct |
| UC3 | Submit a report after a tide-window violation | Shoreline at high tide → "submit report" → "note: ..." → "submit report" | Raise a `TIDE_WINDOW` flag and hold the report until the note resolves the flag | `[PENDING_APPROVAL]` with a `[SIMULATED]` notice, then `ACCEPTED` | The report can only be accepted after all flags are resolved |
| UC4 | Correct an inconsistent measurement | "CE-06 cliff top 1180 m yesterday 10:00" → "correct it to 11.8 m" | Raise `RANGE` (cm typed as m) and `JUMP` flags, then validate the corrected value | The corrected record is clean, and the audit log keeps the old value | The flags are raised and the correction is recorded in the audit log |
| UC5 | Submit a clean field report | "CE-04 beach elevation 150 cm ..." → "submit today's report" | Convert 150 cm to 1.50 m and accept the report | `[SUCCESS] Field report #n ACCEPTED` | The report row has status `ACCEPTED` |
| UC6 (negative) | Handle an unknown station, gibberish, or unavailable tide data | "What did CE-99 record last week?", "asdf ###", CE-05 reading | Report the failure or ask for clarification without crashing | `[FAILED]` with a reason, and a `TIDE_UNAVAILABLE` flag for missing tide data | The bot handles each case without crashing or falsely reporting `SUCCESS` |

Run `python -m src.demo` to generate a transcript for each use case, from `evidence/transcripts/UC1.txt` through `evidence/transcripts/UC6.txt`.
