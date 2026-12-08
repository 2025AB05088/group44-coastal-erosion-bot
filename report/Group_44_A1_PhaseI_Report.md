# Coastal-Erosion Observation & Fieldwork Coordinator

**Conversational AI (S1-26_AIMLCZG521): Assignment 1, Phase I, Group 44**

| Member | Name | Registration No. | Module |
|---|---|---|---|
| M1 | Adithya P L V S | 2025AB05088 | Conversation & UI |
| M2 | Puram Vineet | 2025AA05933 | Language understanding (NLU) |
| M3 | DALVI NAMITA VISHNU VEENA | 2025AB05263 | Data & tide-context tools |
| M4 | SINGH AKASH ARVIND MAYA | 2025AA05207 | Validation, report workflow & testing |

**Repository:** https://github.com/2025AB05088/group44-coastal-erosion-bot (tag `assignment-1`)
**Environment:** BITS Prayogshala, Python `<version from python --version>`
**Video:** see `STREAM_LINK.txt`

---

## 1. Problem definition and use cases (D1)

### 1.1 Problem
Coastal-erosion monitoring depends on repeated field measurements: the distance from a fixed
benchmark to the shoreline, the cliff-top edge and the beach elevation. A shoreline or beach reading
is comparable with earlier ones only if it was taken near low water, so each observation needs its
station, time and tide level. Field notes are often free text, and the common slips are a missing
time, a wrong station ID, a reading taken at the wrong tide, or centimetres typed as metres (for
example 1180 m entered for a cliff top that is 11.80 m from its benchmark). If nobody checks the note
until the field report is compiled, the surveyor may have left the site and cannot re-measure.

### 1.2 Solution
A conversational coordinator that a surveyor messages in plain language from the field. It extracts
the observation, asks only for what is missing, looks up the tide at that station and time, runs
consistency rules, saves the observation as CLEAN or FLAGGED, and holds a field report while any flag
is open. Every action is labelled SUCCESS, SIMULATED, FAILED or PENDING_APPROVAL.

| Item | Description |
|---|---|
| Target users | Field surveyors (log readings), field supervisors (review held reports), data managers (clean data) |
| Benefits | Errors caught on site while they can still be re-measured, consistent units and time zone, and an audit trail |
| Objectives | Natural-language logging, multi-turn clarification, tide alignment, rule-based flagging and a report gate |
| Boundaries (Phase I) | Synthetic stations and tides, no real sensors, SIMULATED supervisor notification, single user |

### 1.3 Conversation scenarios

| # | Scenario | User input | Expected behaviour | Output | Success criteria |
|---|---|---|---|---|---|
| UC1 | Complete observation | "CE-02 cliff top 18.3 m at 07:15 yesterday" | Parse, tide lookup, validate, save | `[SUCCESS] Saved ... as CLEAN` + tide | Correct row with tide_m |
| UC2 | Missing information | "Shoreline 40.1 m" → "CE-01" → "yesterday 09:10" | One question per missing slot, with memory | Saved on turn 3 | No slot asked twice |
| UC3 | Tide-window violation | Shoreline at high water, then "submit report" | `TIDE_WINDOW` flag, report held, note resolves | `[PENDING_APPROVAL]` + `[SIMULATED]`, then `ACCEPTED` | Never accepted with open flags |
| UC4 | Inconsistent measurement | "CE-06 cliff top 1180 m ..." → "correct it to 11.8 m" | `RANGE` (cm typed as m) + `JUMP`, then the correction is re-validated | Corrected and clean, old value audited | Flags raised, audit trail kept |
| UC5 | Clean report | "CE-04 beach elevation 150 cm ..." → "submit today's report" | 150 cm → 1.50 m, accepted | `[SUCCESS] ... ACCEPTED` | Report row ACCEPTED |
| UC6 | Negative cases | "What did CE-99 record last week?", "asdf ###", CE-05 reading | Honest failure / clarification | `[FAILED]` with reason, `TIDE_UNAVAILABLE` | No crash, no false success |

## 2. System architecture (D2)

### 2.1 High-level architecture
```
 Field surveyor
      │  free text
      ▼
 Streamlit UI (app.py) / CLI (cli.py) ──────────────── M1
      │  handle_turn(text, state)
      ▼
 Dialogue manager (dialogue.py) ────────────────────── M1
      │ parse            │ get_tide          │ validate          │ submit_report
      ▼                  ▼                   ▼                   ▼
 NLU (nlu.py,        Tide tool          Validation rules     Report workflow
 units.py) ── M2     (tide.py) ── M3    (validation.py) M4   (report.py) ── M4
                          │                   ▲                   │
                          ▼                   │ history           ▼
                     SQLite (db.py): stations, tide_readings, observations,
                     field_reports, audit_log ──────────────────── M3
```
`<Insert docs/architecture.md mermaid diagrams exported as images, or a screenshot of them on GitHub>`

### 2.2 From user message to response
1. **UI** passes the text and the session state to `dialogue.handle_turn`.
2. **NLU** returns the intent (log, history, submit, correct, resolve, help, unknown), the slots
   (station, time, type, value, unit), missing slots and any ambiguity (two stations, two values).
3. **Dialogue manager** merges new slots into the state. Unknown station → `[FAILED]`, nothing saved.
   Missing or ambiguous slot → one clarifying question, and the state records which slot it is waiting for.
4. When all slots are known: unit converted to metres → **tide tool** interpolates the tide at that
   station and time → **validation** runs six rules against the tide and the station's history →
   **db** saves the observation (CLEAN or FLAGGED) and an audit row.
5. The reply shows the status label, the saved record, the tide line and each flag with how to resolve it
   ("note: reason", "discard", or a corrected value).
6. "submit report" → **report workflow** collects the session's observations. Any open flag holds the
   report as PENDING_APPROVAL and shows a SIMULATED supervisor notification. Otherwise it is ACCEPTED.

### 2.3 Data flow and storage
All times are converted to UTC for storage and shown in the team's time zone (IST). All lengths are
stored in metres. Every write (save, correct, resolve, discard, submit) adds an `audit_log` row with its
Status, so corrections keep the old value. Data is synthetic: six stations (CE-05 has an offline tide
gauge), a 12.42-hour sine-wave tide every 15 minutes with seed-44 noise, and 20 historical observations
of which 4 are deliberately bad (labelled) to measure the rules.

### 2.4 Dialogue state
```python
{"session_id": "...", "slots": {"station": "CE-01", "type": "shoreline", "value": 40.1, "unit": "m"},
 "awaiting": "time", "pending_date": None, "last_obs_id": None, "history": ["Shoreline 40.1 m", "CE-01"]}
```
Kept in `st.session_state` and shown live in the app's sidebar. `awaiting` lets short answers ("10:40",
"cm", "CE-02") fill the right slot, `pending_date` keeps a date given without a time, and `last_obs_id` is the
target of corrections and resolutions.

### 2.5 Technology decisions

| Decision | Choice | Alternatives | Why | Trade-off |
|---|---|---|---|---|
| UI | Streamlit + CLI fallback | Flask, Gradio | Chat widgets and session state built in, and the CLI works when a port cannot be opened | Limited layout control |
| Storage | SQLite | PostgreSQL, JSON | Zero setup, file-based, rebuilt by one seed script | Single writer |
| NLU | Rules and regex | LLM-only extraction | Deterministic, testable, offline, no GPU or key | Less flexible with unusual phrasing |
| LLM | Optional API fallback (Gemini `gemini-3.5-flash-lite`), off in Phase I | Local model on Prayogshala GPU | Nothing to download, can be added behind `LLM_ENABLED` | Needs internet, key, cost |
| Tide data | Synthetic tide table | Live tide API | Reproducible, no external dependency | Not real tides |
| Testing | pytest, fresh temp DB per test | unittest | Isolated, repeatable | Each test rebuilds the database, so the suite takes 2 to 4 s |

## 3. Implementation (D3)

| Module | Owner | Key points |
|---|---|---|
| `dialogue.py`, `app.py`, `cli.py`, `demo.py` | M1 | Intent routing, slot filling with one question at a time, ambiguity questions, and correction, note and discard of flagged readings. The whole turn is wrapped so any exception becomes `[FAILED] ... Nothing was saved`, and the sidebar shows memory |
| `nlu.py`, `units.py`, `schemas.py` | M2 | Regex for stations (`CE-3`, `station 3`), values with units (ignores digits in times and IDs), 24 h / am-pm times, today / yesterday / ISO / dd/mm/yyyy dates, contextual answers, and cm, mm, ft → m |
| `db.py`, `tide.py`, `data/seed.py` | M3 | Five-table schema, UTC storage, writes that return a Status and never raise, an audit log, and linear tide interpolation with a 1 h gap limit and rising/falling trend. FAILED for unknown station, offline gauge or no data |
| `validation.py`, `report.py` | M4 | Six rules (future time, range with cm hint, tide window ≤ 1.0 m, tide unavailable, jump > 2 m/day capped at 5 m, duplicate within 10 min). The report is held while any flag is open |

### 3.1 Sample transcripts
Full transcripts for UC1 to UC6: `evidence/transcripts/` (generated with `python -m src.demo`).

```
you> Shoreline 40.1 m
bot> Got it: shoreline, 40.1 m. Which station was this? (CE-01 to CE-06)
you> CE-01
bot> Got it: CE-01, shoreline, 40.1 m. What time was it measured? (e.g. 'today 10:40' or 'yesterday 6:50am')
you> yesterday 09:10
bot> [SUCCESS] Saved observation #22 as CLEAN: CE-01 shoreline 40.10 m at 04 Dec 2026 09:10 IST.
     Tide -0.31 m (falling) [SUCCESS]
     No flags: the observation is clean.
```
```
you> CE-03 shoreline 42.7 m yesterday 14:30
bot> [SUCCESS] Saved observation #23 as FLAGGED: CE-03 shoreline 42.70 m at 04 Dec 2026 14:30 IST.
     Tide 2.73 m (rising) [SUCCESS]
     ⚠ TIDE_WINDOW: shoreline measured at 2.73 m tide; the survey protocol requires tide <= 1.0 m.
you> submit report
bot> [PENDING_APPROVAL] Field report #1 is on hold: 1 open flag(s).
     [SIMULATED] Supervisor notified for review (no real message is sent in Phase I).
you> note: storm surge survey requested by supervisor, high-water reading intended
bot> [SUCCESS] Kept #23 with your note. Its flags are resolved and no longer block the report.
you> submit report
bot> [SUCCESS] Field report #2 ACCEPTED with 1 observation(s).
```

### 3.2 Screenshots (Prayogshala)
`<Screenshot 1: Prayogshala terminal with python --version, git pull, python data/seed.py>`
`<Screenshot 2: Streamlit chat, multi-turn UC2 with the memory sidebar>`
`<Screenshot 3: Streamlit chat, UC3 report held then accepted>`
`<Screenshot 4: CLI chat with UC6 negative cases>`

## 4. Testing, evaluation and limitations (D4)

The suite has **69 pytest tests**, and each test builds its own temporary synthetic database.

| Category | Required | Delivered |
|---|---|---|
| Scenario tests | ≥ 5 | 6 (T1 to T6) end-to-end conversations |
| Negative / edge tests | ≥ 2 | 4 (N1 to N4) + 30-sentence NLU set incl. gibberish and ambiguity |
| Multi-turn memory | ≥ 1 | T2 (value given first, never re-asked), ambiguity follow-up |
| Graceful recovery | ≥ 1 | R1 (DB exception), R2 (DB locked), tide-unavailable path |

| Metric | Result |
|---|---|
| Field-extraction accuracy (30 team-written test sentences, 83 fields) | 100% |
| Flag precision / recall (20 seeded records, 4 bad) | 100% / 100% |
| Task success rate (UC1 to UC6) | 6 / 6 |
| Average clarification turns per observation | 0.33 |
| Full test run time (rules only) | 2 to 4 s |

`<Screenshot 5: pytest -v on Prayogshala, 69 passed>`

**Conversational quality:** in T6 a note naming two stations gets the question "which station?"
instead of a guess. In T2 the value is given first and is not asked for again when the station and
time follow. In N1 ("asdf ###") it asks the user to rephrase and points to help. In N2 (unknown
station CE-99) it replies FAILED with the reason and saves nothing.

**Limitations:** rules-based NLU misses unusual phrasing. Tides are synthetic and thresholds illustrative.
Supervisor review is simulated (no REJECTED path yet). SQLite is single-user with no authentication, and
only the last observation or `#id` can be corrected.

## 5. Individual contributions (D5)

| Member | Owned files | Demonstrated in video |
|---|---|---|
| M1 | `src/dialogue.py`, `src/app.py`, `src/cli.py`, `src/demo.py`, `tests/test_dialogue.py`, README, architecture | Multi-turn chat, memory sidebar, recovery |
| M2 | `src/nlu.py`, `src/units.py`, `src/schemas.py`, `tests/test_nlu.py`, use cases | Messy text → fields, ambiguity, accuracy test |
| M3 | `src/db.py`, `src/tide.py`, `data/seed.py`, `tests/conftest.py`, `tests/test_data.py` | Seed, tables, tide SUCCESS / FAILED, audit log |
| M4 | `src/validation.py`, `src/report.py`, `tests/test_validation.py`, test plan | pytest, report held then accepted, precision/recall |

Commit IDs, video timestamps and signed declarations: `CONTRIBUTIONS.md`.

**AI assistance:** Claude (Anthropic) was used to draft the skeleton, module implementations, tests and
documentation. Each owner reviewed, ran and tested their module and can explain it.

## 6. Phase II plan
Sensor-data integration (automatic tide and water-level feeds), trend visualisation of erosion per
station, retrieval of field-survey protocols with citations (RAG), an alert workflow with a real
reviewer screen (APPROVE / REJECT), and an optional LLM API fallback (Gemini `gemini-3.5-flash-lite`)
for unusual phrasing. Free-tier prompts may be used by Google to improve its products, so the fallback
would only receive synthetic data.
