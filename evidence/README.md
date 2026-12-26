# Evidence

Written by [scripts/evidence.py](../scripts/evidence.py) from the recorded files. Do not edit.

The raw records are JSON files. These pages show the same records as text, with a link to the row each figure comes from.

| Question | Page | Raw files |
|---|---|---|
| Does each split of agents pay off? Can a second product be sold by the same agents? | [architecture.md](architecture.md) | [compare.json](../evals/results/compare.json), [second-product/](../runs/second-product/) |
| What happened at every step? | [traces/README.md](../traces/README.md) | [traces/](../traces/) |
| What did we remember at the end of each week? | [memory/README.md](../memory/README.md) | [memory/](../memory/) |
| What was each agent given, how large was it, and what was left out? | [context.md](context.md) | [traces/](../traces/) (28 files), [short-history/](../runs/short-history/) |
| Are facts corrected and forgotten everywhere? Is work in flight finished once? | [memory.md](memory.md) | [memory-demo/](../runs/memory-demo/), [memory/](../memory/) |
| What does each eval trial show? | [evals.md](evals.md) | [evals/results/](../evals/results/) (13 files) |
| Is every line of AUTONOMY.md backed by a step that happened? | [autonomy.md](autonomy.md) | [traces/](../traces/) |
| What did the sales weeks bring, and what did they cost? | [sales-weeks.md](sales-weeks.md) | [summary.json](../runs/summary.json), [mail.jsonl](../runs/mail.jsonl) |
| Is every claim to a prospect true to its file? | [claims.md](claims.md) | [claims.json](../evals/results/claims.json) |
| How did the graded market weeks go? | [graded-runs.md](graded-runs.md) | [market-week/](../runs/market-week/) |

The sample backlog review is evidence for a product claim: [backlog-review-sample.md](backlog-review-sample.md).
