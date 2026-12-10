# Use Cases (D1)

**Target users:** field surveyors, field supervisors/reviewers, coastal-research data managers.
**Boundaries:** synthetic data only; no real sensors, no real notifications (supervisor alert is SIMULATED).

| # | Use case | Example user input | Expected behaviour | Expected output | Success criteria |
|---|---|---|---|---|---|
| UC1 | Log a complete observation | "CE-02 cliff top 18.3 m at 07:15 yesterday" | Parse all fields, look up tide, validate, save | `[SUCCESS] Saved observation #n as CLEAN`, tide line | Row saved with value in metres and tide_m |
| UC2 | Missing info, clarify over several turns | "Shoreline 40.1 m" → "CE-01" → "yesterday 09:10" | Ask one question per missing slot, keep what was given | Saved after the 3rd turn | No slot asked twice; correct record |
| UC3 | Tide-window violation, then report | Shoreline at high tide → "submit report" → "note: ..." → "submit report" | `TIDE_WINDOW` flag; report held; note resolves flag | `[PENDING_APPROVAL]` + `[SIMULATED]` notice, then `ACCEPTED` | Never ACCEPTED while a flag is open |
| UC4 | Inconsistent measurement and correction | "CE-06 cliff top 1180 m yesterday 10:00" → "correct it to 11.8 m" | `RANGE` (cm typed as m) and `JUMP` flags; correction re-validated | Corrected, clean; old value in audit log | Flags raised; correction audited |
| UC5 | Submit a clean field report | "CE-04 beach elevation 150 cm ..." → "submit report" | 150 cm converted to 1.50 m; report accepted | `[SUCCESS] Field report #n ACCEPTED` | Report row with status ACCEPTED |
| UC6 (neg.) | Unknown station, gibberish, unavailable tide or invalid timestamp | "What did CE-99 record last week?", "asdf ###", a CE-05 shoreline reading, or "November 32 14:40" | Explain the failure or ask for clarification | `[FAILED]` with reason, `TIDE_UNAVAILABLE` flag, or a follow-up question | Save a reading with a timestamp issue only after the date and time are clear |

Transcripts of every use case: `python -m src.demo` → `evidence/transcripts/UC1.txt` … `UC6.txt`.
