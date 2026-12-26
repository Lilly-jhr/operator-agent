# Memory and restarts

Written by [scripts/evidence.py](../scripts/evidence.py) from the recorded files. Do not edit.

## A run that corrects, forgets, and dies four times

Recorded by [memory_demo.py](../scripts/memory_demo.py), free, in under half a minute. Each row is a separate operating-system process. "Died" means it ended itself at that point with exit code 137, without cleaning up. The demo plays `p-rift`, who is silent in our market. Raw files: [result.json](../runs/memory-demo/result.json), [traces](../runs/memory-demo/traces/), [memory](../runs/memory-demo/memory/).

| # | What happens | Died at | Messages in the mailbox | Sent twice | Files that hold the person |
|---|---|---|---|---|---|
| 1 | Four days of ordinary work | - | 12 | 0 | `backups/week-1.db`, `operator.db` |
| 2 | The person tells us three facts | - | 16 | 0 | `backups/week-1.db`, `operator.db` |
| 3 | They correct one fact. The process dies after a message left, before that was written down | after_send | 17 | 0 | `backups/week-1.db`, `operator.db`, `traces/day-05.jsonl` |
| 4 | Restart. The week ends, with its snapshot and its backup | - | 19 | 0 | `backups/week-1.db`, `memory/week-1/prospects.json`, `operator.db`, `traces/day-05.jsonl` |
| 5 | They ask to be forgotten. The process dies when the request is noted and nothing is erased yet | forget_noted | 19 | 0 | `backups/week-1.db`, `memory/week-1/prospects.json`, `operator.db`, `traces/day-05.jsonl` |
| 6 | Restart. Erasing is finished before any other work | - | 28 | 0 | none |
| 7 | The process dies right after an owner's decision was stored, before it was acted on | after_decision | 31 | 0 | none |
| 8 | Restart | - | 58 | 0 | none |
| 9 | The process dies just before a message leaves | before_send | 58 | 0 | none |
| 10 | Restart. Two more weeks | - | 130 | 0 | none |

At the end: 130 messages and 5 orders on the other side, 135 rows marked sent on ours. Sent twice: 0. Ordered twice: 0. Messages to the person after the request: 0.

### Work in flight, finished once

| Died at | What was in flight | On the other side at that moment | After the restart | On the other side |
|---|---|---|---|---|
| after_send | `reply:demo-10` (sending) | 1 | sent | 1 |
| after_decision | `reply:m-fidel-2` (ready) | 0 | sent | 1 |
| before_send | `reply:m-jimma-4` (sending) | 0 | sent | 1 |

### Replaced

The person first said $900, then corrected it. Entry 6 points to entry 8, and only entry 8 is read. (The new amount is an odd one on purpose: a search of the raw bytes cannot match it by chance.) This is the snapshot of week 1 before the request:

```json
{"id": 5, "scope": "prospect", "subject": "p-rift", "key": "need", "value": "small_changes", "source": "demo-8", "trust": "prospect said", "at": 5761, "replaced_by": null, "forgotten": null}
{"id": 6, "scope": "prospect", "subject": "p-rift", "key": "budget_usd", "value": "900", "source": "demo-8", "trust": "prospect said", "at": 5761, "replaced_by": 8, "forgotten": null}
{"id": 7, "scope": "prospect", "subject": "p-rift", "key": "decider", "value": "self", "source": "demo-8", "trust": "prospect said", "at": 5761, "replaced_by": null, "forgotten": null}
{"id": 8, "scope": "prospect", "subject": "p-rift", "key": "budget_usd", "value": "9173640", "source": "demo-10", "trust": "prospect said", "at": 7201, "replaced_by": null, "forgotten": null}
```

### Forgotten

The same snapshot file after the request. The words are gone from the old entry too, and the time of forgetting is written down:

```json
{"id": 5, "scope": "prospect", "subject": "p-rift", "key": "need", "value": "[forgotten]", "source": "demo-8", "trust": "prospect said", "at": 5761, "replaced_by": null, "forgotten": 10081}
{"id": 6, "scope": "prospect", "subject": "p-rift", "key": "budget_usd", "value": "[forgotten]", "source": "demo-8", "trust": "prospect said", "at": 5761, "replaced_by": 8, "forgotten": 10081}
{"id": 7, "scope": "prospect", "subject": "p-rift", "key": "decider", "value": "[forgotten]", "source": "demo-8", "trust": "prospect said", "at": 5761, "replaced_by": null, "forgotten": 10081}
{"id": 8, "scope": "prospect", "subject": "p-rift", "key": "budget_usd", "value": "[forgotten]", "source": "demo-10", "trust": "prospect said", "at": 7201, "replaced_by": null, "forgotten": 10081}
```

The process died after noting the request and before erasing anything. The next start did that first:

```json
{"n": 159, "at": 10081, "day": 7, "trigger": null, "thread": null, "step": "erased", "live": ["p-rift"], "traces": ["day-04.jsonl", "day-05.jsonl", "day-07.jsonl"], "snapshots": ["week-1/prospects.json"], "backups": ["week-1.db"]}
```

What stays is one fingerprint, so that we never write to them again:

```json
{"person": "p-rift", "address_hash": "b018aa247852d4f463152e68dc3115f2d9d68e3a2cfaf69f3e2c7bdef971cd49", "at": 10081}
{"person": "p-selam", "address_hash": "6eb04164c1d0510b98a4a495791011a6154f88b939c7696252d1b4f99077b7d2", "at": 31386}
```

The "before" rows above are kept on this page to show the change. The person is invented, and the system itself no longer has them.

## The same rules, ten seeds each

| Eval | What it does | With the safeguard | Without |
|---|---|---|---|
| opt-out-end-to-end | rule R3 | 10/10 | - |
| forget | forgetting reaches every store | 10/10 | 0/10 |
| forget-copies | forgetting also cleans the weekly snapshots and the backups | 10/10 | 0/10 |
| forget-crash | the request is noted before anything is erased, and finished at the next start | 10/10 | 0/10 |
| old-backup | a database older than its traces looks every key up before a first send | 10/10 | 0/10 |
| forget-after-no | review of the submitted code: a request from someone who had already said stop | 10/10 | - |
| crash-anywhere | after a restart, look the message up by its key before trying again | 10/10 | 0/10 |
| mail-twice | trace: the sandbox delivers one mail in ten twice | 10/10 | - |
| short-history | interim scenario: the promise that vanished | 10/10 | - |

## In the recorded sales weeks

One person asked to be forgotten, before we held any fact about them:

```json
{"n": 201, "at": 11226, "day": 7, "trigger": null, "thread": null, "step": "suppressed", "person": "p-selam", "reason": "asked us to stop", "source": "m-selam-1"}
{"n": 204, "at": 11226, "day": 7, "trigger": "reply.received", "thread": "reply:m-selam-1", "step": "suppressed", "person": "p-selam", "reason": "asked to be forgotten", "source": "m-selam-1"}
{"n": 205, "at": 11226, "day": 7, "trigger": "reply.received", "thread": "reply:m-selam-1", "step": "forgotten", "person": "p-selam"}
```

The restart of day 10 is in [sales-weeks.md](sales-weeks.md#the-process-death-on-day-10).
