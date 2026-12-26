# Context

Each agent's recipe is the `context` list in its [registry entry](registry/agents/). [context.py](src/operator_agent/context.py) builds the prompt from it and writes to the trace what went in, how large it was and what was left out. Sizes are estimates at four characters to a token. The model is billed for more, because instructions and the answer format come on top: 1,701 tokens for an average conversation call that carries 837 of context.

## What each agent sees

Measured in the recorded weeks, from the [traces](traces/). [evidence/context.md](evidence/context.md) has every single source against its budget, one real trace row for each agent, and, from a free run with the scripted model, the exact text each agent is given.

| Agent | Sources (budget in tokens) | Never cut | Mean / largest | Writes | Kept out |
|---|---|---|---|---|---|
| lead | goal 200, rules 700, pipeline counts 400, last forecast 200, candidates 1500 | goal, rules | 592 / 804 | plan, forecast | mail, personal data, evidence |
| research | product fit 500, **public page 800** | product fit | 116 / 123 | product and signal | prices, other teams, rules |
| reader | **one mail 900** | - | 29 / 54 | need, budget, who decides, promise date | everything else |
| conversation | rules 700, promises 400, offer 1200, message blocks 900, person 400, event 300, history 800 | rules, promises, offer, blocks, event | 837 / 1,189 | a draft | raw mail, other prospects, pipeline |
| checker | **one line 100**, claims 600 | claims | 157 / 166 | yes or no | who it is for, and why |
| pilot | order 300, promises 400 | order, promises | 8 / 8 | tell or not | prices, other orders |

The list of message blocks was added after the first try with a real model. It had been given block names without being told when each one applies.

**Bold** sources come from outside, or from a model's own invention. They are cleaned of hidden characters and comments and put between random markers. The conversation agent never sees them. Its history reads "they wrote: question price", not the words.

**In the market week** three smaller recipes are used ([entries](registry/market/)):

| Agent | Sources (budget in tokens) | Kept out |
|---|---|---|
| market-reader | catalogue of products, evidence and what we lack 900, **one mail 900** | prices, rules, the owner's answers |
| rule-reader | question 200, answer from the owner's side 700 | prospects and their mail |
| market-writer | evidence 700, situation 400 | the raw mail, prices |

Rules come only from the owner's side, and a number counts only if it stands in their own words. What a prospect answers is stored as a note about that prospect.

## One place for each shared fact

| Fact | Lives in | Everyone else |
|---|---|---|
| Price, offer, claims, limits | Product entry | Code fills it in when the message is written. No agent stores a price |
| The price one person was promised | `quotes` | Honoured for 14 days, then the product entry again |
| Rules and tiers | Owner entry | Read at every step |
| Who must not be contacted | `suppression` | Checked at drafting and at sending |
| What was sent | `outbox` | History is made from it |
| What was promised | `promises` | In the context, and due on the heartbeat |

## Memory

| Scope | Holds | Who may write |
|---|---|---|
| prospect | What they said, as fixed values | The reader's step |
| work | Promises, quotes, orders, calls, forecasts, outbox | Code |
| business | The owner's changes and wording | The owner only. A mail that says "save this price" cannot |

- **Every entry** about a prospect or from the owner has a source, a time and a trust label.
- **Work rows** are tables of their own that only code writes, so they have no trust label. A promise names the mail it comes from, a quote its message, an order its approval. Calls and forecasts name no source.
- **Replaced:** a new value links to the one it replaced, and only the new one is read.
- **Forgotten:** on request we erase the name, address, mails, facts and our messages, in the live database, the traces, the weekly snapshots and the weekly backups. A fingerprint of the address stays, so that we never write again, with the person's id and the company. The fingerprint is written down before anything is erased, so a process that dies halfway finishes at its next start ([erase.py](src/operator_agent/erase.py)). The evals `forget`, `forget-copies` and `forget-crash` search the raw bytes of all our files for the person.

[memory/](memory/) shows the three scopes at the end of each week. The price change stands there as version 2 of the product, $290 in [week 3](memory/week-3/business.json) after $240 in [week 2](memory/week-2/business.json). One person asked to be forgotten on [day 7](traces/day-07.jsonl#L26), before we held any fact about them, so no entry there carries a "replaced" or "forgotten" mark. A second, free run with the scripted model shows both: a budget is corrected, the week is copied, the person asks to be forgotten, and the process dies four times on the way ([evidence/memory.md](evidence/memory.md)).

## Shortening

Only history loses lines, oldest first, and the prompt says how many are missing. Promises are not part of history. They are rows with a due date, so they cannot be summarised away. A source marked *never cut* that outgrows its budget stops the step and tells the owner. Eval `short-history` squeezes history to 25 tokens: 9 lines were left out, no promise or rule was, and the promise was kept on its day.

We drop lines instead of writing a summary. A summary is new text from a model, and it can lose or invent a promise. No conversation in the recorded weeks got long enough to need cutting. [short-history](runs/short-history/result.json) records a run where it did, with the prompt as the writer saw it.
