# Individual Contributions (D5)

Each member commits **their own** module from **their own** GitHub account.
The report, commit history and Stream video must agree.

| Member | Registration No. | Technical contribution | Video timestamp | Demonstrated component | Repository evidence |
|---|---|---|---|---|---|
| Adithya P L V S | 2025AB05088 | Streamlit UI, dialogue manager, multi-turn state (`src/app.py`, `src/cli.py`, `src/dialogue.py`) | 12:55 to 17:14 | Multi-turn conversation demo | `src/app.py`, `src/cli.py`, `src/dialogue.py` |
| Puram Vineet | 2025AA05933 | NLU: intent + entity extraction, units (`src/nlu.py`, `src/units.py`) |  00:05 to 05:17 | Architecture,Natural Language Unit | `src/nlu.py`, `src/units.py` |
| Dalvi Namita Vishnu Veena | 2025AB05263 | SQLite schema, synthetic data, tide tool (`src/db.py`, `src/tide.py`, `data/seed.py`) | 05:18 to 09:17 | Seed DB, tide lookup success + failure | `src/db.py`, `src/tide.py`, `data/seed.py` |
| Singh Akash Arvind Maya | 2025AA05207 | Validation rules, report workflow, test suite (`src/validation.py`, `src/report.py`, `tests/`) | 09:18 to 12:55 | pytest run, report blocked then accepted | `src/validation.py`, `src/report.py`, `tests/` |

## Technical challenges and resolutions

| Member | Challenge | Resolution in the implementation | Representative commit |
|---|---|---|---|
| Adithya P L V S | Preserve field details across short follow-up messages | The dialogue manager keeps the known fields and asks for the next missing field. The UI shows the conversation state. | [3566225](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/3566225) |
| Puram Vineet | Separate measurement values from station identifiers and clock digits | The parser uses separate patterns for stations, timestamps and number-unit pairs. The unit layer converts readings to metres, and extraction tests cover ambiguous inputs. | [e84eb50](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/e84eb50) |
| Dalvi Namita Vishnu Veena | Match an observation time to a tide level in 15-minute synthetic data | The tide lookup uses UTC timestamps and interpolates between nearby readings. It returns a failure for unavailable or offline gauge data. | [24b8586](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/24b8586) |
| Singh Akash Arvind Maya | Keep inconsistent observations from being accepted in a report | Validation flags observations before submission. The report stays pending while flags are open, and the tests cover acceptance after resolution. | [079f6ef](https://github.com/2025AB05088/group44-coastal-erosion-bot/commit/079f6ef) |

## Individual contribution declaration
We declare that the identified contributions are accurate, code and evaluation evidence are authentic,
AI assistance is disclosed, and every member can explain and reproduce their own work.

| Member | Registration No. | Owned source files / tasks | Commit IDs / evidence | Signature / date |
|---|---|---|---|---|
| Adithya P L V S | 2025AB05088 | `src/app.py`, `src/cli.py`, `src/dialogue.py`| https://github.com/2025AB05088/group44-coastal-erosion-bot/commits?author=2025AB05088 | Adithya P L V S / 10 Dec 2026    |
| Puram Vineet | 2025AA05933 | `src/nlu.py`, `src/units.py`| https://github.com/2025AB05088/group44-coastal-erosion-bot/commits?author=2025aa05933-vini| Puram Vineet / 10 Dec 2026 |
| Dalvi Namita Vishnu Veena | 2025AB05263 | `src/db.py`, `src/tide.py`, `data/seed.py`| https://github.com/2025AB05088/group44-coastal-erosion-bot/commits?author=2025ab05263| Dalvi Namita Vishnu Veena / 10 Dec 2026 |
| Singh Akash Arvind Maya | 2025AA05207 | `src/validation.py`, `src/report.py`, `tests/`| https://github.com/2025AB05088/group44-coastal-erosion-bot/commits?author=2025aa05207| Singh Akash Arvind Maya / 10 Dec 2026 |
