# Use Cases (D1)

| # | Use case | Example user input | Expected behaviour | Expected output | Success criteria |
|---|---|---|---|---|---|
| UC1 | Log a complete observation | "CE-02 cliff top 18.3 m at 07:15 today" | Parse all fields, fetch tide, validate, save | Confirmation with tide context, `[SUCCESS]` | Row saved with correct fields and tide_m |
| UC2 | Missing info → clarify (multi-turn) | "Shoreline 40.1 m" → bot asks → "CE-01, 6:50am" | Ask only for missing slots, remember the value | Saved after the 2nd turn | No slot asked twice; correct record |
| UC3 | Tide-window violation | "CE-03 shoreline 42.7 m at 10:40" (high tide) | Fetch tide, raise `TIDE_WINDOW` flag | `[SUCCESS]` save with ⚠ flag and options | Flag raised; not counted as clean |
| UC4 | Inconsistent measurement | Cliff 18.3 m yesterday → "25.0 m" today, or "4270 cm" | Plausibility / unit flag, ask to confirm or correct | ⚠ flag + correction stored with audit trail | Flag raised; correction logged |
| UC5 | Submit field report | "Submit today's report" | Accept if all clean, else hold for approval | `[SUCCESS] ACCEPTED` or `[PENDING_APPROVAL]` with open flags | Never ACCEPTED while flags are open |
| UC6 (neg.) | Unknown station / tide unavailable | "What did CE-99 record last week?" | Graceful message, no crash | `[FAILED]` with reason, conversation continues | No crash, no false success |

**Target users:** field surveyors, field supervisors/reviewers, coastal-research data managers.

**Boundaries:** synthetic data only; no real sensors, notifications or external actions in Phase I.
