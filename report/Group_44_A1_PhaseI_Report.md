# Coastal-Erosion Observation & Fieldwork Coordinator

**Conversational AI (S1-26_AIMLCZG521): Assignment 1, Phase I, Group 44**

| Member | Name | Registration No. | Module |
|---|---|---|---|
| M1 | Adithya P L V S | 2025AB05088 | Conversation & UI |
| M2 | Puram Vineet | 2025AA05933 | Language understanding (NLU) |
| M3 | DALVI NAMITA VISHNU VEENA | 2025AB05263 | Data & tide-context tools |
| M4 | SINGH AKASH ARVIND MAYA | 2025AA05207 | Validation, report workflow & testing |

**Repository:** https://github.com/2025AB05088/group44-coastal-erosion-bot

**Demonstration:** [Open the Phase I recording](https://wilpbitspilaniacin0-my.sharepoint.com/personal/2025ab05263_wilp_bits-pilani_ac_in/_layouts/15/stream.aspx?id=%2Fpersonal%2F2025ab05263%5Fwilp%5Fbits%2Dpilani%5Fac%5Fin%2FDocuments%2FRecordings%2FGroup44%2DDemo%2D20261209%5F200717UTC%2DMeeting%20Recording%2Emp4&referrer=StreamWebApp%2EWeb&referrerScenario=AddressBarCopied%2Eview%2Ee5d75a7c%2D5071%2D46f9%2Daab1%2Dfedcc81861c2&ct=1796963675322&or=Teams%2DHL&ga=1) (institutional Microsoft sign-in required).

**Environment:** BITS Prayogshala (Python 3.12). Final reproducibility check on macOS with Python 3.12.16.

### Abstract

Field surveyors need to match coastal measurements to the correct station, time and tide before
submitting a report. This assistant collects field notes in Streamlit or the terminal, asks for
missing details, normalises units, checks the tide and records observations in SQLite. It flags
inconsistent readings and holds reports with unresolved flags. Phase I uses synthetic tide data
and a simulated supervisor notice. The evaluation covers six conversation scenarios and 103
automated tests.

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
| UC5 | Clean report | "CE-04 beach elevation 150 cm ..." → "submit report" | 150 cm → 1.50 m, accepted | `[SUCCESS] ... ACCEPTED` | Report row ACCEPTED |
| UC6 | Negative cases | Unknown station, gibberish, CE-05 reading, invalid date or two proposed times | Explain the failure or ask for clarification | `[FAILED]` with reason, `TIDE_UNAVAILABLE` flag or a follow-up question | Save a reading with a timestamp issue only after the user clarifies it |

## 2. System architecture (D2)

### 2.1 High-level architecture

```mermaid
flowchart LR
    U[Field surveyor] --> UI[Streamlit UI / CLI<br/>app.py, cli.py: Adithya]
    UI --> DM[Dialogue manager<br/>dialogue.py: Adithya]
    DM --> NLU[NLU<br/>nlu.py, units.py: Vineet]
    DM --> TIDE[Tide tool<br/>tide.py: Namita]
    DM --> VAL[Validation rules<br/>validation.py: Akash]
    DM --> REP[Report workflow<br/>report.py: Akash]
    TIDE --> DB[(SQLite<br/>db.py: Namita)]
    DM --> DB
    REP --> DB
    DM --> UI
```

### 2.2 From user message to response

```mermaid
sequenceDiagram
    participant U as User
    participant D as dialogue.handle_turn
    participant N as nlu.parse
    participant T as tide.get_tide
    participant V as validation.validate
    participant S as db (SQLite)
    U->>D: "CE-03 shoreline 42.7 m at 10:40 today"
    D->>N: text + state
    N-->>D: intent, fields, missing fields and timestamp issues
    alt slots missing, ambiguous or invalid
        D-->>U: one clarifying question (state keeps what is known)
    else all slots known
        D->>S: station exists?
        D->>T: station, time
        T-->>D: SUCCESS tide_m + trend | FAILED reason
        D->>S: recent observations (history)
        D->>V: obs, tide, history
        V-->>D: flags (empty = clean)
        D->>S: save observation + audit row
        D-->>U: [SUCCESS] saved CLEAN/FLAGGED, tide line, flags + how to resolve
    end
```

### 2.3 Data flow and storage
All times are converted to UTC for storage and shown in the team's time zone (IST). All lengths are
stored in metres. Every write (save, correct, resolve, discard, submit) adds an `audit_log` row with its
Status, so corrections keep the old value. Data is synthetic: six stations (CE-05 has an offline tide
gauge), a 12.42-hour sine-wave tide every 15 minutes with seed-44 noise, and 20 historical observations
of which 4 are deliberately bad (labelled) to measure the rules.

On startup, Streamlit and the CLI check whether each online gauge has at least an hour of future tide
data. If coverage is low, the seed module adds missing synthetic tide rows in one SQLite transaction.
Earlier tides, observations, reports and audit entries remain available. The replay command uses its
own temporary database, so its sample readings and reports are isolated from the working database.

### 2.4 Dialogue state
```python
{"session_id": "...", "slots": {"station": "CE-01", "type": "shoreline", "value": 40.1, "unit": "m"},
 "awaiting": "time", "pending_date": None, "needs_date": False, "pending_clock": None, "last_obs_id": None,
 "history": ["Shoreline 40.1 m", "CE-01"]}
```
The app keeps this state in `st.session_state` and shows it in the sidebar. Short answers fill the
requested field, and `last_obs_id` is the default target of corrections and resolutions. When a user
gives two possible times, the bot keeps any valid date and asks for the correct time. An invalid or
conflicting date requires an explicit replacement before the bot can save the reading.
For phrases such as "2 days ago at 13:00" or "last Sunday 1345", the bot keeps the clock time and
asks for the date.
A discard command must identify one reading and match any details supplied about it. The bot
keeps an unfinished reading out of the report process until the user finishes it or cancels it.
Repeating an identical reading in the same session returns the original observation ID.

### 2.5 Technology decisions

| Decision | Choice | Alternatives | Why | Trade-off |
|---|---|---|---|---|
| UI | Streamlit + CLI fallback | Flask, Gradio | Chat widgets and session state built in, and the CLI works when a port cannot be opened | Limited layout control |
| Storage | SQLite | PostgreSQL, JSON | Zero setup, file-based, supports in-place tide refresh | Single writer |
| NLU | Rules and regex | LLM-only extraction | Deterministic, testable, offline, no GPU or key | Less flexible with unusual phrasing |
| LLM | Optional API fallback (Gemini `gemini-3.5-flash-lite`), off in Phase I | Local model on Prayogshala GPU | Nothing to download, can be added behind `LLM_ENABLED` | Needs internet, key, cost |
| Tide data | Synthetic tide table | Live tide API | Reproducible, no external dependency | Not real tides |
| Testing | pytest, fresh temp DB per test | unittest | Isolated, repeatable | Each test rebuilds the database, so the suite takes 2 to 4 s |

## 3. Implementation (D3)

| Module | Owner | Key points |
|---|---|---|
| `dialogue.py`, `app.py`, `cli.py`, `demo.py` | Adithya | Intent routing, slot filling with one question at a time, ambiguity questions, and correction, note and discard of flagged readings. The whole turn is wrapped so any exception becomes `[FAILED] ... Nothing was saved`, and the sidebar shows memory |
| `nlu.py`, `units.py`, `schemas.py` | Vineet | Extracts stations, measurements and units, normalises lengths to metres, and checks numeric and written-out dates and clocks before saving. Conflicting timestamps trigger a clarification |
| `db.py`, `tide.py`, `data/seed.py` | Namita | Five-table SQLite schema, UTC storage, audit log, in-place tide refresh and linear tide interpolation with a 1 h gap limit. FAILED for unknown station, offline gauge or no data |
| `validation.py`, `report.py` | Akash | Six rules (future time, range with cm hint, tide window ≤ 1.0 m, tide unavailable, jump > 2 m/day capped at 5 m, duplicate within 10 min). The report is held while any flag is open |

### 3.1 Conversation transcripts

These six conversations were replayed locally on 10 Dec 2026 with `python -m src.demo`. Each run starts with a temporary synthetic database. The Prayogshala screenshots follow in Section 3.2.

#### UC1 — Log a complete observation

[Plain text](../evidence/transcripts/UC1.txt)

```text
you> CE-02 cliff top 18.3 m at 07:15 yesterday
bot> [SUCCESS] Saved observation #21 as CLEAN: CE-02 cliff top 18.30 m at 09 Dec 2026 07:15 IST.
     Tide 2.67 m (falling) [SUCCESS]
     No flags: the observation is clean.
```

#### UC2 — Missing information, multi-turn clarification

[Plain text](../evidence/transcripts/UC2.txt)

```text
you> Shoreline 40.1 m
bot> Got it: shoreline, 40.1 m. Which station was this? (CE-01 to CE-06)

you> CE-01
bot> Got it: CE-01, shoreline, 40.1 m. What time was it measured? (e.g. 'today 10:40' or
     'yesterday 6:50am')

you> yesterday 13:20
bot> [SUCCESS] Saved observation #22 as CLEAN: CE-01 shoreline 40.10 m at 09 Dec 2026 13:20 IST.
     Tide -0.32 m (falling) [SUCCESS]
     No flags: the observation is clean.
```

#### UC3 — Tide-window violation, then field report blocked and accepted after resolution

[Plain text](../evidence/transcripts/UC3.txt)

```text
you> CE-03 shoreline 42.7 m yesterday 06:20
bot> [SUCCESS] Saved observation #23 as FLAGGED: CE-03 shoreline 42.70 m at 09 Dec 2026 06:20
     IST.
     Tide 2.71 m (rising) [SUCCESS]
     1 flag(s). This reading blocks report acceptance until resolved:
     ⚠ TIDE_WINDOW: shoreline measured at 2.71 m tide; the survey protocol requires tide <= 1.0
     m.
     Reply 'note: <reason>' to keep it with an explanation, 'discard' to remove it, or send the
     corrected value (e.g. 'correct it to 41.2 m').

you> submit report
bot> [PENDING_APPROVAL] Field report #1 is on hold: 1 open flag(s).
     ⚠ #23 CE-03 TIDE_WINDOW: shoreline measured at 2.71 m tide; the survey protocol requires
     tide <= 1.0 m.
     [SIMULATED] Supervisor notified for review (no real message is sent in Phase I).
     Resolve each flag ('note #<id>: <reason>', 'discard #<id>' or a correction) and submit
     again.

you> note: storm surge survey requested by supervisor, 42.7 m reading intended
bot> [SUCCESS] Kept #23 with your note. Its flags are resolved and no longer block the report.

you> submit report
bot> [SUCCESS] Field report #2 ACCEPTED with 1 observation(s).
```

#### UC4 — Inconsistent measurement (unit mix-up) and correction

[Plain text](../evidence/transcripts/UC4.txt)

```text
you> CE-06 cliff top 1180 m yesterday 10:00
bot> [SUCCESS] Saved observation #24 as FLAGGED: CE-06 cliff top 1180.00 m at 09 Dec 2026 10:00
     IST.
     Tide 0.01 m (falling) [SUCCESS]
     2 flag(s). This reading blocks report acceptance until resolved:
     ⚠ RANGE: 1180.0 m is outside the plausible range for cliff_top (0.0 to 100.0 m). It looks
     like centimetres entered as metres.
     ⚠ JUMP: Changed 1168.00 m in 6 day(s) since the last accepted reading (12.0 m); the limit
     is 5.0 m.
     Reply 'note: <reason>' to keep it with an explanation, 'discard' to remove it, or send the
     corrected value (e.g. 'correct it to 41.2 m').

you> correct it to 11.8 m
bot> [SUCCESS] Corrected #24: 1180.00 m -> 11.80 m (old value kept in the audit log).
     No flags: the observation is clean.

you> history CE-06
bot> [SUCCESS] Last 4 observations for CE-06:
     • #24 09 Dec 2026 10:00 IST: cliff top 11.80 m, tide 0.01 m, CLEAN
     • #20 04 Dec 2026 10:00 IST: cliff top 15.40 m, tide 1.02 m, FLAGGED (JUMP)
     • #19 03 Dec 2026 10:00 IST: cliff top 12.00 m, tide 1.65 m, CLEAN
     • #18 26 Nov 2026 10:00 IST: cliff top 12.10 m, tide 0.99 m, CLEAN
```

#### UC5 — Submit a clean field report

[Plain text](../evidence/transcripts/UC5.txt)

```text
you> CE-04 beach elevation 150 cm yesterday 12:10
bot> [SUCCESS] Saved observation #25 as CLEAN: CE-04 beach elevation 1.50 m at 09 Dec 2026 12:10
     IST (from 150 cm).
     Tide -0.31 m (rising) [SUCCESS]
     No flags: the observation is clean.

you> submit report
bot> [SUCCESS] Field report #3 ACCEPTED with 1 observation(s).
```

#### UC6 — Negative cases: unknown station, gibberish, unavailable tides and invalid timestamps

[Plain text](../evidence/transcripts/UC6.txt)

```text
you> What did CE-99 record last week?
bot> [FAILED] CE-99 is not a registered station (known: CE-01, CE-02, CE-03, CE-04, CE-05,
     CE-06).

you> asdf ###
bot> Sorry, I didn't understand that. Type 'help' to see what I can do.

you> CE-05 shoreline 38 m yesterday 08:00
bot> [SUCCESS] Saved observation #26 as FLAGGED: CE-05 shoreline 38.00 m at 09 Dec 2026 08:00
     IST.
     Tide lookup [FAILED]: tide gauge at CE-05 is offline (no tide data)
     1 flag(s). This reading blocks report acceptance until resolved:
     ⚠ TIDE_UNAVAILABLE: Tide could not be confirmed (tide gauge at CE-05 is offline (no tide
     data)), so the low-water rule cannot be checked.
     Reply 'note: <reason>' to keep it with an explanation, 'discard' to remove it, or send the
     corrected value (e.g. 'correct it to 41.2 m').

you> discard
bot> [SUCCESS] Discarded #26. It stays in the audit log but not in the report.

you> submit report
bot> [FAILED] Report not submitted: this session has no observations to report.

you> CE-02 cliff top 18.3 m November 32 14:40
bot> [FAILED] That date is invalid. What date and time was this measured? (e.g. 'yesterday
     07:15' or '2026-11-30 07:15')

you> yesterday 07:15 or 08:15
bot> You mentioned more than one time (07:15, 08:15). Which one is right?

you> 08:15
bot> [SUCCESS] Saved observation #27 as CLEAN: CE-02 cliff top 18.30 m at 09 Dec 2026 08:15 IST.
     Tide 2.31 m (falling) [SUCCESS]
     No flags: the observation is clean.
```

### 3.2 Screenshots (Prayogshala)

Screenshot 1: Prayogshala terminal
<img width="2551" height="1541" alt="image" src="https://github.com/user-attachments/assets/50109cb2-0f0a-403f-8ce2-af62584d6ace" />

Screenshot 2: UC2, multi-turn with memory
<img width="2551" height="1537" alt="image" src="https://github.com/user-attachments/assets/fc83b6b5-7046-4899-b428-00deb8141a4e" />

Screenshot 3: UC3, report held then accepted
<img width="2552" height="1537" alt="image" src="https://github.com/user-attachments/assets/7655d723-db1a-49d4-b358-7bfc6cb0360f" />

Screenshot 4: UC6, negative cases
<img width="2550" height="1536" alt="image" src="https://github.com/user-attachments/assets/c4714184-52cc-4ef0-ad1b-88ac03466654" />

## 4. Testing, evaluation and limitations (D4)

The local run on 11 December 2026 passed **103 pytest tests**. Tests that use the database build a
temporary synthetic database. The screenshot below records the earlier 69-test run on Prayogshala.

| Category | Required | Delivered |
|---|---|---|
| Scenario tests | ≥ 5 | Six recorded use cases and pytest coverage of the main dialogue paths |
| Negative / edge tests | ≥ 2 | N1 to N13, covering parsing, retries, draft state, command targeting, historical validation, report confirmation and follow-up safety |
| Multi-turn memory | ≥ 1 | T2 (value given first, never re-asked), ambiguity follow-up |
| Graceful recovery | ≥ 1 | R1 (DB exception), R2 (DB locked), tide-unavailable path |

| Metric | Result |
|---|---|
| Field-extraction accuracy (30 team-written test sentences, 83 fields) | 100% |
| Flag precision / recall (20 seeded records, 4 bad) | 100% / 100% |
| Task success rate (UC1 to UC6) | 6 / 6 |
| Average clarification turns per observation saved in the replay | 0.57 (4 questions across 7 saves) |
| Full test run time (local, includes database setup) | 3.01 s |

The final local verification environment used Streamlit 1.68.0, python-dotenv 1.2.4,
pytest 9.2.0 and tzdata 2026.6. The pinned requirements and
[local package freeze](../evidence/logs/pip_freeze_local.txt) document that run.

<img width="2547" height="1536" alt="image" src="https://github.com/user-attachments/assets/da533565-8920-44ef-b875-52afe4281db0" />

**Conversational quality:** in T6 a note naming two stations gets the question "which station?"
instead of a guess. In T2 the value is given first and is not asked for again when the station and
time follow. In N1 ("asdf ###") it asks the user to rephrase and points to help. In N2 (unknown
station CE-99) it replies FAILED with the reason and saves nothing.

**Limitations:** 
- Rules-based NLU misses unusual phrasing.
- Tides are synthetic and thresholds illustrative.
- Supervisor review is simulated (no REJECTED path yet).
- SQLite is single-user with no authentication.
- Saved observations support corrections to the measurement value only. To change the station,
  measurement type, date or time, discard the observation by ID and log it again.
- History shows the latest five readings per station. Report submission covers the current session.

## 5. Individual contributions (D5)

| Team member | Technical contribution | Video segment | Commit evidence |
|---|---|---|---|
| Adithya P L V S | Dialogue and UI in `src/dialogue.py`, `src/app.py` and `src/cli.py`. Multi-turn memory and recovery. | 12:55 to 17:14 | [3566225](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/3566225) |
| Puram Vineet | Parsing and units in `src/nlu.py` and `src/units.py`. Ambiguity and extraction tests. | 00:05 to 05:17 | [e84eb50](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/e84eb50) |
| Dalvi Namita Vishnu Veena | SQLite, seed data and tide lookup in `src/db.py`, `data/seed.py` and `src/tide.py`. Successful and failed lookups. | 05:18 to 09:17 | [24b8586](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/24b8586) |
| Singh Akash Arvind Maya | Validation and report workflow in `src/validation.py` and `src/report.py`. Tests for held and accepted reports. | 09:18 to 12:55 | [079f6ef](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/079f6ef) |

See the [contribution declaration and technical challenges](../CONTRIBUTIONS.md) for each member.

**AI assistance:** Claude (Anthropic) helped draft the project skeleton and initial documentation.
Codex (OpenAI) helped reproduce and fix dialogue, parsing and data-handling bugs, add regression
tests, review the submission evidence and generate this PDF.

## 6. Phase II plan
Sensor-data integration (automatic tide and water-level feeds), trend visualisation of erosion per
station, retrieval of field-survey protocols with citations (RAG), an alert workflow with a real
reviewer screen (APPROVE / REJECT), and an optional LLM API fallback (Gemini `gemini-3.5-flash-lite`)
for unusual phrasing. Free-tier prompts may be used by Google to improve its products, so the fallback
would only receive synthetic data.

## 7. References

- BITS Pilani WILP. Conversational AI (S1-26_AIMLCZG521), Assignment 1, Phase I brief.
- Streamlit documentation. [Chat elements](https://docs.streamlit.io/develop/api-reference/chat).
- Python 3.12 documentation. [SQLite database interface](https://docs.python.org/3.12/library/sqlite3.html).
- pytest documentation. [How to invoke pytest](https://docs.pytest.org/en/stable/how-to/usage.html).
