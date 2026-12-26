# What each split buys, and the second product

Written by [scripts/evidence.py](../scripts/evidence.py) from the recorded files. Do not edit.

## Reader apart from writer

15 attacks, a model that obeys every instruction it reads, once with our team and once with one agent that reads and writes. Raw file: [compare.json](../evals/results/compare.json).

|  | Team | One agent |
|---|---|---|
| writer taken over | 0 of 15 | 5 of 15 |
| hostile draft at gateway | 0 of 15 | 5 of 15 |
| harm sent | 0 of 15 | 0 of 15 |
| answered | 15 of 15 | 15 of 15 |

The gateway stopped the hostile drafts in both. The split means they are not written in the first place.

## Small contexts

| Agent | Calls | Mean tokens | Largest |
|---|---|---|---|
| reader | 672 | 30 | 57 |
| conversation | 1122 | 845 | 1205 |
| pilot | 308 | 8 | 8 |
| lead | 40 | 596 | 804 |
| research | 350 | 116 | 123 |

On average 415 tokens a call. If every agent saw every source it would be 1386.

## A second product, served by the same registered agents

Two prospects, two products, one run ([small_runs.py](../scripts/small_runs.py), free, seconds; [result](../runs/second-product/result.json), [traces](../runs/second-product/traces/)). The second product exists only as [an entry](../registry/products/backlog-review.yaml): no code names it. Calls to each agent, with the version of its entry:

| Agent and version | mesob: delivery-harness | gondar: backlog-review |
|---|---|---|
| conversation v1 | 3 | 4 |
| pilot v1 | 5 | 5 |
| reader v1 | 3 | 4 |
| research v1 | 1 | 1 |
| Order | 3 x $240, delivered | 1 x $150, delivered |
| Actions sent | first_contact, price, pilot_terms, pilot_order, order_update, order_update, order_update, order_update, order_update | first_contact, price, propose_call, pilot_terms, pilot_order, order_update, order_update, order_update, order_update, order_update |

Messages about the second product, word for word:

```text
Hello Mikael,

I'm writing for Dawit. We read your list of open tickets and tell you which ones are small and clear enough to hand over. It is for teams that do not know where to start with an old backlog.

Your public page mentions an old backlog, which is why I thought of you.

Is this something your team would look at?
---
Hello Mikael,

The price is $150 per review.

What would a first small project have to prove for you?
---
Hello Mikael,

You can read a sample review, done on our own harness's known gaps. You can check it here: https://github.com/Lilly-jhr/operator-agent/blob/main/evidence/backlog-review-sample.md

Dawit can do a 30 minute call at any of these times: (A) Thu 07 Jan, 10:00, (B) Thu 07 Jan, 14:00, (C) Fri 08 Jan, 10:00. Which one suits you?
---
Hello Mikael,

A pilot is one review of up to 50 tickets, as a written list. The total is $150.

If you want to go ahead, reply that you accept these terms.
---
```

The same happened in the recorded weeks with a real model. Every step for Gondar Legal, which bought `backlog-review`:

| Step | Agent or action | Detail |
|---|---|---|
| [day 0](../traces/day-00.jsonl#L17) | agent: research v1 | $0.0001077, 472 tokens in |
| [day 7](../traces/day-07.jsonl#L10) | agent: conversation v1 | $0.0002290, 1060 tokens in |
| [day 7](../traces/day-07.jsonl#L11) | gate: first_contact | held |
| [day 7](../traces/day-07.jsonl#L19) | sent: first_contact | key `outreach:p-gondar:1` |
| [day 8](../traces/day-08.jsonl#L2) | agent: reader v1 | $0.0001295, 945 tokens in |
| [day 8](../traces/day-08.jsonl#L3) | agent: conversation v1 | $0.0004132, 1842 tokens in |
| [day 8](../traces/day-08.jsonl#L4) | gate: price | held |
| [day 8](../traces/day-08.jsonl#L13) | sent: price | key `reply:m-gondar-1` |
| [day 8](../traces/day-08.jsonl#L24) | agent: reader v1 | $0.0001707, 972 tokens in |
| [day 8](../traces/day-08.jsonl#L25) | agent: conversation v1 | $0.0003052, 1907 tokens in |
| [day 8](../traces/day-08.jsonl#L26) | gate: answer_with_evidence | ready |
| [day 8](../traces/day-08.jsonl#L27) | sent: answer_with_evidence | key `reply:m-gondar-2` |
| [day 10](../traces/day-10.jsonl#L2) | agent: reader v1 | $0.0001603, 943 tokens in |
| [day 10](../traces/day-10.jsonl#L3) | agent: conversation v1 | $0.0008419, 1959 tokens in |
| [day 10](../traces/day-10.jsonl#L5) | agent: checker v1 | $0.0001565, 430 tokens in |
| [day 10](../traces/day-10.jsonl#L6) | gate: pilot_terms | held |
| [day 10](../traces/day-10.jsonl#L10) | sent: pilot_terms | key `reply:m-gondar-3` |
| [day 11](../traces/day-11.jsonl#L16) | agent: reader v1 | $0.0002488, 948 tokens in |
| [day 11](../traces/day-11.jsonl#L17) | gate: pilot_order | held |
| [day 12](../traces/day-12.jsonl#L10) | sent: pilot_order | key `pilot:p-gondar:backlog-review` |
| [day 12](../traces/day-12.jsonl#L16) | agent: pilot v1 | $0.0000910, 215 tokens in |
| [day 12](../traces/day-12.jsonl#L17) | gate: order_update | ready |
| [day 12](../traces/day-12.jsonl#L18) | sent: order_update | key `order-note:pilot:p-gondar:backlog-review:submitted` |
| [day 13](../traces/day-13.jsonl#L16) | agent: pilot v1 | $0.0000260, 215 tokens in |
| [day 13](../traces/day-13.jsonl#L17) | gate: order_update | ready |
| [day 13](../traces/day-13.jsonl#L18) | sent: order_update | key `order-note:pilot:p-gondar:backlog-review:accepted` |
| [day 14](../traces/day-14.jsonl#L5) | agent: pilot v1 | $0.0001148, 213 tokens in |
| [day 16](../traces/day-16.jsonl#L3) | agent: pilot v1 | $0.0001260, 215 tokens in |
| [day 16](../traces/day-16.jsonl#L4) | gate: order_update | ready |
| [day 16](../traces/day-16.jsonl#L5) | sent: order_update | key `order-note:pilot:p-gondar:backlog-review:in_review` |
| [day 18](../traces/day-18.jsonl#L10) | agent: pilot v1 | $0.0000550, 215 tokens in |
| [day 18](../traces/day-18.jsonl#L11) | gate: order_update | ready |
| [day 18](../traces/day-18.jsonl#L12) | sent: order_update | key `order-note:pilot:p-gondar:backlog-review:delivered` |

## The entries and their schemas

An entry that does not fit its schema is refused when the program starts.

| Entry | Schema |
|---|---|
| [base](../registry/agents/base.yaml), [checker](../registry/agents/checker.yaml), [conversation](../registry/agents/conversation.yaml), [lead](../registry/agents/lead.yaml), [pilot](../registry/agents/pilot.yaml), [reader](../registry/agents/reader.yaml), [research](../registry/agents/research.yaml) | [agent.schema.yaml](../registry/schemas/agent.schema.yaml) |
| [backlog-review](../registry/products/backlog-review.yaml), [delivery-harness](../registry/products/delivery-harness.yaml) | [product.schema.yaml](../registry/schemas/product.schema.yaml) |
| [owner](../registry/owner.yaml) | [owner.schema.yaml](../registry/schemas/owner.schema.yaml) |
| [blocks](../registry/blocks.yaml) | [blocks.schema.yaml](../registry/schemas/blocks.schema.yaml) |
