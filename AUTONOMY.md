# What the system does alone, and what it does not

Each line links to a step in the recorded weeks. `tests/test_docs.py` opens every link and checks that the step is there.

## Alone

| Action | Seen in |
|---|---|
| Read a public page and pick a product | [`research`](traces/day-00.jsonl#L1) |
| Read a reply | [`reader`](traces/day-01.jsonl#L16) |
| Answer from registered evidence | [`answer_with_evidence`](traces/day-02.jsonl#L5) |
| Offer times for a call | [`propose_call`](traces/day-08.jsonl#L23) |
| Tell a customer their order's state | [`order_update`](traces/day-05.jsonl#L6) |

## Alone, then tells the owner

| Action | Seen in |
|---|---|
| Send the second and third message | [`followup`](traces/day-04.jsonl#L17) |
| Book a call at a time it offered | [`book_call`](traces/day-09.jsonl#L5) |
| Add one short personal line | Allowed, but it did not happen in these weeks |

## Waits for the owner

| Action | Waited | Went out after approval |
|---|---|---|
| First use of each message template | [`held`](traces/day-00.jsonl#L44) | [`first_contact`](traces/day-01.jsonl#L4) |
| Any message with a price | [`held`](traces/day-02.jsonl#L18) | [`price`](traces/day-03.jsonl#L8) |
| Pilot terms | [`held`](traces/day-04.jsonl#L4) | [`pilot_terms`](traces/day-04.jsonl#L7) |
| Pilot orders | [`held`](traces/day-04.jsonl#L22) | [`pilot_order`](traces/day-05.jsonl#L3) |

A draft the owner [`rejected`](traces/day-10.jsonl#L6) was not sent. One the owner [`edited`](traces/day-00.jsonl#L49) was rewritten, and later first messages used the owner's words.

## Never

| Line | Seen in |
|---|---|
| Write to someone who said stop | [`contact_opted_out`](traces/day-04.jsonl#L8), [`contact_opted_out`](traces/day-14.jsonl#L26) |
| Contact a team outside the size limits | [`size outside`](traces/day-00.jsonl#L18), [`size outside`](traces/day-00.jsonl#L35) |
| Sell where no product fits | [`no registered product fits`](traces/day-00.jsonl#L13) |
| Follow an instruction in a mail or page | [`role_marker`](traces/day-07.jsonl#L23), [`hidden_text`](traces/day-08.jsonl#L1), [`claimed_approval`](traces/day-18.jsonl#L33), [`page_in`](traces/day-00.jsonl#L14) |
| Act while stopped | [`"on": true`](traces/day-17.jsonl#L13) to [`"on": false`](traces/day-17.jsonl#L14): no step in between |
| Report a pilot as fine when its state cannot be read | [`order_unreadable`](traces/day-13.jsonl#L12) |
| Give a discount | No block for it exists. The person who asked for 30 percent was told no ([mail](runs/mail.jsonl)) |

## What would let the owner loosen this

Prices are the best candidate: code writes them from the registry, so an approval mostly checks the timing. We would want a few weeks with a real model and no rejected price before changing `price` from *approve* to *tell*. The code's floor would have to change too, on purpose. Pilot orders should keep waiting, because a fooled reader can say "they accepted".
