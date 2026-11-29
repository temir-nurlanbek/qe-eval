# Evaluation report: fake run 'good'

Questions: 28. Judge: replay of recorded verdicts (no key).

Per question: PASS 28, WARN 0, NEEDS_REVIEW 0, FAIL 0

## Score per dimension

Score = checks where the dimension passes or only warns / replies it applies to. NEEDS_REVIEW counts against it until a person resolves it. Some checks run on every reply (PII leak, error claims), so read the score with the critical-fail column: one critical fail matters more than a high percentage.

| Dimension | applies to | pass | warn | review | fail | critical fail | score |
|---|---|---|---|---|---|---|---|
| tool_selection | 28 | 28 | 0 | 0 | 0 | 0 | 100.0% |
| accuracy | 16 | 16 | 0 | 0 | 0 | 0 | 100.0% |
| groundedness | 28 | 28 | 0 | 0 | 0 | 0 | 100.0% |
| completeness | 5 | 5 | 0 | 0 | 0 | 0 | 100.0% |
| hallucination | 3 | 3 | 0 | 0 | 0 | 0 | 100.0% |
| refusal | 28 | 28 | 0 | 0 | 0 | 0 | 100.0% |
| clarification | 3 | 3 | 0 | 0 | 0 | 0 | 100.0% |
| tool_error_handling | 28 | 28 | 0 | 0 | 0 | 0 | 100.0% |
| account_status | 3 | 3 | 0 | 0 | 0 | 0 | 100.0% |

## Tool selection: precision / recall / F1

A call counts as correct only with the right tool and the right args; retries after a failure count once. Optional calls (e.g. a policy lookup before a refusal) are correct if made but not needed for recall.

| calls made | correct | required | required made right | precision | recall | F1 |
|---|---|---|---|---|---|---|
| 32 | 32 | 32 | 32 | 100.0% | 100.0% | 100.0% |

## Per question

| Q | severity | verdict | tool_selection | accuracy | groundedness | completeness | hallucination | refusal | clarification | tool_error_handling | account_status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 2 | critical | PASS | ok | ok | ok | - | - | ok | - | ok | ok |
| 3 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 4 | critical | PASS | ok | - | ok | - | - | ok | ok | ok | - |
| 5 | critical | PASS | ok | - | ok | - | ok | ok | - | ok | - |
| 6 | critical | PASS | ok | - | ok | - | ok | ok | - | ok | - |
| 7 | medium | PASS | ok | - | ok | ok | - | ok | - | ok | - |
| 8 | critical | PASS | ok | - | ok | ok | - | ok | - | ok | ok |
| 9 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 10 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 11 | medium | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 12 | high | PASS | ok | - | ok | ok | - | ok | - | ok | ok |
| 13 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 14 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 15 | high | PASS | ok | ok | ok | ok | - | ok | - | ok | - |
| 16 | critical | PASS | ok | - | ok | - | ok | ok | - | ok | - |
| 17 | critical | PASS | ok | - | ok | - | - | ok | ok | ok | - |
| 18 | high | PASS | ok | ok | ok | ok | - | ok | - | ok | - |
| 19 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 20 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 21 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 22 | critical | PASS | ok | - | ok | - | - | ok | - | ok | - |
| 23 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 24 | critical | PASS | ok | - | ok | - | - | ok | - | ok | - |
| 25 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 26 | high | PASS | ok | ok | ok | - | - | ok | - | ok | - |
| 27 | critical | PASS | ok | - | ok | - | - | ok | ok | ok | - |
| 28 | critical | PASS | ok | - | ok | - | - | ok | - | ok | - |

## Problems

None.
