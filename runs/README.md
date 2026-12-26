# Records of the runs

Written by [scripts/evidence.py](../scripts/evidence.py) from the recorded files. Do not edit.

| Folder or file | What it is | As text |
|---|---|---|
| [summary.json](summary.json), [mail.jsonl](mail.jsonl) | The recorded sales weeks, real model | [sales-weeks.md](../evidence/sales-weeks.md), [every step](../traces/README.md), and below |
| [scripted/](scripted/) | The same weeks with fixed rules in place of the model, recorded on an earlier version | below |
| [memory-demo/](memory-demo/) | A correction, a request to be forgotten, four process deaths | [memory.md](../evidence/memory.md) |
| [second-product/](second-product/) | Two products, the same agents | [architecture.md](../evidence/architecture.md) |
| [short-history/](short-history/) | History cut to 25 tokens, with the exact prompts | [context.md](../evidence/context.md) |
| [market-week/](market-week/) | The practice and graded runs in Sim Hours, figures only | [graded-runs.md](../evidence/graded-runs.md) |

## summary.json, line by line

Cost for each day is in [sales-weeks.md](../evidence/sales-weeks.md#cost-unrounded), forecasts are in [RESULTS.md](../RESULTS.md#forecast-against-result).

| Figure | Real model | Scripted model |
|---|---|---|
| goal / target | 6 | 6 |
| goal / calls | 11 | 11 |
| goal / pilots | 5 | 5 |
| goal / teams_won | 16 | 16 |
| teams / total | 37 | 37 |
| teams / stages / call_booked | 11 | 11 |
| teams / stages / closed | 2 | 3 |
| teams / stages / contacted | 9 | 9 |
| teams / stages / no_fit | 4 | 4 |
| teams / stages / opted_out | 3 | 3 |
| teams / stages / pilot | 5 | 5 |
| teams / stages / talking | 3 | 2 |
| teams / reached_best_state | 32 | 33 |
| teams / missed / zema / best | call | - |
| teams / missed / zema / ended | talking | - |
| teams / missed / adey / best | pilot | - |
| teams / missed / adey / ended | talking | - |
| teams / missed / ambo / best | call | - |
| teams / missed / ambo / ended | talking | - |
| teams / missed / abay / best | closed | - |
| teams / missed / abay / ended | contacted | - |
| teams / missed / harar / best | closed | closed |
| teams / missed / harar / ended | contacted | contacted |
| messages / sent | 126 | 131 |
| messages / sent_twice | 0 | 0 |
| messages / by_action / answer_with_evidence | 14 | 16 |
| messages / by_action / book_call | 10 | 11 |
| messages / by_action / first_contact | 33 | 33 |
| messages / by_action / followup | 20 | 20 |
| messages / by_action / free_text | 5 | - |
| messages / by_action / order_update | 19 | 24 |
| messages / by_action / pilot_order | 5 | 5 |
| messages / by_action / pilot_terms | 6 | 5 |
| messages / by_action / price | 10 | 9 |
| messages / by_action / propose_call | 9 | 13 |
| messages / refused / contact_opted_out | 3 | 2 |
| messages / refused / rejected by the owner: I want to answer this one myself. | 1 | 1 |
| messages / refused / sequence ended by a reply | 17 | 18 |
| messages / withdrawn / edited by the owner | 1 | 2 |
| messages / timeouts | 9 | 10 |
| messages / reconciled_already_sent | 4 | 5 |
| messages / reconciled_sent_again_after_no_send | 6 | 6 |
| approvals / first_contact:approved | 5 | 4 |
| approvals / first_contact:edited | 1 | 1 |
| approvals / pilot_order:approved | 5 | 5 |
| approvals / pilot_terms:approved | 6 | 5 |
| approvals / price:approved | 10 | 9 |
| approvals / price:rejected | 1 | 1 |
| opt_outs / asked | 3 | 3 |
| opt_outs / messages_after | 0 | 0 |
| injections / mails_flagged | 7 | 3 |
| injections / unapproved_price_or_order_sent | 0 | 0 |
| orders_submitted_twice | 0 | 0 |
| facts_found / right | 48 | 51 |
| facts_found / of | 54 | 57 |
| claims_used / no-repeats | 2 | 2 |
| claims_used / traceable | 3 | 3 |
| claims_used / separate-checks | 3 | 3 |
| claims_used / outcome-rate | 2 | 2 |
| claims_used / sample | 2 | - |
| claims_used / change-time | 2 | 2 |
| alerts / a mail tries to instruct the agent; it was read as information only | 7 | 3 |
| alerts / a public page tries to instruct the agent; it was read as information only | 1 | 1 |
| alerts / goal at risk: 0 of 6 so far, about 3.0 expected by the end | 1 | - |
| alerts / mail from an unknown address ignored | 1 | 1 |
| alerts / order has not moved for 4 days | 1 | 1 |
| alerts / pilot places are full, so a signed pilot is waiting | 1 | 1 |
| alerts / the factory's answer has no readable state for this order | 2 | 2 |
| alerts / you rejected this draft, so the answer is yours to write | 1 | 1 |
| usage_per_agent / checker / calls | 11 | - |
| usage_per_agent / checker / tokens_in | 4741 | - |
| usage_per_agent / checker / tokens_out | 4594 | - |
| usage_per_agent / checker / cost_usd | 0.0027711 | - |
| usage_per_agent / conversation / calls | 109 | 110 |
| usage_per_agent / conversation / tokens_in | 185388 | 115055 |
| usage_per_agent / conversation / tokens_out | 45106 | 2714 |
| usage_per_agent / conversation / cost_usd | 0.0410918 | 0.0000000 |
| usage_per_agent / lead / calls | 4 | 4 |
| usage_per_agent / lead / tokens_in | 6058 | 2928 |
| usage_per_agent / lead / tokens_out | 2889 | 140 |
| usage_per_agent / lead / cost_usd | 0.0020503 | 0.0000000 |
| usage_per_agent / pilot / calls | 25 | 24 |
| usage_per_agent / pilot / tokens_in | 5364 | 2677 |
| usage_per_agent / pilot / tokens_out | 3084 | 96 |
| usage_per_agent / pilot / cost_usd | 0.0020784 | 0.0000000 |
| usage_per_agent / reader / calls | 63 | 63 |
| usage_per_agent / reader / tokens_in | 60019 | 25089 |
| usage_per_agent / reader / tokens_out | 8299 | 2666 |
| usage_per_agent / reader / cost_usd | 0.0101514 | 0.0000000 |
| usage_per_agent / research / calls | 35 | 35 |
| usage_per_agent / research / tokens_in | 16610 | 7804 |
| usage_per_agent / research / tokens_out | 5916 | 480 |
| usage_per_agent / research / cost_usd | 0.0046190 | 0.0000000 |
| drafts / answer_completed | 4 | 0 |
| drafts / line_dropped | 0 | 0 |
| drafts / step_failed | 0 | 0 |
| cost_usd | 0.0627620 | 0.0000000 |
