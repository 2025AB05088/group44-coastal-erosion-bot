# Coastal-Erosion Observation & Fieldwork Coordinator

**Group 44: Conversational AI (S1-26_AIMLCZG521), Assignment 1, Phase I**

A conversational assistant for coastal field teams. It takes free-text field notes
("CE-03 shoreline 42.7 m at 10:40 today"), lines up each observation's time, station and
tide context, asks for anything missing, and flags inconsistent measurements before a
field report is accepted.

---

## 1. Problem & purpose
Shoreline and beach measurements are only meaningful with the tide level at the moment of
measurement. Field notes arrive with wrong station IDs, missing times, mixed units, readings taken
at the wrong tide, and implausible jumps. This assistant catches those problems in the conversation,
before bad data enters a report.

**Target users:** field surveyors, field supervisors/reviewers, coastal-research data managers.
Use cases: [docs/use_cases.md](docs/use_cases.md).

## 2. Architecture
```
User → Streamlit UI / CLI → Dialogue manager → NLU → (station check) → Tide tool → Validation → SQLite → reply
```
Diagrams, interfaces, data model, rules and the technology decision table: [docs/architecture.md](docs/architecture.md).

Every tool/back-end action is labelled SUCCESS, SIMULATED, FAILED or PENDING_APPROVAL.
A database write that fails is shown as FAILED, never as SUCCESS.

## 3. Repository layout
```
src/
  app.py            Streamlit chat UI (+ live dialogue-state sidebar)   (M1)
  cli.py            Terminal chat fallback                              (M1)
  dialogue.py       Multi-turn state, routing, replies                  (M1)
  demo.py           Replays UC1-UC6, writes evidence transcripts        (M1)
  logging_setup.py  Turn log → evidence/logs/app.log                    (M1)
  nlu.py            Intent + entity extraction, ambiguity               (M2)
  units.py          Unit normalisation (→ metres)                       (M2)
  db.py             SQLite schema, data access, audit log               (M3)
  tide.py           Tide-context lookup tool                            (M3)
  validation.py     Consistency rules engine                            (M4)
  report.py         Field-report accept/hold workflow                   (M4)
  schemas.py        Shared Status enum, constants, time zone            (M2)
data/seed.py        Synthetic stations, tides, observations             (M3)
tests/              pytest suite, one file per owner + shared seeded-DB fixture
docs/               Architecture, use cases, test plan
report/             Group_44_A1_PhaseI_Report (Markdown source, PDF added before submission)
evidence/           Prayogshala screenshots, conversation transcripts and logs
```

## 4. Prerequisites
- Python **3.12 recommended**. The pinned Streamlit release requires Python 3.11 or later.
- Git
- No GPU and no API key needed (the optional LLM fallback is off in Phase I).

## 5. Setup
```bash
git clone https://github.com/2025AB05088/group44-coastal-erosion-bot.git
cd group44-coastal-erosion-bot
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # Windows: copy .env.example .env
python data/seed.py                                    # creates or refreshes the synthetic data
```

## 6. Run
```bash
streamlit run src/app.py      # web chat
python -m src.cli             # terminal chat (use if the Streamlit page cannot be opened)
python -m src.demo            # replays UC1-UC6 in a temporary DB and saves transcripts
```

### Expected input / output
```
you> Shoreline 40.1 m
bot> Got it: shoreline, 40.1 m. Which station was this? (CE-01 to CE-06)
you> CE-01
bot> Got it: CE-01, shoreline, 40.1 m. What time was it measured? (e.g. 'today 10:40' or 'yesterday 6:50am')
you> yesterday 09:10
bot> [SUCCESS] Saved observation #22 as CLEAN: CE-01 shoreline 40.10 m at 04 Dec 2026 09:10 IST.
     Tide -0.31 m (falling) [SUCCESS]
     No flags: the observation is clean.
you> CE-03 shoreline 42.7 m yesterday 14:30
bot> [SUCCESS] Saved observation #23 as FLAGGED: CE-03 shoreline 42.70 m at 04 Dec 2026 14:30 IST.
     Tide 2.73 m (rising) [SUCCESS]
     ⚠ TIDE_WINDOW: shoreline measured at 2.73 m tide; the survey protocol requires tide <= 1.0 m.
you> submit report
bot> [PENDING_APPROVAL] Field report #1 is on hold: 1 open flag(s). ...
     [SIMULATED] Supervisor notified for review (no real message is sent in Phase I).
```

## 7. Tests
```bash
pytest -v      # 103 tests: scenarios, multi-turn, negative, recovery, module tests
```
Results, metrics and limitations: [docs/test_plan.md](docs/test_plan.md).

## 8. Running on BITS Prayogshala
The lab machine is **wiped when the lab stops** and is **billed per minute**. Each session:
```bash
python --version                            # screenshot → evidence/screenshots/
git clone <repo-url> && cd group44-coastal-erosion-bot   # or: git pull
pip install -r requirements.txt
cp .env.example .env
python data/seed.py
pytest -v | tee evidence/logs/pytest_prayogshala.txt
python -m src.demo                          # transcripts → evidence/transcripts/
streamlit run src/app.py --server.port 8501 # or python -m src.cli
git add evidence && git commit -m "Add Prayogshala test evidence" && git push   # BEFORE Stop Lab
```
Use a GitHub fine-grained token as the password when pushing. Never save it in a file.
`.env` is wiped with the lab, so re-create it each session. It is git-ignored and must never be committed.

## 9. Reproducibility
| Item | Value |
|---|---|
| Python | 3.12 in the archived Prayogshala evidence. Final local verification used Python 3.12.16 on macOS. |
| Libraries | Direct dependencies are pinned in [requirements.txt](requirements.txt). [Local pip freeze](evidence/logs/pip_freeze_local.txt) records the full environment used for final verification. |
| LLM | None called in Phase I (rules-based NLU). Planned fallback: Google Gemini `gemini-3.5-flash-lite` via API, set in `.env` (`LLM_ENABLED=false`) |
| Random seed (synthetic data) | 44 (tide noise), tide curve anchored to 2026-01-01 UTC |
| Time zone | `TIMEZONE=Asia/Kolkata` (from `.env`) |

On startup, the Streamlit and CLI interfaces check synthetic tide coverage for the online gauges.
They add missing tide readings when coverage gets low and keep existing readings, observations,
reports and audit entries. The seed command is safe to rerun. A fresh database starts with a tide
window from about 30 days ago to 2 days ahead and 20 example observations.

## 10. Limitations
- Rules-based NLU: unusual phrasing is not understood (the bot asks for missing details instead).
- Relative dates such as "2 days ago" and "last Monday" require clarification. The bot keeps the
  time already given and asks for the date.
- Only the measurement value can be edited after saving. To change the station, measurement type,
  date or time, discard the reading by ID and log it again.
- History shows the latest five readings for a station. Reports cover the saved readings in the
  current session. Use `submit report` to confirm submission after a question. Finish an open reading
  or correction, or use `cancel` before submitting.
- Synthetic stations and tides. Plausibility thresholds are illustrative, not field-calibrated.
- Supervisor review is SIMULATED. There is no reviewer screen and no real notification in Phase I.
- Single-user SQLite with no authentication.

## 11. Team & ownership
| Member | Module | Files |
|---|---|---|
| Adithya P L V S (Coordinator) | Conversation & UI | `src/app.py`, `src/cli.py`, `src/dialogue.py`, `src/demo.py`, `tests/test_dialogue.py` |
| Puram Vineet | Language understanding | `src/nlu.py`, `src/units.py`, `src/schemas.py`, `tests/test_nlu.py` |
| Dalvi Namita Vishnu Veena | Data & tide tools | `src/db.py`, `src/tide.py`, `data/seed.py`, `tests/conftest.py`, `tests/test_data.py` |
| Singh Akash Arvind Maya | Validation, reports & testing | `src/validation.py`, `src/report.py`, `tests/test_validation.py`, `docs/test_plan.md` |

Full matrix with registration numbers, commits and video timestamps: [CONTRIBUTIONS.md](CONTRIBUTIONS.md).
Demo video: [STREAM_LINK.txt](STREAM_LINK.txt).

## 12. Phase II (planned)
Sensor-data integration, trend visualisation, retrieval (RAG) of field protocols with citations,
alert workflow with a real reviewer screen, optional LLM API fallback for unusual phrasing.

## 13. AI assistance disclosure
| Tool | Used for | Parts affected |
|---|---|---|
| Claude (Anthropic) | Repository skeleton, interface stubs, docs templates | Initial commit |

Each owner can explain and run their own module.
