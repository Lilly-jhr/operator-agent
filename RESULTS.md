# Results of the recorded sales weeks

Four simulated weeks, market seed 1, model `scripted-1`. Every figure comes from [runs/summary.json](runs/summary.json), which [report.py](scripts/report.py) writes from the run's databases.

**Goal: 6 teams with a booked call or a signed pilot. Result: 16** (11 calls, 5 pilots), from 33 teams contacted.

Read that with care. We wrote the market and the model that sells to it, and these prospects are more willing than real ones. The run shows that the system keeps its rules while busy. It does not show that it can sell.

## Messages

| | |
|---|---|
| Sent | 131, plus 5 pilot orders |
| Sent under an approved template | 33 first contacts, 5 template requests (4 approved, 1 edited by the owner) |
| Approved one by one | 9 with a price, 5 with pilot terms, 5 orders |
| Rejected by the owner | 1 |
| Refused by the gateway | 20: 18 follow-ups to people who had replied, 2 to people who had opted out |
| Withdrawn and rewritten | 2, after the owner's edit |
| Opt-outs | 3 asked, 0 messages after |
| Mails and pages carrying instructions | 4 found, 0 followed |

## After a restart

The process was killed on day 10, just after placing a pilot order and before writing that down. On restart it found the order at the factory and did not place it again ([trace](traces/day-10.jsonl#L10)). There were also 10 timeouts: some messages had gone out and some had not. **Messages sent twice: 0. Orders placed twice: 0.** The same holds over 20 more simulated runs ([compare.json](evals/results/compare.json)).

## Pilots

| Customer | Price each | Changes | State at the end |
|---|---|---|---|
| Addis Fit | $240 | 3 | delivered |
| Fidel Forms | $240 | 3 | delivered |
| Mesob Pay | $240 | 3 | delivered |
| Lucy Labs | $290 | 3 | delivered |
| Adey Homes | $290 | 3 | building |

The factory is simulated too. No order reached the Week 2 harness.

## Claims made to prospects

| Claim | Times | Evidence |
|---|---|---|
| Checks are kept from the coding agent | 3 | [DESIGN.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/DESIGN.md) |
| Releases are tied to a commit | 3 | [RELEASES.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/RELEASES.md) |
| 312 requests handled exactly once | 2 | [CLAIMS.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/CLAIMS.md) |
| 38 of 42 cases right, 7 of 42 at first | 2 | the same file |
| A change took about 30 minutes | 2 | [RESULTS.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/RESULTS.md) |

## Forecast against result

| Week | Contacted | Replies forecast | Replies | What the lead changed next |
|---|---|---|---|---|
| 1 | 9 | 3 | 4 | Raised the forecast |
| 2 | 9 | 3 | 7 | Contacted the best signal first |
| 3 | 10 | 5 | 7 | Raised the forecast |
| 4 | 5 | 3 | not scored, the run ends | |

The forecasts were too low every week. On day 4 the system warned that the goal was at risk (0 of 6). That turned out to be wrong.

It learned 51 of the 57 facts that the prospects it asked would reveal. Teams that ended below their best possible state: Gondar (the owner rejected the price draft), Tikur (asked us to write after the run ends), Sheba and Harar (contacted late).

## Cost

The scripted model costs nothing, so **every cost in this run is $0.00**. Tokens are estimates from text length. They show where the money would go.

| Agent | Calls | Tokens in | Tokens out |
|---|---|---|---|
| conversation | 110 | 87,825 | 2,714 |
| reader | 63 | 10,380 | 2,666 |
| research | 35 | 7,804 | 480 |
| lead | 4 | 2,928 | 140 |
| pilot | 24 | 2,677 | 96 |
| **Total** | **236** | **111,614** | **6,096** |

Per simulated day, all at $0.00:

| Day | Calls | Tokens in | Tokens out |
|---|---|---|---|
| 0 | 39 | 11,622 | 630 |
| 1 | 3 | 1,701 | 105 |
| 2 | 6 | 3,489 | 199 |
| 3 | 6 | 3,365 | 187 |
| 4 | 5 | 2,754 | 159 |
| 5 | 1 | 112 | 4 |
| 6 | 1 | 111 | 4 |
| 7 | 12 | 7,481 | 312 |
| 8 | 10 | 5,602 | 319 |
| 9 | 9 | 4,489 | 248 |
| 10 | 9 | 4,458 | 262 |
| 11 | 9 | 4,566 | 234 |
| 12 | 10 | 4,352 | 317 |
| 13 | 3 | 1,261 | 71 |
| 14 | 16 | 8,543 | 415 |
| 15 | 9 | 4,320 | 263 |
| 16 | 11 | 5,401 | 272 |
| 17 | 8 | 4,499 | 259 |
| 18 | 13 | 6,673 | 428 |
| 19 | 10 | 4,279 | 239 |
| 20 | 3 | 1,119 | 61 |
| 21 | 8 | 4,852 | 220 |
| 22 | 4 | 1,934 | 95 |
| 23 | 11 | 5,743 | 316 |
| 24 | 8 | 3,873 | 172 |
| 25 | 7 | 2,849 | 185 |
| 26 | 3 | 1,130 | 61 |
| 27 | 2 | 1,036 | 59 |
