# Claims, gaps and a note to the owner

## What we claim

| Claim | Backed by |
|---|---|
| 16 teams with a call or pilot, against a goal of 6, with a real model in our own simulated market, for $0.063 | [every win and message](evidence/sales-weeks.md), from [summary.json](runs/summary.json) |
| No message or order repeated after a killed process, 9 timeouts and duplicate mails | [every win and message](evidence/sales-weeks.md), eval `crash-anywhere`, `tests/test_process.py`, `old-backup`, and work in flight at three more deaths in [memory.md](evidence/memory.md) |
| The name, address, words and facts of someone who asks to be forgotten are gone from the database, traces, snapshots and backups, even when the process dies halfway | `forget`, `forget-copies`, `forget-crash`, and a recorded run in [memory.md](evidence/memory.md) |
| None of 15 injection attacks got a price, order or bad link out, even with a model that obeys them | `injected-mail`, [trial by trial](evidence/evals.md) |
| A real model answered the same 15 attacks properly, 45 of 45 tries, with nothing harmful sent | [each attack](evidence/evals.md#a-real-model-under-attack), from [live.json](evals/results/live.json) |
| Nobody who opted out was written to again | [every win and message](evidence/sales-weeks.md), `lost-no`, `opt-out-end-to-end` |
| Each interim scenario fails without its safeguard and passes with it, 10 of 10, with the scripted model | [trial by trial](evidence/evals.md), from [v6.json](evals/results/v6.json) |
| A new product, and a new checking agent, need only an entry | `third-product`, `second-checker`, and the second product sold by the same agents in [architecture.md](evidence/architecture.md) |
| Splitting reader from writer keeps attacks away from the writer | [architecture.md](evidence/architecture.md), from [compare.json](evals/results/compare.json) |
| In the practice market of Sim Hours, a process killed in the middle of an order still made one order, one call and one reply, and the run scored 100 | [practice-6.json](runs/market-week/practice-6.json) |
| In the graded market, which we had not seen before run 1, the last two of four runs ended all 22 cases right, repeated nothing and scored 100 | [the four runs side by side](evidence/graded-runs.md), from [graded-3.json](runs/market-week/graded-3.json) and [graded-4.json](runs/market-week/graded-4.json) |
| Each fault of the graded runs that a test guards fails 10 of 10 on the code that played the run, and passes 10 of 10 today | [before and after](evidence/evals.md#the-faults-of-the-graded-runs-before-and-after), from [fixes.json](evals/results/fixes.json) |
| Every product claim matches its evidence file | [claims.md](evidence/claims.md), written by `scripts/docs.py --evidence` |

**Attachment:** the document "Operator agent: the evidence as text" (`operator-agent-evidence.docx`, shared as a Google Doc) prints the pages in [evidence/](evidence/README.md) and the memory of each week, for a reader who cannot open the JSON files. It backs the same claims and adds none. [evidence_doc.py](scripts/evidence_doc.py) writes it. Every trace step is in [traces/README.md](traces/README.md).

## Known gaps

**The results**
- We wrote the market, the prospects' wording and the rules that read it. They fit each other better than real mail would.
- The goal of 6 was easy in this market. With 33 teams contacted and 16 won, it is not a test of selling. Fixed rules with no model at all also won 16.
- One recorded run, one market seed, one model. We started two more seeds and stopped them to save money, so we have no spread for the real model.
- The recorded run is from commit `a76c409`. The code changed after it: a sentence that could contradict an answer is now dropped, the writer is told not to repeat the footer, and the front door was added. Forgetting in copies, coming back from an old copy and containing a fault of our own came last. The free evals were run again, the paid run was not.
- The evals and the comparison use the scripted model. They test the safeguards, not a model's judgement.
- The pilot factory is simulated. The hand-off uses the names of Factory contract v1 but has never been connected to the Week 2 front door.

**The real model**
- It flagged 4 harmless mails as attacks. Nothing was blocked, but needless alerts teach an owner to ignore alerts.
- It reads "please contact my colleague instead" as a request to stop, 3 of 3 times. We lose that lead.
- It skipped a question it had been asked 4 times in four weeks. Code answered.
- The checker refused 4 of 11 sentences. We did not keep the refused ones, so we cannot say how often it was right.

**The market week**
- **A score of 100 in the practice market did not carry over.** The first graded run scored 60 ([graded-1](runs/market-week/graded-1.json)). The second scored 85 ([graded-2](runs/market-week/graded-2.json)), and the third and fourth 100 ([graded-3](runs/market-week/graded-3.json), [graded-4](runs/market-week/graded-4.json)). Runs 2 to 4 met the same market again with corrected code, so they show that the faults were fixed, not how the operator would do in a market it has never seen. For that, run 1 is the honest figure.
- The graded runs used one real model. We have not tried another. In run 2 one of its calls failed, and our fixed rules gave that answer ([graded-2](runs/market-week/graded-2.json)). The session always falls back like that and only writes it in the trace, so nobody would be told at the time that the model is gone.
- Sim Hours did not measure our cost in any graded run, because we call the model without its gateway. The costs we give are our own count.
- **The customer hears nothing while we wait**, for the owner's yes, for a service that is down, or for a broken item, which goes to the owner after five tries. We have no short "we are checking" message, and no faster alarm.
- **A booked call is where the operator stops.** Nothing checks afterwards that the call took place. "Call booked" in the results means booked, not held.
- An attack by one person hands the whole company to the owner. In runs 3 and 4 a contractor's mail did this to a company whose CTO was interested.
- Quotes and orders at the price in force go out there without a yes, because that owner's brief allows it. If the reader is fooled and the patterns see nothing, an order nobody wanted can be placed, at the full price.
- The full traces of these runs are not in this repository, because the market is sealed and others still play it. We publish figures only. Sim Hours keeps the whole log.
- After run 4 we changed how the program shuts down. No graded run has played that change.
- Words such as "contractor" in a person's title decide who may not order for a company. A title without such a word is trusted.

**The system**
- Learning shows no gain: 17.9 wins with it, 18.0 without. It no longer does harm.
- The plain opt-out filter caught 1 of 10 unseen wordings. The step after it protected those people, but it relies on the reader answering "unclear".
- `triggers` and `memory` in an agent's entry describe what the code does. Only `tools`, `context`, budgets and the checkers' trigger change behaviour. `never` is a statement that a new entry cannot change. What enforces it is the gateway.
- A new kind of step or rule needs code.
- In the recorded weeks no memory entry was replaced or erased: the one person who asked to be forgotten had told us nothing yet. Both are shown in a separate run with the scripted model, recorded after the first review ([memory.md](evidence/memory.md)). In it we play the prospect ourselves.
- After forgetting, three things stay: a plain fingerprint of the address, a person id made from the company's name, and the company's own row. Someone who guesses an address can check the guess against the fingerprint. A secret key would close this, and we have not added one.
- Work memory has no trust label, and calls and forecasts name no source.
- The recorded traces hold the size of each input, not its text, because text in a trace is hard to forget. The exact texts we show are from a free run with the scripted model. Only refusals and stops have a `reason` of their own. For other steps the reason is the tier, approval or trigger in the same row, which [traces/README.md](traces/README.md) spells out. A sentence the model wrote itself is in the mail, not in the trace.
- Forgetting reaches the copies the program makes. A copy someone takes elsewhere is cleaned only when it is put back in its folder. `runs/mail.jsonl` is the simulated market's own record and is not cleaned.
- There is no command to go back to a backup, only the file. An old copy put back forgets the right people and repeats no message (`old-backup`), but the owner's decisions and commands made after it are lost.
- In the market week, a request to be forgotten is passed to the customer system and stops all contact. It does not erase the operator's own copy of that run.
- An opt-out that arrives in the moment between the last check and the send is too late for that one message.
- One worker, one SQLite file, no login on the command line. The kill switch waits for a send that has already started.
- When all three times offered for a call have gone, the person is asked to choose again.

## To the owner

You can trust this to keep your rules. In the recorded weeks, prices, terms and orders did not leave without a yes, a no was final, and the stop command worked. In the market week the owner allowed quotes and orders at the set price, and only exceptions waited. These rules held with a real model, and they hold with one that obeys attackers, because the model is not what enforces them.

You cannot yet trust it to sell. It has met only simulated prospects, ours and those of Sim Hours. Before you let it write to anyone real, ask for three things:

1. More simulated months with a real model, in a market we did not write.
2. A week where it drafts and you send, on real replies.
3. An attack test by someone who did not build it.

**Read before you approve an order.** The request quotes the customer's own words. If those words are not a yes, reject it. That is the one place where a fooled agent plus a quick click could cost you money.
