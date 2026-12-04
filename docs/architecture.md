# Architecture (D2)

## High-level pipeline

```mermaid
flowchart LR
    U[Field user] --> UI[Streamlit UI / CLI<br/>app.py, cli.py — M1]
    UI --> DM[Dialogue manager<br/>dialogue.py — M1]
    DM --> NLU[NLU<br/>nlu.py, units.py — M2]
    DM --> TIDE[Tide tool<br/>tide.py — M3]
    DM --> VAL[Validation rules<br/>validation.py — M4]
    DM --> REP[Report workflow<br/>report.py — M4]
    TIDE --> DB[(SQLite<br/>db.py — M3)]
    VAL --> DB
    REP --> DB
    DM --> UI
```

## Module interfaces

| Module | Function | Input | Output |
|---|---|---|---|
| nlu.py (M2) | `parse(text, context)` | user text, dialogue state | `{intent, station, time, type, value, unit, missing}` |
| tide.py (M3) | `get_tide(station_id, time_iso)` | station, ISO time | `{status, tide_m, trend}` or `{status: FAILED, reason}` |
| db.py (M3) | `save_observation(obs, tide, flags)` | slots, tide, flags | `{status, id}` |
| validation.py (M4) | `validate(obs, tide, history)` | slots, tide, recent rows | list of flags (empty = clean) |
| report.py (M4) | `submit_report(session_id)` | session id | `{status, report_status, open_flags}` |
| dialogue.py (M1) | `handle_turn(text, state)` | user text, state | `(reply, state)` |

Every action returns a `schemas.Status`: SUCCESS / SIMULATED / FAILED / PENDING_APPROVAL.

## Dialogue state

`{"session_id": uuid, "slots": {station, time, type, value, unit}, "history": [...]}`.
Slots persist across turns until an observation is saved; then they reset.

## Technology decision table

| Decision | Choice | Alternatives | Why | Trade-off |
|---|---|---|---|---|
| UI | Streamlit (+ CLI fallback) | Flask, Gradio | Chat widgets built in, pure Python | Limited layout control |
| Storage | SQLite | PostgreSQL, JSON | Zero setup, file-based, reproducible | Single-writer |
| NLU | Rules first, optional LLM | LLM only | Deterministic and testable | Less flexible phrasing |
| LLM (optional) | Hosted LLM API (provider TBD by M2) | Local open model on Prayogshala GPU | No GPU, no model download per session, strong JSON extraction | Needs internet and an API key; per-call cost and rate limits |
| Tests | pytest | unittest | Concise, standard | — |

TODO: export diagrams as PNG into `docs/` for the report.
