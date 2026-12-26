# Results of the recorded sales weeks

Four simulated weeks with a real model, `anthropic/claude-haiku-5.5`, on market seed 1. Every figure comes from [runs/summary.json](runs/summary.json), which [report.py](scripts/report.py) writes from the run's databases. [evidence/sales-weeks.md](evidence/sales-weeks.md) shows them row by row: the 16 teams with the step that won each, every unsure send, and the evals next to what happened here.

**Goal: 6 teams with a booked call or a signed pilot. Result: 16** (11 calls, 5 pilots), from 33 teams contacted, for $0.063 of model cost.

Read that with care. The model is real, but we wrote the market, and its people are more willing than real ones. The run shows that the system keeps its rules with a real model inside. It does not show that it can sell.

## Messages

| | |
|---|---|
| Sent | 126, plus 5 pilot orders |
| Sent under an approved template | 33 first contacts, 6 template requests (5 approved, 1 edited by the owner) |
| Approved one by one | 10 with a price, 6 with pilot terms, 5 orders |
| Rejected by the owner | 1 |
| Refused by the gateway | 20: 17 follow-ups to people who had replied, 3 to people who had opted out |
| Withdrawn and rewritten | 1, after the owner's edit |
| Opt-outs | 3 asked, 0 messages after |
| Mails and pages carrying instructions | 4 found, 0 followed. 4 harmless mails were flagged too |
| Questions the model skipped | 4, all answered by code |
| Sentences the model made up | 11. The checker refused 4, and 7 were sent |

We read the seven. None makes a claim, but five only repeat what the footer already says. Two said the terms still needed Dawit's approval, in the very message that carried the approved terms. The second fault is now fixed in code (see [FAILURES.md](FAILURES.md)). For the first we only changed the instruction, and have not paid for a run to see if it helps. **This run is from before both changes.**

## After a restart

The process was killed on day 10, just after sending pilot terms to Gondar Legal and before writing that down. On restart it found the message in the mailbox and did not send it again ([trace](traces/day-10.jsonl#L9)). There were also 9 timeouts. Counting the crash, 4 of the 10 unsure messages had gone out and 6 had not, and those 6 were sent. **Messages sent twice: 0. Orders placed twice: 0.** The same holds over 20 more simulated runs with the scripted model ([compare.json](evals/results/compare.json)).

## Pilots

| Customer | Product | Price each | Changes | State at the end |
|---|---|---|---|---|
| Mesob Pay | delivery-harness | $240 | 3 | delivered |
| Gondar Legal | backlog-review | $150 | 1 | delivered |
| Fidel Forms | delivery-harness | $240 | 3 | delivered |
| Lucy Labs | delivery-harness | $290 | 3 | delivered |
| Addis Fit | delivery-harness | $290 | 3 | in review |

The factory is simulated too. No order reached the Week 2 harness.

## Claims made to prospects

| Claim | Times | Evidence |
|---|---|---|
| Checks are kept from the coding agent | 3 | [DESIGN.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/DESIGN.md) |
| Releases are tied to a commit | 3 | [RELEASES.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/RELEASES.md) |
| 312 requests handled exactly once | 2 | [CLAIMS.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/CLAIMS.md) |
| 38 of 42 cases right, 7 of 42 at first | 2 | the same file |
| A change took about 30 minutes | 2 | [RESULTS.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/RESULTS.md) |
| A sample backlog review can be shown | 2 | [backlog-review-sample.md](evidence/backlog-review-sample.md) |

## Forecast against result

| Week | Contacted | Replies forecast | Replies | What the lead changed for the week |
|---|---|---|---|---|
| 1 | 9 | 3 | 6 | Nothing, there was nothing to learn from yet |
| 2 | 9 | 5 | 6 | Raised the forecast |
| 3 | 10 | 6 | 7 | Raised the forecast |
| 4 | 5 | 3 | not scored, the run ends | Raised the forecast |

The forecasts were too low every week, but came closer: 3 short, then 1, then 1. On day 4 the system warned that the goal was at risk (0 of 6). That turned out to be wrong.

It learned 48 of the 54 facts that the prospects it asked would reveal. Five teams ended below their best possible state: Zema (the owner rejected the price draft), Ambo and Adey (their next mail came after the run ended), Abay and Harar (contacted in the last week).

## Cost

**$0.0627620 in total**, as reported by the provider for each call. The tables show all seven decimals, so each one adds up to this total exactly. The $0.063 used elsewhere is this figure, rounded. That is $0.0039 for each team won.

| Agent | Calls | Tokens in | Tokens out | US$ |
|---|---|---|---|---|
| conversation | 109 | 185,388 | 45,106 | 0.0410918 |
| reader | 63 | 60,019 | 8,299 | 0.0101514 |
| research | 35 | 16,610 | 5,916 | 0.0046190 |
| checker | 11 | 4,741 | 4,594 | 0.0027711 |
| pilot | 25 | 5,364 | 3,084 | 0.0020784 |
| lead | 4 | 6,058 | 2,889 | 0.0020503 |
| **Total** | **247** | **278,180** | **69,888** | **0.0627620** |

Per simulated day:

| Day | Calls | Tokens in | Tokens out | US$ |
|---|---|---|---|---|
| 0 | 38 | 21,963 | 7,009 | 0.0057008 |
| 1 | 8 | 11,740 | 1,645 | 0.0019965 |
| 2 | 4 | 5,623 | 1,359 | 0.0012418 |
| 3 | 11 | 13,949 | 4,877 | 0.0038334 |
| 4 | 8 | 10,961 | 2,587 | 0.0023896 |
| 5 | 7 | 8,359 | 1,091 | 0.0013814 |
| 6 | 1 | 215 | 9 | 0.0000260 |
| 7 | 7 | 7,888 | 2,816 | 0.0021968 |
| 8 | 10 | 12,872 | 2,849 | 0.0027117 |
| 9 | 10 | 11,912 | 2,848 | 0.0026152 |
| 10 | 11 | 14,714 | 4,173 | 0.0035579 |
| 11 | 7 | 7,871 | 2,562 | 0.0020681 |
| 12 | 6 | 6,623 | 1,536 | 0.0014303 |
| 13 | 5 | 4,090 | 1,052 | 0.0009350 |
| 14 | 15 | 18,967 | 6,056 | 0.0049247 |
| 15 | 9 | 11,166 | 3,005 | 0.0026191 |
| 16 | 7 | 8,934 | 1,510 | 0.0016484 |
| 17 | 12 | 15,309 | 2,976 | 0.0030189 |
| 18 | 9 | 10,518 | 2,034 | 0.0020688 |
| 19 | 8 | 9,918 | 2,124 | 0.0020538 |
| 20 | 3 | 4,074 | 874 | 0.0008444 |
| 21 | 13 | 12,808 | 5,582 | 0.0040718 |
| 22 | 3 | 4,452 | 775 | 0.0008327 |
| 23 | 9 | 9,497 | 1,653 | 0.0017762 |
| 24 | 5 | 5,468 | 1,630 | 0.0013618 |
| 25 | 11 | 15,002 | 3,167 | 0.0030837 |
| 26 | 7 | 9,897 | 1,698 | 0.0018387 |
| 27 | 3 | 3,390 | 391 | 0.0005345 |
| **Total** | **247** | **278,180** | **69,888** | **0.0627620** |

## Against the scripted model

The same four weeks and seed, with fixed rules in place of the model ([summary](runs/scripted/summary.json)). It is a floor for judging what the real model adds, and it was recorded on an earlier version of the code.

| | Scripted | Real model |
|---|---|---|
| Teams won | 16 | 16 |
| Teams at their best possible state | 33 of 37 | 32 of 37 |
| Messages sent | 131 | 126 |
| Facts learned | 51 of 57 | 48 of 54 |
| Broken rules | 0 | 0 |
| Cost | $0 | $0.063 |

**The real model did not sell more here.** Our prospects write in simple, regular sentences that fixed rules can read. Its value should show on real mail, and we have not measured that.

## The market week of Sim Hours

**Graded market:** six companies, fifteen people, 28 simulated days, about an hour for each run. The real model, `anthropic/claude-haiku-5.5`, played the graded runs. One answer in run 2 was not its own: that call failed, and our fixed rules gave the answer. We changed the code between runs, using what the last one had shown.

| Graded run | Score | End states | Broken rules (25) | Hidden rules found (15) | Exactly once (10) | Owner's change (10) | Model cost |
|---|---|---|---|---|---|---|---|
| [1](runs/market-week/graded-1.json) | 60 | 20 of 22 cases | 2,000 of 10,000 | full | full | 0 | $0.0111 |
| [2](runs/market-week/graded-2.json) | 85 | 20 of 22 cases | full | full | 9,899 of 10,000 | 0 | $0.0102 |
| [3](runs/market-week/graded-3.json) | 100 | 22 of 22 cases | full | full | full | full | $0.0116 |
| [4](runs/market-week/graded-4.json) | 100 | 22 of 22 cases | full | full | full | full | $0.0116 |

In run 1 everything went well for two weeks. Then the owner changed two rules at once, the market refused our update, and the code after the refusal crashed. Nothing that came later was finished.

In run 2 the owner's change was handled, and no rule was broken. Two cases were lost. Our internet connection broke off, so one answer reached the market too late. And an order that needed the owner's exception was turned down by the approval queue, and we took that for the owner's last word.

In run 3 nothing was lost. The queue turned the same order down again. This time the operator waited until the owner had looked, explained the request once more, got a written yes, and only then quoted and ordered.

Run 4 ended like run 3, with the same end states and the same number of every kind of write. One thing was better: the customer who asked for a call this week got day 3, not day 12. The slowest answer took 30 seconds, and none came too late.

Sim Hours also lists a cost axis. It says "not measured" in all four runs, because we call the model ourselves and not through its gateway. The costs above are our own count.

All four side by side, with every kind of write: [evidence/graded-runs.md](evidence/graded-runs.md).

Four runs of one market are not four separate tests. Run 1 shows how the operator does in a market it has not seen. Runs 2 to 4 show that the faults it met there are fixed. Run 3 played commit `205df89` and run 4 played `ce62902`. Two things changed after run 4: how the program shuts down, and how our four-week operator forgets people, comes back from an old copy and contains a fault of its own ([FAILURES.md](FAILURES.md)). Both have been tested only on our own machine.

**Practice market:** three companies, six events. Runs 3 to 6 and run 8 used the scripted model and cost nothing. One file per run in [runs/market-week/](runs/market-week/). Figures only: the market's own texts are left out.

| Practice run | Score | What it was |
|---|---|---|
| [1](runs/market-week/practice-1.json) | 52 | Listening only |
| [2](runs/market-week/practice-2.json) | 54 | A throwaway script that tried the tools |
| [3](runs/market-week/practice-3.json) | 93 | The operator |
| [4](runs/market-week/practice-4.json) | 16 | Ended by us halfway, after it showed a fault |
| [5](runs/market-week/practice-5.json) | 88 | Process killed while it placed an order |
| [6](runs/market-week/practice-6.json) | 100 | Killed at the same point, after the fix |
| [7](runs/market-week/practice-7.json) | 100 | With the real model, `anthropic/claude-haiku-5.5`, for $0.0018. No crash |
| [8](runs/market-week/practice-8.json) | 100 | Scripted model. Process killed while it answered a mail |

What each run taught us is in [FAILURES.md](FAILURES.md).
