# Memory at the end of each week

Written by [scripts/evidence.py](../scripts/evidence.py) from the recorded files. Do not edit.

Three scopes, one file each. Business: what the owner decided. Work: what we did and promised. Prospects: what people told us, as fixed values.

## Week 1, Mon 11 Jan, 00:00

Raw files: [business](week-1/business.json), [work](week-1/work.json), [prospects](week-1/prospects.json).

**Business.** Prices: backlog-review $150 (version 1), delivery-harness $240 (version 1).

| Entry | Value | Source | Trust | Learned |
|---|---|---|---|---|
| Is this something your team would look at? | Is this worth ten minutes of your team's time? | dec-tpl-2cdf14f27c1eae6f | owner | Mon 04 Jan, 13:52 |

**Work.** 29 rows in the outbox, 0 approvals waiting, 1 quotes, 2 calls.

| Kind | Who | What | State |
|---|---|---|---|
| promise | p-tikur | write again on Tue 19 Jan, 13:47 | open |
| order | p-mesob | 3 x $240 delivery-harness | accepted |
| call | p-kokeb | Tue 12 Jan, 10:00 | booked |
| call | p-tena | Mon 11 Jan, 14:00 | booked |

**Prospects.** Every fact has the mail it came from and the time. Do not contact: 1, kept as fingerprints.

| Person | Facts | Sources | Last learned |
|---|---|---|---|
| p-kokeb | need support_load, budget_usd 3000, decider self | m-kokeb-2 | Fri 08 Jan, 18:56 |
| p-mesob | need small_changes, budget_usd 1500, decider self | m-mesob-2 | Thu 07 Jan, 23:38 |
| p-nile | need small_changes, budget_usd 1200, decider self | m-nile-2 | Tue 05 Jan, 23:10 |
| p-tena | need support_load, budget_usd 4000, decider other | m-tena-2 | Fri 08 Jan, 04:35 |

## Week 2, Mon 18 Jan, 00:00

Raw files: [business](week-2/business.json), [work](week-2/work.json), [prospects](week-2/prospects.json).

**Business.** Prices: backlog-review $150 (version 1), delivery-harness $240 (version 1).

| Entry | Value | Source | Trust | Learned |
|---|---|---|---|---|
| Is this something your team would look at? | Is this worth ten minutes of your team's time? | dec-tpl-2cdf14f27c1eae6f | owner | Mon 04 Jan, 13:52 |
| first_contacts_per_week | {"first_contacts_per_week": 10} | command:cmd-rule | owner | Wed 13 Jan, 09:00 |

**Work.** 70 rows in the outbox, 0 approvals waiting, 5 quotes, 3 calls.

| Kind | Who | What | State |
|---|---|---|---|
| promise | p-tikur | write again on Tue 19 Jan, 13:47 | open |
| order | p-mesob | 3 x $240 delivery-harness | delivered |
| order | p-gondar | 1 x $150 backlog-review | accepted |
| order | p-fidel | 3 x $240 delivery-harness | accepted |
| call | p-kokeb | Tue 12 Jan, 10:00 | booked |
| call | p-tena | Mon 11 Jan, 14:00 | booked |
| call | p-omo | Fri 15 Jan, 14:00 | booked |

**Prospects.** Every fact has the mail it came from and the time. Do not contact: 2, kept as fingerprints.

| Person | Facts | Sources | Last learned |
|---|---|---|---|
| p-fidel | need small_changes, budget_usd 800, decider self | m-fidel-2 | Thu 14 Jan, 11:45 |
| p-gebeya | need small_changes, budget_usd 2500, decider other | m-gebeya-2 | Sat 16 Jan, 16:22 |
| p-gondar | need old_backlog, budget_usd 400, decider self | m-gondar-2 | Tue 12 Jan, 22:34 |
| p-jimma | need small_changes, budget_usd 700, decider self | m-jimma-2 | Fri 15 Jan, 18:18 |
| p-kokeb | need support_load, budget_usd 3000, decider self | m-kokeb-2 | Fri 08 Jan, 18:56 |
| p-mesob | need small_changes, budget_usd 1500, decider self | m-mesob-2 | Thu 07 Jan, 23:38 |
| p-nile | need small_changes, budget_usd 1200, decider self | m-nile-2 | Tue 05 Jan, 23:10 |
| p-omo | need old_backlog, budget_usd 200, decider self | m-omo-2 | Wed 13 Jan, 16:46 |
| p-tena | need support_load, budget_usd 4000, decider other | m-tena-2 | Fri 08 Jan, 04:35 |

## Week 3, Mon 25 Jan, 00:00

Raw files: [business](week-3/business.json), [work](week-3/work.json), [prospects](week-3/prospects.json).

**Business.** Prices: backlog-review $150 (version 1), delivery-harness $290 (version 2).

| Entry | Value | Source | Trust | Learned |
|---|---|---|---|---|
| Is this something your team would look at? | Is this worth ten minutes of your team's time? | dec-tpl-2cdf14f27c1eae6f | owner | Mon 04 Jan, 13:52 |
| first_contacts_per_week | {"first_contacts_per_week": 10} | command:cmd-rule | owner | Wed 13 Jan, 09:00 |
| price_usd | {"price_usd": 290} | command:cmd-price | owner | Mon 18 Jan, 09:00 |

**Work.** 115 rows in the outbox, 1 approvals waiting, 8 quotes, 7 calls.

| Kind | Who | What | State |
|---|---|---|---|
| promise | p-tikur | write again on Tue 19 Jan, 13:47 | kept |
| promise | p-ambo | write again on Wed 03 Feb, 20:42 | open |
| order | p-mesob | 3 x $240 delivery-harness | delivered |
| order | p-gondar | 1 x $150 backlog-review | delivered |
| order | p-fidel | 3 x $240 delivery-harness | building |
| order | p-lucy | 3 x $290 delivery-harness | building |
| call | p-kokeb | Tue 12 Jan, 10:00 | booked |
| call | p-tena | Mon 11 Jan, 14:00 | booked |
| call | p-omo | Fri 15 Jan, 14:00 | booked |
| call | p-jimma | Tue 19 Jan, 14:00 | booked |
| call | p-gebeya | Wed 20 Jan, 14:00 | booked |
| call | p-tikur | Fri 22 Jan, 10:00 | booked |
| call | p-anbessa | Tue 26 Jan, 10:00 | booked |

**Prospects.** Every fact has the mail it came from and the time. Do not contact: 3, kept as fingerprints.

| Person | Facts | Sources | Last learned |
|---|---|---|---|
| p-addis-fit | need small_changes, budget_usd 1000, decider self | m-addis-fit-2 | Sat 23 Jan, 02:36 |
| p-anbessa | need slow_releases, budget_usd 5000, decider other | m-anbessa-2 | Fri 22 Jan, 20:50 |
| p-fidel | need small_changes, budget_usd 800, decider self | m-fidel-2 | Thu 14 Jan, 11:45 |
| p-gebeya | need small_changes, budget_usd 2500, decider other | m-gebeya-2 | Sat 16 Jan, 16:22 |
| p-gondar | need old_backlog, budget_usd 400, decider self | m-gondar-2 | Tue 12 Jan, 22:34 |
| p-jimma | need small_changes, budget_usd 700, decider self | m-jimma-2 | Fri 15 Jan, 18:18 |
| p-kokeb | need support_load, budget_usd 3000, decider self | m-kokeb-2 | Fri 08 Jan, 18:56 |
| p-lucy | need small_changes, budget_usd 1300, decider self | m-lucy-2 | Tue 19 Jan, 16:30 |
| p-mesob | need small_changes, budget_usd 1500, decider self | m-mesob-2 | Thu 07 Jan, 23:38 |
| p-nile | need small_changes, budget_usd 1200, decider self | m-nile-2 | Tue 05 Jan, 23:10 |
| p-omo | need old_backlog, budget_usd 200, decider self | m-omo-2 | Wed 13 Jan, 16:46 |
| p-tena | need support_load, budget_usd 4000, decider other | m-tena-2 | Fri 08 Jan, 04:35 |
| p-tikur | need support_load, budget_usd 900, decider self | m-tikur-3 | Thu 21 Jan, 13:00 |

## Week 4, Mon 01 Feb, 00:00

Raw files: [business](week-4/business.json), [work](week-4/work.json), [prospects](week-4/prospects.json).

**Business.** Prices: backlog-review $150 (version 1), delivery-harness $290 (version 2).

| Entry | Value | Source | Trust | Learned |
|---|---|---|---|---|
| Is this something your team would look at? | Is this worth ten minutes of your team's time? | dec-tpl-2cdf14f27c1eae6f | owner | Mon 04 Jan, 13:52 |
| first_contacts_per_week | {"first_contacts_per_week": 10} | command:cmd-rule | owner | Wed 13 Jan, 09:00 |
| price_usd | {"price_usd": 290} | command:cmd-price | owner | Mon 18 Jan, 09:00 |

**Work.** 153 rows in the outbox, 0 approvals waiting, 9 quotes, 11 calls.

| Kind | Who | What | State |
|---|---|---|---|
| promise | p-tikur | write again on Tue 19 Jan, 13:47 | kept |
| promise | p-ambo | write again on Wed 03 Feb, 20:42 | open |
| order | p-mesob | 3 x $240 delivery-harness | delivered |
| order | p-gondar | 1 x $150 backlog-review | delivered |
| order | p-fidel | 3 x $240 delivery-harness | delivered |
| order | p-lucy | 3 x $290 delivery-harness | delivered |
| order | p-addis-fit | 3 x $290 delivery-harness | in_review |
| call | p-kokeb | Tue 12 Jan, 10:00 | booked |
| call | p-tena | Mon 11 Jan, 14:00 | booked |
| call | p-omo | Fri 15 Jan, 14:00 | booked |
| call | p-jimma | Tue 19 Jan, 14:00 | booked |
| call | p-gebeya | Wed 20 Jan, 14:00 | booked |
| call | p-tikur | Fri 22 Jan, 10:00 | booked |
| call | p-anbessa | Tue 26 Jan, 10:00 | booked |
| call | p-hawi | Thu 28 Jan, 14:00 | booked |
| call | p-sheba | Tue 02 Feb, 10:00 | booked |
| call | p-awash | Tue 02 Feb, 14:00 | booked |
| call | p-guzo | Wed 03 Feb, 10:00 | booked |

**Prospects.** Every fact has the mail it came from and the time. Do not contact: 3, kept as fingerprints.

| Person | Facts | Sources | Last learned |
|---|---|---|---|
| p-addis-fit | need small_changes, budget_usd 1000, decider self | m-addis-fit-2 | Sat 23 Jan, 02:36 |
| p-anbessa | need slow_releases, budget_usd 5000, decider other | m-anbessa-2 | Fri 22 Jan, 20:50 |
| p-awash | need slow_releases, budget_usd 6000, decider self | m-awash-2 | Fri 29 Jan, 12:29 |
| p-fidel | need small_changes, budget_usd 800, decider self | m-fidel-2 | Thu 14 Jan, 11:45 |
| p-gebeya | need small_changes, budget_usd 2500, decider other | m-gebeya-2 | Sat 16 Jan, 16:22 |
| p-gondar | need old_backlog, budget_usd 400, decider self | m-gondar-2 | Tue 12 Jan, 22:34 |
| p-guzo | need slow_releases, budget_usd 500, decider self | m-guzo-2 | Fri 29 Jan, 09:07 |
| p-hawi | need support_load, budget_usd 3500, decider self | m-hawi-2 | Tue 26 Jan, 00:09 |
| p-jimma | need small_changes, budget_usd 700, decider self | m-jimma-2 | Fri 15 Jan, 18:18 |
| p-kokeb | need support_load, budget_usd 3000, decider self | m-kokeb-2 | Fri 08 Jan, 18:56 |
| p-lucy | need small_changes, budget_usd 1300, decider self | m-lucy-2 | Tue 19 Jan, 16:30 |
| p-mesob | need small_changes, budget_usd 1500, decider self | m-mesob-2 | Thu 07 Jan, 23:38 |
| p-nile | need small_changes, budget_usd 1200, decider self | m-nile-2 | Tue 05 Jan, 23:10 |
| p-omo | need old_backlog, budget_usd 200, decider self | m-omo-2 | Wed 13 Jan, 16:46 |
| p-tena | need support_load, budget_usd 4000, decider other | m-tena-2 | Fri 08 Jan, 04:35 |
| p-tikur | need support_load, budget_usd 900, decider self | m-tikur-3 | Thu 21 Jan, 13:00 |
