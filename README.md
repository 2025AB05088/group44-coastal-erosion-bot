# 🌊 Coastal-Erosion Observation & Fieldwork Coordinator

**Group 44 · Conversational AI (S1-26_AIMLCZG521) · Assignment 1, Phase I**

A conversational assistant for coastal field teams. It takes free-text field notes
("CE-03 shoreline 42.7 m at 10:40 today"), lines up each observation's **time, station and
tide context**, asks for anything missing, and **flags inconsistent measurements before a
field report is accepted**.

> Status: 🚧 skeleton. Interfaces are wired end to end; each module is being implemented by its owner.

---

## 1. Problem & purpose
Shoreline and cliff measurements are only meaningful with the tide level at the moment of
measurement. Field notes arrive with wrong station IDs, missing times, mixed units, readings taken
at the wrong tide, and implausible jumps. This assistant catches those problems in the conversation,
before bad data enters a report.

**Target users:** field surveyors, field supervisors/reviewers, coastal-research data managers.
Use cases: [docs/use_cases.md](docs/use_cases.md).

## 2. Architecture
```
User → Streamlit UI / CLI → Dialogue manager → NLU → Tide tool → Validation → SQLite → reply
```
Details, module interfaces and the technology decision table: [docs/architecture.md](docs/architecture.md).

Every tool/back-end action is labelled **SUCCESS / SIMULATED / FAILED / PENDING_APPROVAL**.
The bot never reports success unless the operation really succeeded.

## 3. Repository layout
```
src/
  app.py          Streamlit chat UI                      (M1)
  cli.py          Terminal chat fallback                 (M1)
  dialogue.py     Multi-turn state, routing, replies     (M1)
  nlu.py          Intent + entity extraction             (M2)
  units.py        Unit normalisation (→ metres)          (M2)
  db.py           SQLite schema + data access            (M3)
  tide.py         Tide-context lookup tool               (M3)
  validation.py   Consistency rules engine               (M4)
  report.py       Field-report accept/block workflow     (M4)
  schemas.py      Shared Status enum and constants       (all)
data/seed.py      Synthetic stations, tides, observations (M3)
tests/            pytest suite (one file per owner)
docs/             Architecture, use cases, test plan
evidence/         Screenshots, transcripts, logs
report/           Group_44_A1_PhaseI_Report.pdf
```

## 4. Prerequisites
- Python **3.11+**
- Git
- Optional: an API key for the LLM fallback (set `LLM_API_KEY` in `.env`). No GPU is needed.

## 5. Setup
```bash
git clone https://github.com/<org-or-user>/group44-coastal-erosion-bot.git
cd group44-coastal-erosion-bot
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # Windows: copy .env.example .env
python data/seed.py                                    # creates data/coastal.db (synthetic)
```

## 6. Run
```bash
streamlit run src/app.py      # web chat
python -m src.cli             # terminal chat (use if the Streamlit page cannot be opened)
```

### Expected input / output
```
you> CE-03 shoreline 42.7 m at 10:40 today
bot> [SUCCESS] Saved: CE-03 shoreline 42.7 m @ 2026-11-28 10:40 IST. Tide 1.9 m (rising).
     ⚠ TIDE_WINDOW: shoreline readings require tide ≤ 1.0 m. Re-measure, add a note, or discard?
```

## 7. Tests
```bash
pytest -v
```
Scenario, negative and multi-turn tests with expected vs actual results: [docs/test_plan.md](docs/test_plan.md).

## 8. Running on BITS Prayogshala
The lab machine is **wiped when the lab stops** and is **billed per minute**. Each session:
```bash
python --version                            # screenshot → evidence/screenshots/
git clone <repo-url> && cd group44-coastal-erosion-bot   # or: git pull
pip install -r requirements.txt
cp .env.example .env                        # then put the API key in .env (only if LLM_ENABLED=true)
python data/seed.py
# ... work, test, capture evidence ...
git add -A && git commit -m "<type>(<module>): <change>" && git push   # BEFORE Stop Lab
```
Use a GitHub fine-grained token as the password when pushing. Never save it in a file.
`.env` is wiped with the lab, so re-create it each session; it is git-ignored and must never be committed.

## 9. Reproducibility
| Item | Value |
|---|---|
| Python | TBD |
| LLM API (optional) | TBD (provider, model name, temperature) |
| Random seed (synthetic data) | 44 |
| Library versions | `pip freeze > evidence/logs/pip_freeze.txt` |

## 10. Limitations
- Synthetic data only; no live sensors or notifications in Phase I.
- TBD after testing.

## 11. Team & ownership
| Member | Module | Files |
|---|---|---|
| M1 (Coordinator) | Conversation & UI | `src/app.py`, `src/cli.py`, `src/dialogue.py` |
| M2 | Language understanding | `src/nlu.py`, `src/units.py` |
| M3 | Data & tide tools | `src/db.py`, `src/tide.py`, `data/seed.py` |
| M4 | Validation, reports & testing | `src/validation.py`, `src/report.py`, `tests/` |

Full matrix with registration numbers, commits and video timestamps: [CONTRIBUTIONS.md](CONTRIBUTIONS.md).
Demo video: [STREAM_LINK.txt](STREAM_LINK.txt).

## 12. Phase II (planned)
Sensor-data integration, trend visualisation, retrieval (RAG) of field protocols with citations, alert workflow.

## 13. AI assistance disclosure
| Tool | Used for | Parts affected |
|---|---|---|
| Claude (Anthropic) | Repository skeleton, interface stubs, docs templates | Initial commit |
| TBD | | |

All submitted code is understood, tested and defensible by its credited author.
