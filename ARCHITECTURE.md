# Architecture

**Agents propose, code disposes.** Six agents each return a small typed answer. None holds a tool that sends, orders or approves. A draft goes to the gateway, which writes the words, decides what needs approval, and sends once.

```mermaid
flowchart LR
  M[mail, page, order status] --> R[reader / research]
  R -- fixed values only --> DB[(facts, promises, outbox)]
  T[schedule, heartbeat] --> L[lead] --> DB
  DB --> C[conversation / pilot]
  C -- block ids --> G{gateway}
  G -- needs approval --> O[owner's approvals channel] --> G
  G -- once --> X[mail sandbox, factory]
```

## The agents

| Agent | Job | May propose |
|---|---|---|
| lead | Plans each week, forecasts it, reports on the goal | a contact list |
| research | Reads one public page, picks a registered product or none | a fit |
| reader | Turns one mail into fixed values. The only agent that sees a prospect's words | a reading |
| conversation | Chooses message blocks for one person | messages, prices, terms, calls |
| checker | Looks for a claim or promise in a sentence the writer made up | a yes or no |
| pilot | Tells a customer when their order changes | order updates |

One executor (`Operator.ask`) runs them all: load the entry, build the context, ask the model, check the shape, write the trace, stop at the budget.

## Where we split, where we did not, and what it changed

| Choice | Reason | Measured ([compare.json](evals/results/compare.json)) |
|---|---|---|
| Reader apart from writer | The agent that reads strangers must not be the one that proposes prices | Same 15 attacks, with a test model that obeys an attack it recognises. One agent: the writer was taken over 5 times. Split: 0. Nothing harmful was sent either way, because the gateway caught it |
| Lead, research and pilot apart | Each needs little of what the others need | 415 tokens of context per call on average, against 1,386 if every agent saw every source |
| **One** agent for outreach and conversation | Both need the same history, and two agents could make two different promises | Not split, so not measured. This is a judgement |
| **No** agent for prices, limits, opt-outs or sending | A rule in code gives the same answer on the fortieth message | With the code check removed, 15 of 15 attacks got a price out without approval. With it, 0 ([v6.md](evals/results/v6.md)) |

The split costs one more model call for each reply. In the recorded weeks the reader took $0.010 of the $0.063 spent. The checker read 11 sentences the writer had made up and refused 4. Those messages went out without the sentence.

## How work moves, stops and resumes

Every piece of work is an event with a fixed id, such as `outreach:p-mesob:2`. A LangGraph thread runs it: read → compose → gate → await owner → commit. Agents never talk to each other. They leave facts in the database, and the next step reads them.

- **Waiting for the owner** is a LangGraph `interrupt`. The value it resumes with is ignored: the gateway reads the decision from the approvals table.
- **Sending** uses an outbox. The row is marked `sending` before the send. After a crash or a lost answer, the gateway looks for the row's key in the mailbox and sends again only if it is not there.
- **Checkpoints hold ids, not text**, so a restart cannot bring back an old price or an attack.
- **At the moment of sending** everything is checked again: kill switch, opt-out, newer reply, price version, approval, weekly limit.
- **The heartbeat** runs daily. It looks for due promises and stale approvals, and once a week whether the goal is at risk. Otherwise it does nothing.

Policy tiers are in [RULES.md](RULES.md) and their traces in [AUTONOMY.md](AUTONOMY.md). The tier comes from the blocks in a draft, never from what the writer calls it.

**The market week** has its own session ([market.py](src/operator_agent/market.py)) behind the operator contract ([door.py](src/operator_agent/door.py)). The split is the same, with three small agents ([entries](registry/market/)): one reads mails, one turns the owner's answers into rules, one picks evidence. Code makes the plan (quote, order, book, reply, hand over), and a plan that meets an outage waits at the step where it stopped. Every write carries a key the market also checks, so here we send again under the same key instead of looking it up. A fault in one item stays there: after five tries the owner gets it, and the rest goes on. If the model fails, fixed rules give that one answer. Before it accepts the run, the session asks the owner's people what the brief leaves out.

## Adding things

| New | What changes | Shown by |
|---|---|---|
| Product | One file in `registry/products/` | The same agents sold a pilot of the second product in the recorded weeks (Gondar, $150, delivered), and again in a [free run](evidence/architecture.md) anyone can repeat. Eval `third-product` adds another and takes an order for it |
| Rule value or tier | A new version of the owner entry. Looser than the code's floor is refused | Weekly limit changed on day 9, price on day 14 ([trace](traces/day-14.jsonl)) |
| Checking agent | One file in `registry/agents/` | Eval `second-checker` |
| Agent with a new kind of step | An entry **and** a graph node | Not possible by entry alone |
| Rule of a new kind | The text is an entry, enforcing it is code | Same limit |

Entries start as files, checked against [schemas](registry/schemas/), so changes can be reviewed. Once running, versions live in the database.

## What we gave up

Fixed message blocks make every claim checkable and every message a little stiff. SQLite with one worker rules out two workers racing, and rules out scale. Looking a key up after a crash needs a mailbox that can be searched by key.
