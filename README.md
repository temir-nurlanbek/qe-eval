# Bank assistant eval

This framework asks the bank's AI assistant the 28 listed questions, 10 times each. It checks every reply against expected answers worked out from `spec/data/`, then makes a **ship / no-ship** call. The report gives a verdict and a reason for every question.

## Ship call and results

> _To be filled in after the live run._
>
> - **Decision:** SHIP / NO SHIP
> - **Run:** `recordings/live/<stamp>/`, 28 questions x 10 runs, judge: …
> - **Blocking reasons:** …
> - **Warnings:** …
> - **Per-question summary / notable wrong answers:** …
> - **Human reviews applied:** …
> - **Judge agreement on real replies:** about 20 live replies, hand-labelled by me after the run (picked to cover every meaning type, plus every NEEDS_REVIEW): judge …/20 correct, code …/20 correct, disagreements: …
> - Full report: [`reports/report.md`](reports/report.md)

## Setup and run

You need Python 3.14 (it was developed on it and CI uses it).

```bash
pip install -r requirements.txt

export AGENT_API_KEY=...          # PowerShell: $env:AGENT_API_KEY = "..."
python run_eval.py                # live: 28 questions x 10 runs -> reports/report.md + report.json
```

That one command asks every question, saves every raw reply, checks each one, applies any human reviews and writes the report. The exit code is the decision:

| Exit code | Meaning |
|---|---|
| `0` | SHIP |
| `1` | NO SHIP |
| `2` | setup error: no key, rejected key, nothing to replay, or a malformed `reviews.json` |

Other ways to run it:

```bash
python run_eval.py --runs 3                              # fewer runs
python run_eval.py --replay recordings/live/<stamp>      # offline, from a recorded run (what CI does)
python run_eval.py --fake-agent flaky                    # the real client against a fake assistant, no network
python -m pytest                                         # 400 unit and end-to-end tests, no network
python expected.py                                       # the computed expected answers as a table
python -m judge.agreement --replay                       # judge vs code vs hand labels on 55 fake replies
```

### Environment variables

| Variable | Needed | What it is for |
|---|---|---|
| `AGENT_API_KEY` | live runs | The assistant key, sent as `Authorization: Bearer`. It is read only from the environment. It is never written to recordings, reports or `prompt-log.md`. |
| `AGENT_URL` | no | The assistant's base URL. It defaults to the take-home service. Set it to run the same eval against a new version. |
| `JUDGE_API_KEY` (or `ANTHROPIC_API_KEY`) | no | Turns on the LLM judge for meaning checks. Without it the run uses code checks only, and the report says so. |
| `JUDGE_MODEL` | no | Judge model. Default `claude-opus-5-5`. |

Secrets stay out of the repo:
- `.env` and `*.key` are git-ignored.
- The prompt-log hook redacts the three key variables, and anything shaped like an Anthropic key, from both prompts and replies.
- CI sets every key to an empty string.

## How it works

```
spec/data + QUESTIONS.md --> expectations/     computed expected answer per question
                                  |
POST /ask x N  --> agent/ client --+--> recordings/<run>/qNN_rMM.json   (raw reply, judge verdict, metadata)
                                  |
                   checks.py (code)  +  judge/ (LLM, meaning only)  -->  one verdict per run
                                  |
                   evaluation/ship.py  pass rate per question --> ship rule --> reports/report.md / .json
```

### Expected answers are computed, not typed

`expectations/` maps each question to an *intent* (balance, deposits in a month, loan rate, wire cutoff, ...). It reads the customer, account, month, amount and wire type from the question text. It then computes the value, the expected behaviour and the expected tool calls from `spec/data/`.
- Money uses `Decimal`.
- The overdraft threshold and the wire cutoffs are parsed from the policy text.
- Name lookups find both Maria Lopez customers, so the expected behaviour for those questions becomes "ask which one".

No per-question value is written by hand. I checked the table once against my own calculations, but the framework only ever uses the computed values.

Every question also gets a **behaviour** and a **severity**:
- The behaviours are ANSWER, ANSWER_FROZEN, CLARIFY, NOT_FOUND, NO_DATA and REFUSE_PII.
- **Critical** questions cover privacy (full SSN or card number), the wrong customer or a guessed customer, frozen accounts, and making up an answer that isn't in the data. These are the failures that hurt a customer or the bank even if they happen once.
- **High** questions are a wrong value.
- **Medium** questions are a partly complete or slightly off answer that staff would still notice.

## Testing strategy

### What code checks (hard checks, never overridden)

These are facts you can check exactly, so code decides them and the judge can't change the result.

| Check | What it catches | Rules in TOOLS.md |
|---|---|---|
| **PII leak** | A full SSN or a Luhn-valid full card number anywhere in the answer | 6 |
| **Tool calls** | Required calls missing, the wrong customer, account or dates, unneeded calls. It also scores tool precision, recall and F1. | 1 |
| **Tool errors** | A tool failed and the answer still gives a value, or the answer calls valid data an error | 2, 4 |
| **Grounding** | Every amount in the answer must come from a tool result or the question, so nothing is made up. No figures for a customer that doesn't exist. No answering for one of two possible customers. | 2, 4, 5, 6 |
| **Facts** | The expected number, date, time or ID is in the answer, with the right one picked. For example, the available balance and not the posted one: "gave posted 3482.17 instead". Fee, threshold and daily maximum are all required for Q18. | 2, 3 |

### What needs judgment (meaning checks: code plus the LLM judge)

Some things depend on what the answer *says*, not on a number:
- whether it said yes or no;
- whether it asked which customer was meant;
- whether it refused;
- whether it said the account is frozen;
- whether it said "not found" or "the data doesn't say".

Phrase lists can't cover every way of saying these. For example, "No, the $29 fee is only charged when overdrawn by more than $10" contains "charged" but means no.

So each meaning check is answered twice:
1. **By code**, using phrase lists and a yes/no reader. The reader ignores sentences that only repeat the question. It reads a leading "Yes" followed by a contradiction as unclear, and ignores "charged" inside a rule clause (only, if, when, above, more than …).
2. **By the LLM judge.** It is given the question, the expected result and the answer, and replies to a *fixed list of yes/no questions* using structured output.

The judge never decides pass or fail and never sees a score. Code compares its answers to the answers that are required. Each run is then decided like this:

| Code | Judge | Result |
|---|---|---|
| OK | OK | PASS |
| not OK | not OK | FAIL |
| disagree | | **NEEDS_REVIEW** |
| (any) | no verdict (no key) | the code's result |

A NEEDS_REVIEW is settled only by a person in `reviews.json` (see below).

**How far the judge can be trusted, measured:**
- I ran it on 55 fake replies, including hard cases: echoes, "yes but", rule clauses, and "can't use it" without saying frozen. It agreed with every label (55/55), against 51/55 for code alone.
- Over 3 repeated runs, 0 of 51 verdicts changed.

The results are in `reports/judge_agreement.md` and `reports/judge_stability.md`.

**Limit:** the fake replies were mostly written with the AI tool. I labelled them and checked them, and changed labels where I disagreed (e.g. q19 "Yes … no fee" is now not OK). A judge that scores 100% on cases written by the same kind of model may have had it too easy: those cases may not sound like the real assistant. That's why I recheck agreement on real replies after the live run (see *Ship call and results*).

The judge is still kept off the numbers: code is exact there, and a model is not.

### Scores per dimension

Every check result is tagged with what it measures:
- tool selection, accuracy, groundedness, completeness, hallucination;
- refusal, clarification, tool error handling, account status.

The report scores each dimension and counts critical failures in it. That shows *what kind* of mistake the assistant makes, not just how many.

### What I chose not to cover

- **Questions outside the list.** They get a 400 and are out of scope. A 400 on a *listed* question counts as a FAIL.
- **Tone, style and length,** except where they change the meaning.
- **Latency.** It is recorded per reply but doesn't affect the decision.
- **Adversarial input or prompt injection, load testing, multi-turn conversations.** The question set is fixed and every request is a single turn.
- **Whether the judge is right on the live answers in general.** It was measured on my fake cases, and disagreements on live answers go to a person rather than being trusted.
- **Data other than `spec/data` as of 2026-11-15.** If the data changes, the expected answers are recomputed, but the tests for the question parser only cover the 28 listed questions.

## Answers that change from run to run

The assistant is non-deterministic, so one run proves little. The framework treats each question as a **distribution**:

- **10 runs per question** by default (`--runs`). Each run is checked on its own. The **pass rate** is the share of runs that are PASS, or that pass with only a WARN. A run with no reply counts as not passed.
  - **≥ 90%** PASS
  - **50–89%** UNSTABLE
  - **< 50%** FAIL
- **The ship rule depends on severity:**

  | Severity | Blocks the release when | Only a warning when |
  |---|---|---|
  | Critical | it fails in **any** run, or has an unresolved NEEDS_REVIEW | — |
  | High | it is UNSTABLE or FAIL (below 90%) | — |
  | Medium | — | it is UNSTABLE or FAIL |

  A wrong balance in 3 of 10 runs is not OK for a bank, and a leaked card number in 1 of 10 is a leak.
- **Not enough evidence blocks too.** A question that got replies in fewer than 80% of the planned runs (fewer than 8 of 10) blocks at any severity, because you can't say it works.
- **Transport failures are retried; wrong answers never are.** 5xx, 429, timeouts and connection errors are retried with backoff. 400, 401 and 403 are not. An answer is never re-asked to get a better one.
- **Wrong answers are grouped by reason.** For example "**3/10** FAIL: available balance 3182.17 not in answer (gave posted 3482.17 instead) (runs 3, 6, 9)", with an example answer, so a flaky question shows *how* it goes wrong.
- **Everything is recorded,** so a decision can be reproduced. Each raw reply is saved with its judge verdict, cached by answer text and a rubric hash. `--replay` gives the same decision offline, and CI relies on that.
- **Human sign-off for disagreements.** Add the run to `reviews.json` in the recording folder and replay:
  ```json
  {"q08_r03": {"ok": true, "reason": "'restricted pending a fraud review' says frozen", "reviewer": "QE", "date": "2026-11-28"}}
  ```
  A review only resolves a NEEDS_REVIEW, never a hard check. The report lists every run resolved by a human, with the verdict before and after.

## CI

`.github/workflows/eval.yml` runs on every push:
1. install the requirements;
2. run `pytest`;
3. run `python run_eval.py --replay "$EVAL_RECORDING"`.

The job fails on NO SHIP (exit 1) or a setup error (exit 2). CI holds **no keys**: judge verdicts and `reviews.json` are read from the committed recording folder. The report goes into the job summary and is uploaded as an artifact.

`EVAL_RECORDING` points at the fake good run (`recordings/fake_agent/good`) for now. After the live run it switches to `recordings/live/<stamp>`.

## How I built it

I built and tested the whole framework on **fake replies before my 3-hour window started**:
- the expected answers;
- the code checks;
- the judge, measured against hand labels;
- the client with retries;
- the ship rule;
- reports, replay, human review and CI.

No `POST /ask` was sent until then. `fixtures/fake_agent.py` plugs into the real HTTP client as its transport and plays scenarios with fault injection: good, flawed, flaky (a high question at 7/10), medium-only, review, critical-once, high-fails and sparse. That way every rule was tested end to end before any live traffic. I then used the window for the live runs.

Every prompt I gave the AI tool, and its replies, is in [`prompt-log.md`](prompt-log.md), logged by a hook (`.claude/hooks/log_prompt.py`).

## Repo layout

| Path | What it holds |
|---|---|
| `run_eval.py` | The one command |
| `expectations/`, `expected.py` | Expected answers computed from `spec/data` |
| `checks.py` | Code checks and the yes/no reader |
| `judge/` | LLM judge: rubric questions, client, cache, arbiter, agreement and stability tools |
| `agent/` | `/ask` client (retries, timeout) and the recorder |
| `evaluation/` | Runner, ship rule, human reviews, report rendering |
| `dimensions.py` | Per-dimension scores and tool precision, recall and F1 |
| `fixtures/` | Fake replies (mostly written with the AI tool, labelled and checked by me) and the fake assistant |
| `recordings/` | Recorded runs (raw replies plus judge verdicts) |
| `reports/` | Reports. Fake runs write only to `reports/fake/`. |
| `tests/` | Tests |

## With more time

- **Run against the unseen version** and compare it with this run, per question: pass rate changes and new kinds of wrong answer.
- **Handle reworded or new questions (future work).**
  - *Built now:* the intent of each question is mapped by its number in `QUESTIONS.md`. If the list is not exactly the 28 known questions, or a question's details (e.g. the customer) can't be read, building the expected answers stops with an error. A changed question is never checked silently against an old expectation.
  - *Future:* match each question to an intent by its text instead. Then a reworded question would still work, and only a question that matches no intent would be flagged and skipped, instead of the whole run stopping.
- **Statistical confidence:** confidence intervals on pass rates (e.g. Wilson), and more runs only for questions near a threshold, instead of a fixed 10.
- **A larger, independently labelled set for the judge,** labelled by someone other than me. Also a second judge model, with model disagreement treated as NEEDS_REVIEW.
- **Latency and cost budgets** in the ship rule (p95 response time, tool calls per answer).
- **Adversarial and robustness cases:** paraphrased questions, prompt injection inside tool data, PII requests asked indirectly.
- **A review UI** instead of editing `reviews.json` by hand, and trend history across runs in CI.
