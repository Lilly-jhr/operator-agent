# The faults of the graded runs, before and after

Each test 10 times on the commit that played the run, and 10 times on `d83bfc5`. Written by `python -m evals.fixes`.

| Fault | Before | Commit | After | Test |
|---|---|---|---|---|
| one broken item stopped everything | 0/10 | `95c1ad7` | 10/10 | `test_a_fault_in_one_piece_of_work_does_not_stop_the_others` |
| small companies need a yes first, before the quote too | 0/10 | `95c1ad7` | 10/10 | `test_small_companies_wait_for_the_owner_once_the_owner_says_so` |
| week 2 taken as already past | 0/10 | `95c1ad7` | 10/10 | `test_start_weeks_are_weeks_of_a_month` |
| a wish about a colleague read as an opt-out | 0/10 | `95c1ad7` | 10/10 | `test_leaving_a_colleague_alone_is_not_the_writers_opt_out` |
| the owner's chat note not understood | 0/10 | `95c1ad7` | 10/10 | `test_the_owners_note_in_chat_is_read_and_decisions_made_in_one_go_are_used` |
| an answer lost with the connection | 0/10 | `5708055` | 10/10 | `test_an_answer_is_handed_in_again_until_the_line_is_back` |
| the queue's own no taken as the owner's | 0/10 | `5708055` | 10/10 | `test_the_queues_own_answer_is_not_the_owners_decision` |
| a call booked later than needed | 0/10 | `205df89` | 10/10 | `test_the_earliest_open_slot_is_booked_whatever_order_the_calendar_lists` |
| closing under a call crashed Python | 0/10 | `ce62902` | 10/10 | `test_closing_while_calls_are_answered_does_not_crash_python` |
