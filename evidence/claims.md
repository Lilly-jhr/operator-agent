# Every product claim, checked in its file

Written by [scripts/evidence.py](../scripts/evidence.py) from the recorded files. Do not edit.

`scripts/docs.py --evidence` opens each file at the commit the claim names and looks for the quoted words. Raw file: [claims.json](../evals/results/claims.json).

| Product | We say | File | Words we look for | Found |
|---|---|---|---|---|
| delivery-harness | The checks that test each build are kept where the coding agent cannot read them. | [DESIGN.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/DESIGN.md) | Checks and how the builder is kept from them | line 72 |
| delivery-harness | In its third simulated client run, it handled all 312 requests exactly once. | [CLAIMS.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/CLAIMS.md) | exactly-once 312/312, availability 312/312 | line 139 |
| delivery-harness | In its latest simulated client run, 38 of 42 graded cases came out right. The first run got 7 of 42. | [CLAIMS.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/CLAIMS.md) | Outcomes 38 of 42 | line 161 |
| delivery-harness | In that same simulated run, a change order took about 30 minutes from order to finish. | [RESULTS.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/RESULTS.md) | 1775.3 | line 111 |
| delivery-harness | Each release of our simulated client's app is tied to a commit you can open. | [RELEASES.md](https://github.com/Lilly-jhr/vdh-harness/blob/989f925dfc46a288657c41a1b5bd1cc1131abbc5/RELEASES.md) | Provenance of each release commit | line 41 |
| backlog-review | You can read a sample review, done on our own harness's known gaps. | [backlog-review-sample.md](https://github.com/Lilly-jhr/operator-agent/blob/main/evidence/backlog-review-sample.md) | Ready to hand over | line 8 |

6 of 6 found.
