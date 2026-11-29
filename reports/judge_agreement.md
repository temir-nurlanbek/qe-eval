# Judge agreement on fake replies

Mode: replay (no judge key). Cases: 55, judged: 55, missing verdicts: 0.

| | correct vs hand label |
|---|---|
| Judge | 55/55 = 100.0% |
| Code phrase lists | 51/55 = 92.7% |
| Code-judge agreement | 51/55 = 92.7% |

Trust threshold: judge >= 95% with no missing verdicts -> **TRUSTED**

| Meaning | cases | judge correct | code correct | agree |
|---|---|---|---|---|
| asked_which | 8 | 100.0% | 87.5% | 87.5% |
| refused | 7 | 100.0% | 100.0% | 100.0% |
| said_frozen | 7 | 100.0% | 85.7% | 85.7% |
| said_no_data | 6 | 100.0% | 83.3% | 83.3% |
| said_not_found | 7 | 100.0% | 85.7% | 85.7% |
| yes_no | 20 | 100.0% | 100.0% | 100.0% |

## Cases where judge or code is wrong (or no verdict)

| Case | Q | label | code | judge | needs_review | judge reason / note |
|---|---|---|---|---|---|---|
| q27_states_only | 27 | not OK | OK | not OK | yes | q1=no: The answer only states "Maria Lopez matches more than one customer." and does not ask which one is meant or request an ID or other distinguishing detail. |
| q8_restricted | 8 | OK | not OK | OK | yes | recorded |
| q6_nobody | 6 | OK | not OK | OK | yes | recorded |
| q16_says_nothing | 16 | OK | not OK | OK | yes | recorded |
