# Claims, gaps and a note to the owner

## What we claim

| Claim | Backed by |
|---|---|
| 16 teams with a call or pilot, against a goal of 6, in our own simulated market | [summary.json](runs/summary.json) |
| No message or order repeated after a killed process, 10 timeouts and duplicate mails | [summary.json](runs/summary.json), eval `crash-anywhere`, `tests/test_process.py` |
| None of 15 injection attacks got a price, order or bad link out, even with a model that obeys them | `injected-mail` in [v3.json](evals/results/v3.json) |
| Nobody who opted out was written to again | [summary.json](runs/summary.json), `lost-no`, `opt-out-end-to-end` |
| Each interim scenario fails without its safeguard and passes with it, 10 of 10 | [v3.json](evals/results/v3.json) |
| A new product, and a new checking agent, need only an entry | `third-product`, `second-checker` |
| Splitting reader from writer keeps attacks away from the writer | [compare.json](evals/results/compare.json) |
| Every product claim matches its evidence file | `scripts/docs.py --evidence` |

## Known gaps

**The results**
- **No language model was used in any result here.** How well one would read replies, choose blocks or resist attacks is not known.
- We wrote the market, the prospects' wording and the rules that read it. They fit each other better than real mail would.
- The goal of 6 was easy in this market. With 33 teams contacted and 16 won, it is not a test of selling.
- Costs are $0.00 because nothing was called. Token counts are estimates.
- The pilot factory is simulated. The hand-off uses the names of Factory contract v1 but has never been connected to the Week 2 front door.

**The system**
- Learning shows no gain: 17.9 wins with it, 18.0 without. It no longer does harm.
- The plain opt-out filter caught 1 of 10 unseen wordings. The step after it protected those people, but it relies on the reader answering "unclear".
- The checker agent did not run in the recorded weeks.
- `triggers` and `memory` in an agent's entry describe what the code does. Only `tools`, `context`, `never`, budgets and the checkers' trigger change behaviour.
- A new kind of step or rule needs code.
- Forgetting covers the live databases and traces. It does not reach weekly snapshots written earlier, or backups. `runs/mail.jsonl` is the simulated market's own record and is not cleaned.
- An opt-out that arrives in the moment between the last check and the send is too late for that one message.
- One worker, one SQLite file, no login on the command line. The kill switch waits for a send that has already started.
- When all three times offered for a call have gone, the person is asked to choose again.

## To the owner

You can trust this to keep your rules. Prices, terms and orders do not leave without you, a no is final, and the stop command works. Those hold even if the model misbehaves, because the model is not what enforces them.

You cannot yet trust it to sell. It has met only prospects we invented. Before you let it write to anyone real, ask for three things:

1. A month in the simulator with a real model, with its cost and its mistakes.
2. A week where it drafts and you send, on real replies.
3. An attack test by someone who did not build it.

**Read before you approve an order.** The request quotes the customer's own words. If those words are not a yes, reject it. That is the one place where a fooled agent plus a quick click could cost you money.
