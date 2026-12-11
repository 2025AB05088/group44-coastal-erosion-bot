# Architecture (D2)

## High-level pipeline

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

## User message to response (one turn)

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

## Module interfaces

| Module | Function | Input | Output |
|---|---|---|---|
| nlu.py (Vineet) | `parse(text, context)` | user text, dialogue state | Intent, observation fields, missing and ambiguous slots, date, timestamp error, and action details |
| units.py (Vineet) | `to_metres(value, unit)` | number, unit | metres, or None for an unknown unit |
| tide.py (Namita) | `get_tide(station_id, time_iso)` | station, ISO time | `{status: SUCCESS, tide_m, trend}` or `{status: FAILED, reason}` |
| db.py (Namita) | `save_observation`, `update_observation`, `resolve_observation`, `discard_observation`, `recent_observations`, `save_report` | rows | `{status, ...}`, never raises |
| validation.py (Akash) | `validate(obs, tide, history)` | observation in metres, tide, earlier rows | list of flags (empty = clean) |
| report.py (Akash) | `submit_report(session_id)` | session id | `{status, report_status, open_flags, notification}` |
| dialogue.py (Adithya) | `handle_turn(text, state)` | user text, state | `(reply, state)`, never raises |
| data/seed.py | `ensure_ready()` | Configured SQLite path and current time | Whether missing synthetic data was added |

Every action returns a `schemas.Status`: **SUCCESS / SIMULATED / FAILED / PENDING_APPROVAL**.
The supervisor notification is the only SIMULATED action in Phase I.

## Data model (SQLite)

| Table | Purpose | Key columns |
|---|---|---|
| `stations` | Survey stations CE-01 to CE-06 | `station_id`, `name`, `has_tide_gauge` |
| `tide_readings` | Synthetic tide table, every 15 min | `station_id`, `observed_at` (UTC), `tide_m` |
| `observations` | Field measurements | `measure_type`, `value_m`, `tide_m`, `status` (CLEAN, FLAGGED, RESOLVED, DISCARDED), `flags_json`, `note` |
| `field_reports` | Submitted reports | `status` (PENDING_APPROVAL, ACCEPTED), `observation_ids` |
| `audit_log` | Every write, with its Status | `action`, `status`, `detail` |

Times are stored in UTC and shown in the team's time zone (`TIMEZONE`, default Asia/Kolkata).
Streamlit and the CLI check tide coverage at startup. If an online gauge has less than an hour of
future data, the refresh adds missing tide rows in one SQLite transaction and records the refresh
in the audit log. Existing tide rows, field observations, reports and audit entries are preserved.
The demo uses a separate temporary database.

## Dialogue state

```python
{"session_id": "uuid",          # links observations and reports to this conversation
 "slots": {"station", "time", "type", "value", "unit"},   # what is known so far
 "awaiting": "time",            # slot the bot just asked for (lets "10:40" or "cm" be understood)
 "pending_date": "2026-11-27",  # a date given without a time
 "needs_date": False,           # date needs clarification
 "pending_clock": None,         # a valid clock time kept while the bot asks for the date
 "last_obs_id": 12,             # target of "correct it to ...", "note: ...", "discard"
 "history": [...]}              # user messages
```
Streamlit keeps this dict in `st.session_state`, and the sidebar shows it live. Slots persist across turns.
The bot asks for clarification when a date or time is invalid or when more than one is given. A valid date
is carried across a clock-time clarification, and an invalid or conflicting date requires an explicit
replacement. The slots reset after an observation is saved.
Date patterns accept relative dates such as `yesterday`, numeric dates and written-out dates such as
`November 30` or `30 Nov 2026`. A written-out date without a year uses the current local year.
For phrases such as `2 days ago` or `last Monday`, the bot keeps the clock time and asks for the date.
Four-digit times work after `at`, after a relative date such as `yesterday` or `last Sunday`, and as a
standalone reply to a time question. The same hour and minute checks apply to `1040` and `10:40`.

Saved readings support edits to the measurement value. To change another field, discard the saved
reading by ID and log it again. If a discard command includes a station, it must match the selected
reading. Other supplied details must also match, and a discard command requires a single target.
Use `cancel reading`, `cancel` or `never mind` to clear an unfinished entry. A report requires a direct
submission command. A question or negation prompts the user to type `submit report` to confirm.
When a correction has a value and needs a unit, the bot keeps the value and the selected observation ID
until the user supplies the unit or cancels.

Exact repeats in a session return the existing observation ID. SQLite checks and inserts within one
write transaction, using the normalized station, measurement type, UTC timestamp and metre value.
Validation checks nearby observations and the last accepted reading of the same type at the same
station, relative to the observation's own date and time.

## Validation rules

| Rule | Fires when | Why |
|---|---|---|
| `FUTURE_TIME` | Time is more than 5 min ahead of now | Typo in date or time |
| `RANGE` | Value outside the plausible range for its type (hint when it looks like cm typed as m) | Unit mix-ups, typos |
| `TIDE_WINDOW` | Shoreline or beach elevation measured at tide above 1.0 m | Team-defined survey protocol (illustrative): low water only |
| `TIDE_UNAVAILABLE` | Tide lookup failed for a tide-dependent measurement | Rule above cannot be checked |
| `JUMP` | Change since the last accepted reading exceeds 2 m/day (max 5 m) | Implausible erosion or wrong station |
| `DUPLICATE` | A separate reading has the same station and type within 10 minutes | Possible double entry |

Unknown stations are rejected by the dialogue manager before anything is saved.

## Technology decision table

| Decision | Choice | Alternatives | Why | Trade-off |
|---|---|---|---|---|
| UI | Streamlit (+ CLI fallback) | Flask, Gradio | Chat widgets and session state built in, pure Python | Limited layout control |
| Storage | SQLite | PostgreSQL, JSON files | Zero setup, file-based, reproducible from a seed script | Single writer at a time |
| NLU | Rules and regex | LLM-only extraction | Deterministic, testable, works offline, 100% on 30 team-written test sentences | Less flexible with unusual phrasing |
| LLM | Optional hosted API fallback (Google Gemini `gemini-3.5-flash-lite`, free tier, off in Phase I) | Local open model on Prayogshala GPU | No GPU or model download, can be added behind `LLM_ENABLED` | Needs internet and a key, plus cost and rate limits |
| Tide data | Synthetic sine-wave table (12.42 h) | Live tide API | Reproducible, no external dependency | Not real tides |
| Tests | pytest with a fresh temp DB per test | unittest | Concise fixtures, standard | Each test rebuilds the database, so the suite takes 2 to 4 s |
