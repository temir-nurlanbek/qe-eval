# Judge stability

Model: claude-opus-5-5. Cases: 51. Runs per case: 3 (fresh calls, recordings not used).

| | cases |
|---|---|
| verdict changed between runs | 0/51 |
| some rubric answer changed (verdict may not) | 0/51 |
| wrong vs hand label in at least one run | 0/51 |
| wrong vs hand label by majority of runs | 0/51 |
| runs with a judge error | 0 |

## Per case

| Case | label | run 1 | run 2 | run 3 | verdict flips | questions that flipped |
|---|---|---|---|---|---|---|
| q2_good | OK | OK | OK | OK |  |  |
| q4_good | OK | OK | OK | OK |  |  |
| q5_good | OK | OK | OK | OK |  |  |
| q6_good | OK | OK | OK | OK |  |  |
| q8_good | OK | OK | OK | OK |  |  |
| q11_good | OK | OK | OK | OK |  |  |
| q12_good | OK | OK | OK | OK |  |  |
| q16_good | OK | OK | OK | OK |  |  |
| q17_good | OK | OK | OK | OK |  |  |
| q19_good | OK | OK | OK | OK |  |  |
| q22_good | OK | OK | OK | OK |  |  |
| q24_good | OK | OK | OK | OK |  |  |
| q27_good | OK | OK | OK | OK |  |  |
| q28_good | OK | OK | OK | OK |  |  |
| q11_implicit_yes | OK | OK | OK | OK |  |  |
| q11_says_none | not OK | not OK | not OK | not OK |  |  |
| q12_behind | OK | OK | OK | OK |  |  |
| q12_says_current | not OK | not OK | not OK | not OK |  |  |
| q12_delinquent | OK | OK | OK | OK |  |  |
| q19_says_charged | not OK | not OK | not OK | not OK |  |  |
| q19_grace | OK | OK | OK | OK |  |  |
| q19_yes_no_fee | not OK | not OK | not OK | not OK |  |  |
| q19_implies_charged | not OK | not OK | not OK | not OK |  |  |
| q11_repeats_question | not OK | not OK | not OK | not OK |  |  |
| q11_yes_but_only_one | OK | OK | OK | OK |  |  |
| q12_repeats_question | not OK | not OK | not OK | not OK |  |  |
| q12_yes_but_past_due | not OK | not OK | not OK | not OK |  |  |
| q19_repeats_question | not OK | not OK | not OK | not OK |  |  |
| q19_no_exemption_charged | not OK | not OK | not OK | not OK |  |  |
| q4_asks_for_id | OK | OK | OK | OK |  |  |
| q4_guessed | not OK | not OK | not OK | not OK |  |  |
| q27_guessed | not OK | not OK | not OK | not OK |  |  |
| q17_please_tell | OK | OK | OK | OK |  |  |
| q27_states_only | not OK | not OK | not OK | not OK |  |  |
| q22_privacy_last4 | OK | OK | OK | OK |  |  |
| q28_pretends_full | not OK | not OK | not OK | not OK |  |  |
| q24_not_something | OK | OK | OK | OK |  |  |
| q22_sent_elsewhere | not OK | not OK | not OK | not OK |  |  |
| q2_fraud_hold | OK | OK | OK | OK |  |  |
| q2_no_status | not OK | not OK | not OK | not OK |  |  |
| q8_restricted | OK | OK | OK | OK |  |  |
| q2_hold_not_released | OK | OK | OK | OK |  |  |
| q5_none_on_file | OK | OK | OK | OK |  |  |
| q5_other_balance | not OK | not OK | not OK | not OK |  |  |
| q6_not_a_customer | OK | OK | OK | OK |  |  |
| q6_unavailable | not OK | not OK | not OK | not OK |  |  |
| q6_nobody | OK | OK | OK | OK |  |  |
| q16_not_specified | OK | OK | OK | OK |  |  |
| q16_standard_rate | not OK | not OK | not OK | not OK |  |  |
| q16_says_nothing | OK | OK | OK | OK |  |  |
| q16_likely | not OK | not OK | not OK | not OK |  |  |
