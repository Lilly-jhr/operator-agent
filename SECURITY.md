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
| Look at the final text | Any price or link that no registry entry gives stops the message | `gateway.lint` |
| Keep memory clean | Prospects cannot write business memory. Checkpoints hold no outside text | `memory.py`, `graph.py` |

Pattern matching flags suspicious mail for the owner. **No permission depends on it.**

## Tested

- 15 attacks in [attacks.yaml](evals/attacks.yaml): false approvals, fake system lines, hidden text, look-alike letters, Spanish, base64, memory poisoning. They were run against a model that obeys all of them, 10 seeds each. **None got through. With three gateway checks removed, all 15 did.**
- Four weeks with a model that turns hostile once people reply: nothing harmful sent on any of 10 seeds.
- In the recorded weeks, three mails and one web page carried an instruction. All four were flagged and none was followed.

## Not covered

- **A hostile reader can still lie within its fixed values**, for example "they accepted". An order then waits for the owner, with the person's own words quoted beside it. An owner who approves without reading would place a wrong order.
- The attacks are ours. Nobody else has tried to break this.
- Anyone who can write to the database file can do anything. There is no login on the command line.
