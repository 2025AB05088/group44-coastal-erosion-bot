# Use Cases (D1)

**Target users:** field surveyors, field supervisors/reviewers, coastal-research data managers.
**Boundaries:** synthetic data only, with no real sensors and no real notifications (the supervisor alert is SIMULATED).

| # | Use case | Example user input | Expected behaviour | Expected output | Success criteria |
|---|---|---|---|---|---|
| UC1 | Log a complete observation | "CE-02 cliff top 18.3 m at 07:15 yesterday" | Parse all fields, look up tide, validate, save | `[SUCCESS] Saved observation #n as CLEAN`, tide line | Row saved with value in metres and tide_m |
| UC2 | Missing info, clarify over several turns | "Shoreline 40.1 m" → "CE-01" → "yesterday" plus a low-water time (the demo picks one, e.g. "yesterday 13:20" on 10 Dec 2026) | Ask one question per missing slot, keep what was given | Saved after the 3rd turn | No slot asked twice, and the record is correct |
| UC3 | Tide-window violation, then report | Shoreline at high tide → "submit report" → "note: ..." → "submit report" | `TIDE_WINDOW` flag, report held, the surveyor's note resolves the flag | `[PENDING_APPROVAL]` + `[SIMULATED]` notice, then `ACCEPTED` | Not ACCEPTED while a flag is open |
| UC4 | Inconsistent measurement and correction | "CE-06 cliff top 1180 m yesterday 10:00" → "correct it to 11.8 m" | `RANGE` (cm typed as m) and `JUMP` flags, then the correction is re-validated. A note cannot clear `RANGE` | Corrected and clean, old value in the audit log | Flags raised and the correction audited |
| UC5 | Submit a clean field report | "CE-04 beach elevation 150 cm ..." → "submit report" | 150 cm converted to 1.50 m and the report accepted | `[SUCCESS] Field report #n ACCEPTED` | Report row with status ACCEPTED |
| UC6a (neg.) | Unknown station | "What did CE-99 record last week?" | Explain that the station is not registered | `[FAILED] CE-99 is not a registered station` with the known list | Nothing saved |
| UC6b (neg.) | Gibberish | "asdf ###" | Ask the user to rephrase | "Sorry, I didn't understand that. Type 'help' ..." | No crash, nothing saved |
| UC6c (neg.) | Unavailable tide | A CE-05 shoreline reading (gauge offline) | Save, but show the failed tide lookup and flag it | `Tide lookup [FAILED]` and a `TIDE_UNAVAILABLE` flag | Reading saved as FLAGGED, never as CLEAN |
| UC6d (neg.) | Invalid timestamp | "CE-02 cliff top 18.3 m November 32 14:40" | Ask for a valid date and time | `[FAILED] That date is invalid` with a follow-up question | Nothing saved until the date and time are clear |

Transcripts of every use case: `python -m src.demo` → `evidence/transcripts/UC1.txt` … `UC6.txt`.
