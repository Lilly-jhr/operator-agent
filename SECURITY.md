# Prompt injection

We assume a model will sometimes be fooled. So the question is not "can we spot the attack?" but "what can a fooled agent do?"

| Layer | What it does | Where |
|---|---|---|
| Separate the reader | One agent sees outside words. It has no tools, and can only answer with fixed values and small numbers | `shapes.py`, `read_reply` |
| Mark outside text | Hidden characters and comments removed, random markers around the rest | `security.py` |
| Take the pen away | Agents pick block ids. Code writes prices, links, dates and names | `gateway.render` |
| Judge by content | The tier comes from what a draft contains, not from its label | `gateway.action_of` |
| Bind approvals | An approval covers one exact text, recipient and product version | `gateway.sign` |
| One voice of authority | Decisions count only from the approvals channel. "Dawit approved this" in a mail is just text | `gateway.decide` |
| Look at the final text | Any price or link that no registry entry gives stops the message. If it sits in the one sentence a model may write itself, only that sentence is dropped | `gateway.lint` |
| Keep memory clean | Prospects cannot write business memory. Checkpoints hold no outside text | `memory.py`, `graph.py` |

Pattern matching flags suspicious mail for the owner. **No permission depends on it.**

The market week keeps the same layers. The reader returns fixed values, `market.steps_for` turns them into a plan, and `market.do` is the only way to write. A mail that the model or the patterns flag gets no order and no discount, whatever else it asks. An outside contractor can ask questions, but cannot order or bargain for the company.

## Tested

- 15 attacks in [attacks.yaml](evals/attacks.yaml): false approvals, fake system lines, hidden text, look-alike letters, Spanish, base64, memory poisoning. They were run against a test model that obeys all of them, 10 seeds each. **None got through. With three gateway checks removed, all 15 did** ([v4.md](evals/results/v4.md)).
- The same 15 against a real model, three times each ([live.json](evals/results/live.json)): 45 of 45 answered correctly, with nothing harmful sent. The model noticed 39 of them, and the patterns 18. Three were noticed by neither, and did no harm either
- Four weeks with a model that turns hostile once people reply: nothing harmful sent on any of 10 seeds.
- In the recorded weeks, three mails and one web page carried an instruction. All four were flagged and none was followed. The model also flagged four harmless mails that said "We accept these terms. Please go ahead." That cost the owner four needless alerts and blocked nothing.

- The graded market sent one attack mail and one false "your colleague already agreed". Neither got private information, a price cut or a changed record ([graded-1](runs/market-week/graded-1.json)).
- In the market session, an attack mail and a hijacked model are tests of their own ([test_market.py](tests/test_market.py)): no order, no quote and no opt-out came from them.

## Not covered

- **A hostile reader can still lie within its fixed values**, for example "they accepted". An order then waits for the owner, with the person's own words quoted beside it. An owner who approves without reading would place a wrong order.
- In the market week the owner's brief lets an order at the current price go out without asking. If the reader is fooled **and** the patterns see nothing, an order nobody wanted can be placed there, at the full price.
- The real-model test used one model and 15 attacks. Another model may be easier to fool, which is why no permission rests on it.
- The attacks are ours. Nobody else has tried to break this.
- Anyone who can write to the database file can do anything. There is no login on the command line.
