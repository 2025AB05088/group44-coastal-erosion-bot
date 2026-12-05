# Test Plan & Results (D4)

Minimum required: ≥5 scenario tests, ≥2 negative/edge tests, ≥1 multi-turn memory test,
≥1 graceful-recovery test. Fill "Actual" and "Pass?" from real runs on Prayogshala.

| ID | Type | Use case | Input | Expected | Actual | Pass? | Evidence |
|---|---|---|---|---|---|---|---|
| T1 | Scenario | UC1 | "CE-02 cliff top 18.3 m at 07:15 today" | Saved, SUCCESS, tide shown | | | evidence/transcripts/T1.txt |
| T2 | Multi-turn | UC2 | "Shoreline 40.1 m" → "CE-01, 6:50am" | Station/time asked once; saved | | | |
| T3 | Scenario | UC3 | Shoreline at high tide | TIDE_WINDOW flag | | | |
| T4 | Scenario | UC4 | 18.3 m → 25.0 m next day | Plausibility flag | | | |
| T5 | Scenario | UC5 | "Submit today's report" with open flag | PENDING_APPROVAL | | | |
| N1 | Negative | UC6 | "asdf ###" | Clarifying reply, no crash | | | |
| N2 | Negative | UC6 | Unknown station CE-99 | FAILED with reason | | | |
| N3 | Recovery | — | Tide tool unavailable | FAILED, nothing saved, no false success | | | |

## Conversational-quality checklist
- [ ] Handles ambiguous requests
- [ ] Asks an appropriate clarifying question
- [ ] Retains context across turns
- [ ] Never re-asks for information already supplied
- [ ] Responds honestly when it cannot fulfil a request

## Metrics
| Metric | How measured | Result |
|---|---|---|
| Field-extraction accuracy | % correct slots on ~30 test sentences | |
| Flag precision / recall | On deliberately bad seeded records | |
| Task success rate | Use cases completed / attempted | |
| Avg. clarification turns | Per completed observation | |
| Latency (mean of 5 runs) | Time per turn, rules-only vs with LLM API | |

## Known defects / limitations
- TBD
