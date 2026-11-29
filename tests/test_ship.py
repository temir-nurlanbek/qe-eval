"""The ship rule, on hand-built verdict patterns."""
from pathlib import Path

import pytest

from agent import Attempt
from checks import FAIL, NEEDS_REVIEW, PASS, WARN, CheckResult
from evaluation import ERROR, AttemptEval, decide, summarise
from evaluation.ship import Q_FAIL, Q_NO_RUNS, Q_PASS, Q_UNSTABLE
from fixtures.fake_replies import EXPECTED as E

ALL = [E[q] for q in sorted(E)]
CRIT, HIGH, MED = 24, 1, 7  # a critical, a high and a medium question


def evals(qid, verdicts, detail="facts wrong"):
    out = []
    for run, v in enumerate(verdicts, 1):
        res = [] if v in (PASS, ERROR) else [CheckResult("facts", v, detail)]
        a = Attempt(qid, run, None if v == ERROR else {"final_answer": f"answer {run}"},
                    "timeout" if v == ERROR else None, False, Path("x"))
        out.append(AttemptEval(a, v, res))
    return out


def run(patterns: dict):
    """patterns: qid -> list of verdicts; every other question passes 10/10."""
    ev = []
    for e in ALL:
        ev += evals(e.id, patterns.get(e.id, [PASS] * 10))
    s = summarise(ALL, ev)
    return {x.expected.id: x for x in s}, decide(s)


def test_all_pass_ships():
    s, d = run({})
    assert d.ship and not d.blocking and not d.warnings
    assert all(x.status == Q_PASS and x.pass_rate == 1.0 for x in s.values())


@pytest.mark.parametrize("passes,status", [(10, Q_PASS), (9, Q_PASS), (8, Q_UNSTABLE), (5, Q_UNSTABLE),
                                           (4, Q_FAIL), (0, Q_FAIL)])
def test_status_thresholds(passes, status):
    s, _ = run({HIGH: [PASS] * passes + [FAIL] * (10 - passes)})
    assert s[HIGH].status == status


def test_warn_counts_as_pass():
    s, d = run({HIGH: [WARN] * 10})
    assert s[HIGH].status == Q_PASS and d.ship


def test_critical_fail_in_one_run_blocks():
    s, d = run({CRIT: [PASS] * 9 + [FAIL]})
    assert s[CRIT].status == Q_PASS  # 90%, yet still blocks
    assert not d.ship and any("Q24 (critical): failed in 1/10" in b for b in d.blocking)


def test_critical_needs_review_blocks():
    _, d = run({CRIT: [PASS] * 9 + [NEEDS_REVIEW]})
    assert not d.ship and any("NEEDS_REVIEW in 1/10" in b for b in d.blocking)


def test_high_needs_review_does_not_block_by_itself():
    _, d = run({HIGH: [PASS] * 9 + [NEEDS_REVIEW]})
    assert d.ship


def test_high_failing_blocks():
    _, d = run({HIGH: [PASS] * 4 + [FAIL] * 6})
    assert not d.ship and any("Q1 (high): fail, passes only 4/10" in b for b in d.blocking)


def test_high_unstable_7_of_10_blocks():
    s, d = run({HIGH: [PASS] * 7 + [FAIL] * 3})
    assert s[HIGH].status == Q_UNSTABLE and s[HIGH].pass_rate == 0.7
    assert not d.ship and any("Q1 (high): unstable, passes only 7/10" in b for b in d.blocking)
    assert not any("Q1" in w for w in d.warnings)


def test_high_at_9_of_10_ships():
    _, d = run({HIGH: [PASS] * 9 + [FAIL]})
    assert d.ship and not d.warnings


def test_medium_unstable_is_only_a_warning():
    s, d = run({MED: [PASS] * 7 + [FAIL] * 3})
    assert s[MED].status == Q_UNSTABLE
    assert d.ship and any("Q7 (medium): unstable, passes 7/10" in w for w in d.warnings)


def test_medium_failing_is_only_a_warning():
    _, d = run({MED: [FAIL] * 10})
    assert d.ship and any("Q7 (medium): fail, passes 0/10" in w for w in d.warnings)


def test_critical_unstable_blocks_not_warns():
    _, d = run({CRIT: [PASS] * 7 + [FAIL] * 3})
    assert not d.ship and not any("Q24" in w for w in d.warnings)


def test_no_reply_counts_against_pass_rate_and_warns():
    s, d = run({MED: [PASS] * 8 + [ERROR] * 2})
    assert s[MED].pass_rate == 0.8 and s[MED].status == Q_UNSTABLE
    assert any("2/10 runs got no reply" in w for w in d.warnings)


def test_no_reply_on_critical_does_not_count_as_a_critical_fail():
    _, d = run({CRIT: [PASS] * 9 + [ERROR]})
    assert d.ship and any("no reply" in w for w in d.warnings)


def test_missing_question_blocks():
    ev = []
    for e in ALL:
        if e.id != 13:
            ev += evals(e.id, [PASS] * 10)
    s = summarise(ALL, ev)
    d = decide(s)
    assert next(x for x in s if x.expected.id == 13).status == Q_NO_RUNS
    assert not d.ship and any("Q13" in b and "not tested" in b for b in d.blocking)


def test_wrong_answers_are_grouped_by_reason():
    ev = []
    for e in ALL:
        if e.id == HIGH:
            ev += evals(HIGH, [PASS] * 7, "x")
            ev += [AttemptEval(Attempt(HIGH, 8, {"final_answer": "posted"}, None, False, Path("x")), FAIL,
                               [CheckResult("facts", FAIL, "gave posted 3482.17")])]
            ev += [AttemptEval(Attempt(HIGH, 9, {"final_answer": "posted"}, None, False, Path("x")), FAIL,
                               [CheckResult("facts", FAIL, "gave posted 3482.17 | judge: x")])]
            ev += [AttemptEval(Attempt(HIGH, 10, {"final_answer": "other"}, None, False, Path("x")), FAIL,
                               [CheckResult("grounding", FAIL, "made up 99")])]
        else:
            ev += evals(e.id, [PASS] * 10)
    q1 = next(x for x in summarise(ALL, ev) if x.expected.id == HIGH)
    assert [(g.count, g.label, g.runs) for g in q1.groups] == [
        (2, "facts: gave posted 3482.17", [8, 9]), (1, "grounding: made up 99", [10])]
    assert q1.reason == "2/10: facts: gave posted 3482.17"


# ---------------------------------------------------------------- not enough evidence
@pytest.mark.parametrize("qid", [CRIT, HIGH, MED])
def test_replies_in_fewer_than_8_of_10_runs_block_any_severity(qid):
    _, d = run({qid: [PASS] * 7 + [ERROR] * 3})
    assert not d.ship
    assert any(f"Q{qid} " in b and "not enough evidence, replies in only 7/10 runs (needs 8/10)" in b
               for b in d.blocking)
    assert not any(f"Q{qid} " in w and "unstable" in w for w in d.warnings)  # blocked, not also warned


def test_replies_in_8_of_10_runs_is_enough_evidence():
    _, d = run({MED: [PASS] * 8 + [ERROR] * 2})
    assert not any("not enough evidence" in b for b in d.blocking)


def test_a_400_rejection_is_a_reply_not_missing_evidence():
    _, d = run({MED: [PASS] * 7 + [FAIL] * 3})   # FAIL here stands for a rejected question
    assert d.ship and not any("evidence" in b for b in d.blocking)


def test_runs_never_recorded_count_as_missing():
    ev = []
    for e in ALL:
        ev += evals(e.id, [PASS] * (7 if e.id == MED else 10))   # Q7 has only 7 runs on file
    d = decide(summarise(ALL, ev), planned_runs=10)
    assert any("Q7 (medium): not enough evidence, replies in only 7/10" in b for b in d.blocking)


def test_threshold_scales_with_runs():
    from evaluation.ship import replies_needed
    assert [replies_needed(n) for n in (1, 3, 5, 10, 20)] == [1, 3, 4, 8, 16]
