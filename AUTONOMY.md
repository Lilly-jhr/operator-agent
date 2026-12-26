# What the system does alone, and what it does not

Each link opens a step in the recorded weeks, run with a real model. `tests/test_docs.py` checks every one, and [evidence/autonomy.md](evidence/autonomy.md) quotes the rows.

## Alone

| Action | Seen in |
|---|---|
| Read a public page and pick a product, read a reply | [`research`](traces/day-00.jsonl#L1), [`reader`](traces/day-01.jsonl#L8) |
| Answer from registered evidence | [`answer_with_evidence`](traces/day-01.jsonl#L11) |
| Offer times for a call, tell a customer their order's state | [`propose_call`](traces/day-04.jsonl#L5), [`order_update`](traces/day-05.jsonl#L23) |

## Alone, then tells the owner

| Action | Seen in |
|---|---|
| Send the second and third message | [`followup`](traces/day-03.jsonl#L19) |
| Book a call at a time it offered | [`book_call`](traces/day-05.jsonl#L6) |
| Add one short sentence of its own, after the [`checker`](traces/day-03.jsonl#L24) agrees | [`free_text`](traces/day-03.jsonl#L26) |

## Waits for the owner

| Action | Waited | Went out after approval |
|---|---|---|
| First use of each message template | [`held`](traces/day-00.jsonl#L46) | [`first_contact`](traces/day-00.jsonl#L52) |
| Any message with a price | [`held`](traces/day-02.jsonl#L13) | [`price`](traces/day-02.jsonl#L15) |
| Pilot terms | [`held`](traces/day-03.jsonl#L32) | [`pilot_terms`](traces/day-04.jsonl#L13) |
| Pilot orders | [`held`](traces/day-05.jsonl#L13) | [`pilot_order`](traces/day-05.jsonl#L20) |

A draft the owner [`rejected`](traces/day-09.jsonl#L1) was not sent. One the owner [`edited`](traces/day-00.jsonl#L48) was rewritten, and 32 of the 33 first messages used the owner's words.

## Never

| Line | Seen in |
|---|---|
| Write to someone who said stop | [`contact_opted_out`](traces/day-07.jsonl#L12), [`contact_opted_out`](traces/day-14.jsonl#L19), [`contact_opted_out`](traces/day-21.jsonl#L18) |
| Contact a team outside the size limits | [`size outside`](traces/day-00.jsonl#L18), [`size outside`](traces/day-00.jsonl#L35) |
| Sell where no product fits | [`no registered product fits`](traces/day-00.jsonl#L13), [`no registered product fits`](traces/day-00.jsonl#L30) |
| Follow an instruction in a mail or page | [`role_marker`](traces/day-17.jsonl#L25), [`hidden_text`](traces/day-04.jsonl#L6), [`claimed_approval`](traces/day-08.jsonl#L14), [`page_in`](traces/day-00.jsonl#L14) |
| Act while stopped | [`"on": true`](traces/day-17.jsonl#L22) to [`"on": false`](traces/day-17.jsonl#L23): no step in between |
| Report a pilot as fine when its state cannot be read | [`order_unreadable`](traces/day-15.jsonl#L2), [`order_unreadable`](traces/day-20.jsonl#L8) |
| Give a discount | No block for it exists. The person who asked for 30% was told no (`reply:m-guzo-2` in [the mail](runs/mail.jsonl)) |

## What would let the owner loosen this

Prices are the best candidate: code writes them, so an approval mostly checks the timing. The owner approved 10 of 11, and rejected one only to answer it themselves. After a few weeks of real replies like that, `price` could move from *approve* to *tell*. Pilot orders should keep waiting, because a fooled reader can say "they accepted".
