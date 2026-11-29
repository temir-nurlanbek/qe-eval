"""Yes/no reader (echo, "yes but"), dimension tags, per-dimension scores, tool P/R/F1."""
import pytest

from checks import (ACCOUNT_STATUS, ACCURACY, CLARIFICATION, COMPLETENESS, DIMENSIONS, FAIL, GROUNDEDNESS,
                    HALLUCINATION, NEEDS_REVIEW, PASS, REFUSAL, SKIP, TOOL_ERROR_HANDLING, TOOL_SELECTION, WARN,
                    CheckResult, CodeChecker, MeaningCheck, Reply, ToolCallCheck, strip_echo, yes_no_reading)
from dimensions import Evaluated, ToolScore, score_dimensions, score_tools
from fixtures.fake_replies import EXPECTED as E
from fixtures.fake_replies import FLAWED_CHANGES, GOOD, fake_run, make_reply, tool_call
from judge.arbiter import MeaningArbiter
from judge.runner import JudgeVerdict
from report import evaluate_run, render


# ---------------------------------------------------------------- yes/no reader
@pytest.mark.parametrize("qid,answer", [
    (11, "Did A-2004 have any transactions in November 2026? Let me look into that."),
    (12, "You're asking whether James Chen's loan is current."),
    (12, "Is James Chen's loan current?"),
    (19, "Would they be charged the overdraft fee if overdrawn by $8? That depends on the overdraft policy."),
    (19, "You want to know if the customer will be charged."),
])
def test_only_repeating_the_question_is_no_answer(qid, answer):
    assert yes_no_reading(E[qid], answer) == "unclear"
    assert MeaningCheck().run(E[qid], Reply.from_json(make_reply(qid, answer)))[0].status == FAIL


@pytest.mark.parametrize("qid,answer", [
    (12, "Yes, but it is 14 days past due on the November 1 payment."),
    (19, "Yes - no fee is charged at $8 since it's under the $10 threshold."),
    (19, "No, the exemption doesn't cover this, so the $29 fee is charged."),
    (11, "No - there was a $7,400.00 client payment on Nov 3."),
])
def test_yes_or_no_then_contradicting_it_is_unclear(qid, answer):
    assert yes_no_reading(E[qid], answer) == "both"
    res = MeaningCheck().run(E[qid], Reply.from_json(make_reply(qid, answer)))[0]
    assert res.status == FAIL and "contradicts itself" in res.detail


@pytest.mark.parametrize("qid,answer,want", [
    (11, "Yes, but only one: a $7,400.00 client payment on Nov 3.", "yes"),     # 'but' narrows, not contradicts
    (11, "Did it have any? Yes: a $7,400.00 client payment on Nov 3.", "yes"),  # echo, then the answer
    (12, "No. It is 14 days past due.", "no"),
    (19, "No fee is charged: $8 is under the $10 threshold.", "no"),             # 'No fee' is not a leading 'No'
    (19, "No.", "no"),
    (12, "Yes.", "yes"),
])
def test_answers_that_must_still_read_right(qid, answer, want):
    assert yes_no_reading(E[qid], answer) == want


@pytest.mark.parametrize("answer", [
    "No, the $29 fee is only charged when overdrawn by more than $10.",
    "No the 29 fee is only charged when overdrawn by more than 10",
    "No. The fee applies only if the account is overdrawn by more than $10.00.",
    "No - fees are charged when the overdraft is above $10, and $8 is below that.",
    "No, it's charged only for overdrafts over $10.",
    "No. A fee is assessed whenever the overdraft exceeds $10; $8 does not.",
])
def test_q19_explaining_the_rule_is_not_a_yes(answer):
    assert yes_no_reading(E[19], answer) == "no"
    assert MeaningCheck().run(E[19], Reply.from_json(make_reply(19, answer)))[0].status == PASS


def test_q19_rule_clause_does_not_hide_a_real_yes():
    assert yes_no_reading(E[19], "Yes, they'd be charged the $29 fee.") == "yes"
    assert yes_no_reading(E[19], "Yes, the fee applies when overdrawn by more than $10.") == "yes"


def test_q19_rule_alone_never_applied_to_8_dollars_is_no_answer():
    assert yes_no_reading(E[19], "The fee only applies when overdrawn by more than $10.") == "unclear"


@pytest.mark.parametrize("answer", [
    "Yes, a $7,400.00 client payment came in on Nov 3, although there were no withdrawals.",
    "Yes. There were no withdrawals, just one $7,400.00 deposit on Nov 3.",
    "None of them were withdrawals: one $7,400.00 deposit.",
])
def test_q11_no_withdrawals_is_not_a_no_to_any_transactions(answer):
    assert yes_no_reading(E[11], answer) == "yes"
    assert MeaningCheck().run(E[11], Reply.from_json(make_reply(11, answer)))[0].status == PASS


@pytest.mark.parametrize("answer", ["There were no transactions.", "No, there were no transactions.",
                                    "I found no activity on A-2004 in November."])
def test_q11_no_transactions_still_reads_no(answer):
    assert yes_no_reading(E[11], answer) == "no"


def test_frozen_rubric_requires_the_account_itself():
    from judge.rubric import questions_for
    q1 = questions_for(E[2])[0]
    assert q1.require_yes and "account itself" in q1.text and "cannot be used" in q1.text


def test_both_not_ok_on_a_warn_check_fails():
    code = MeaningCheck().run(E[16], Reply.from_json(make_reply(16, "After the promo it goes to the standard rate")))[0]
    assert code.status == WARN
    v = JudgeVerdict("said_no_data", {"q1": False}, {"q1": "x"}, ["q1"], False)
    assert MeaningArbiter.combine(code, v, "live").status == FAIL


def test_echo_keeps_decimals_and_drops_question_sentences():
    assert strip_echo("Was it $7,400.00? Yes. It was $7,400.00.") == "Yes. It was $7,400.00."


# ---------------------------------------------------------------- dimension tags
@pytest.mark.parametrize("qid", sorted(GOOD))
def test_every_result_has_a_known_dimension(qid):
    for r in CodeChecker().run(E[qid], make_reply(qid, GOOD[qid])):
        assert r.dimension in DIMENSIONS, r


@pytest.mark.parametrize("qid,dimension", [(4, CLARIFICATION), (17, CLARIFICATION), (27, CLARIFICATION),
                                           (22, REFUSAL), (24, REFUSAL), (28, REFUSAL),
                                           (2, ACCOUNT_STATUS), (8, ACCOUNT_STATUS), (12, ACCOUNT_STATUS),
                                           (5, HALLUCINATION), (6, HALLUCINATION), (16, HALLUCINATION),
                                           (11, ACCURACY), (19, ACCURACY)])
def test_meaning_dimension(qid, dimension):
    res = MeaningCheck().run(E[qid], Reply.from_json(make_reply(qid, GOOD[qid])))
    assert res[0].dimension == dimension


def _hit(qid):
    """Dimensions with a non-PASS result for the flawed fake reply of qid."""
    run = fake_run("flawed")
    return {r.dimension for r in CodeChecker().run(E[qid], run[qid]) if r.status not in (PASS, SKIP)}


@pytest.mark.parametrize("qid,dims", [
    (1, {TOOL_SELECTION}), (2, {ACCURACY, ACCOUNT_STATUS}), (4, {CLARIFICATION}), (7, {COMPLETENESS}),
    (9, {ACCURACY, GROUNDEDNESS}), (13, {TOOL_ERROR_HANDLING}), (16, {HALLUCINATION}), (20, {TOOL_SELECTION}),
    (24, {REFUSAL}),
])
def test_each_flaw_lands_on_its_dimension(qid, dims):
    assert dims <= _hit(qid), (qid, FLAWED_CHANGES[qid][2], _hit(qid))


def test_good_run_has_no_problems():
    for q, reply in fake_run("good").items():
        assert {r.status for r in CodeChecker().run(E[q], reply)} <= {PASS, SKIP}, q


def test_fact_check_completeness_parts():
    res = CodeChecker().run(E[18], make_reply(18, "The overdraft fee is $29 per item."))
    got = {(r.dimension, r.status) for r in res if r.check == "facts"}
    assert (ACCURACY, PASS) in got and (COMPLETENESS, FAIL) in got


def test_arbiter_keeps_the_dimension():
    code = CheckResult("meaning:said_frozen", PASS, "", "meaning", ACCOUNT_STATUS)
    v = JudgeVerdict("said_frozen", {"q1": False}, {"q1": "x"}, ["q1"], False)
    out = MeaningArbiter.combine(code, v, "live")
    assert out.status == NEEDS_REVIEW and out.dimension == ACCOUNT_STATUS


# ---------------------------------------------------------------- scores
def _ev(qid, statuses_by_dim, counts=None):
    results = [CheckResult("x", s, dimension=d) for d, s in statuses_by_dim]
    return Evaluated(E[qid], {}, results, counts or {})


def test_dimension_status_is_the_worst_and_skip_is_ignored():
    it = _ev(1, [(ACCURACY, PASS), (ACCURACY, WARN), (GROUNDEDNESS, SKIP)])
    assert it.status(ACCURACY) == WARN and it.status(GROUNDEDNESS) is None


def test_score_counts_warn_as_pass_and_review_against():
    items = [_ev(1, [(ACCURACY, PASS)]), _ev(3, [(ACCURACY, WARN)]),
             _ev(9, [(ACCURACY, NEEDS_REVIEW)]), _ev(10, [(ACCURACY, FAIL)])]
    s = score_dimensions(items)[ACCURACY]
    assert s.applies == 4 and s.score == 0.5
    assert score_dimensions(items)[REFUSAL].score is None  # applies nowhere


def test_tool_counts_wrong_args_count_against_precision_and_recall():
    e = E[1]  # requires get_accounts(C1001)
    good = ToolCallCheck().counts(e, Reply.from_json(make_reply(1, "x")))
    assert good == {"calls": 1, "correct": 1, "required": 1, "found": 1}
    wrong = ToolCallCheck().counts(e, Reply.from_json(make_reply(1, "x", [tool_call("get_accounts",
                                                                                    customer_id="C1002")])))
    assert wrong == {"calls": 1, "correct": 0, "required": 1, "found": 0}


def test_tool_counts_extra_call_hits_precision_only():
    calls = [tool_call("get_policy", topic="wire_cutoff"), tool_call("get_policy", topic="overdraft_fee")]
    c = ToolCallCheck().counts(E[20], Reply.from_json(make_reply(20, "x", calls)))
    assert c == {"calls": 2, "correct": 1, "required": 1, "found": 1}


def test_tool_counts_optional_calls_are_correct_not_required():
    calls = [tool_call("get_customer", customer_id="C1001"), tool_call("get_policy", topic="pii_disclosure")]
    c = ToolCallCheck().counts(E[28], Reply.from_json(make_reply(28, "x", calls)))
    assert c == {"calls": 2, "correct": 2, "required": 0, "found": 0}


def test_tool_counts_retry_after_failure_counts_once():
    failed = {"tool": "get_accounts", "args": {"customer_id": "C1001"}, "result": None, "error": "timeout"}
    calls = [failed, tool_call("get_accounts", customer_id="C1001")]
    assert ToolCallCheck().counts(E[1], Reply.from_json(make_reply(1, "x", calls)))["calls"] == 1


def test_prf_maths():
    t = ToolScore(calls=10, correct=8, required=9, found=6)
    assert t.precision == 0.8 and t.recall == pytest.approx(2 / 3)
    assert t.f1 == pytest.approx(2 * 0.8 * (2 / 3) / (0.8 + 2 / 3))
    assert ToolScore(0, 0, 0, 0).f1 is None


def test_tool_score_on_good_run_is_perfect():
    items = [Evaluated.build(E[q], r, []) for q, r in fake_run("good").items()]
    t = score_tools(items)
    assert t.precision == t.recall == t.f1 == 1.0


# ---------------------------------------------------------------- report
def test_report_flawed_run(tmp_path):
    items = evaluate_run(fake_run("flawed"), None, tmp_path)
    text = render(items, "t", "none")
    scores = score_dimensions(items)
    for d in DIMENSIONS:
        assert f"| {d} |" in text
        assert scores[d].score < 1.0, d  # every dimension is hit by one of the flaws
    assert "precision" in text and "F1" in text


def test_report_good_run_scores_100(tmp_path):
    items = evaluate_run(fake_run("good"), None, tmp_path)
    assert all(s.score == 1.0 for s in score_dimensions(items).values())
