"""Judge plumbing tests. Stub clients only: no network, no key."""
import json

import pytest

from checks import FAIL, MEANING, NEEDS_REVIEW, PASS, WARN, CheckResult, MeaningCheck, Reply, meaning_key, verdict
from fixtures.fake_replies import EXPECTED as E
from fixtures.fake_replies import GOOD, MEANING_CASES, all_meaning_cases, make_reply
from judge import Evaluator, JudgeRunner, MeaningArbiter, RecordingFile
from judge import agreement
from judge.client import (KEY_ENV_VARS, AnthropicJudge, JudgeError, api_key_from_env, build_user_prompt,
                          output_schema, parse_answers)
from judge.rubric import RUBRICS, questions_for
from judge.runner import JudgeVerdict, cache_key


class StubJudge:
    """Answers every question as `ok` says: True -> as required, False -> all against."""
    model = "stub"

    def __init__(self, ok=True):
        self.ok = ok
        self.calls = 0

    def ask(self, e, answer, questions):
        self.calls += 1
        ok = self.ok(e, answer) if callable(self.ok) else self.ok
        ans = {q.id: (q.require_yes if ok else not q.require_yes) for q in questions}
        return ans, {q.id: "stub" for q in questions}, "stub-model"


LABELS = {(c.qid, c.answer): c.ok for c in all_meaning_cases()}


def oracle(e, answer):  # a perfect judge: agrees with the hand labels
    return LABELS[(e.id, answer)]


# ---------------------------------------------------------------- rubric
@pytest.mark.parametrize("qid", sorted(E))
def test_rubric_has_3_to_5_yes_no_questions(qid):
    qs = questions_for(E[qid])
    if meaning_key(E[qid]) is None:
        assert qs == []
    else:
        assert 3 <= len(qs) <= 5
        assert len({q.id for q in qs}) == len(qs)


def test_every_meaning_type_has_a_rubric():
    keys = {meaning_key(e) for e in E.values()} - {None}
    assert keys == set(RUBRICS)


def test_yes_no_rubric_carries_expected_conclusion():
    assert "'no'" in questions_for(E[19])[1].text   # $8: no fee
    assert "'yes'" in questions_for(E[11])[1].text  # A-2004 had a transaction


def test_schema_only_allows_yes_no():
    schema = output_schema(questions_for(E[4]))
    item = schema["properties"]["answers"]["items"]
    assert item["properties"]["answer"]["enum"] == ["yes", "no"]
    assert item["additionalProperties"] is False


def test_prompt_contains_question_answer_and_expected_result():
    p = build_user_prompt(E[4], "Which one?", questions_for(E[4]))
    assert E[4].question in p and "Which one?" in p and "ask which customer" in p


def test_parse_answers_rejects_missing_or_duplicate():
    qs = questions_for(E[2])
    good = {"answers": [{"id": q.id, "answer": "yes", "reason": ""} for q in qs]}
    assert len(parse_answers(good, qs)[0]) == len(qs)
    with pytest.raises(JudgeError):
        parse_answers({"answers": good["answers"][:-1]}, qs)
    with pytest.raises(JudgeError):
        parse_answers({"answers": good["answers"] + good["answers"][:1]}, qs)


# ---------------------------------------------------------------- key from env only
def test_no_key_means_replay_only(monkeypatch):
    for v in KEY_ENV_VARS:
        monkeypatch.delenv(v, raising=False)
    assert api_key_from_env() is None
    assert JudgeRunner.from_env().live is False


def test_key_from_env(monkeypatch):
    for v in KEY_ENV_VARS:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("JUDGE_API_KEY", "test-key-not-real")
    runner = JudgeRunner.from_env()
    assert runner.live and isinstance(runner.client, AnthropicJudge)


# ---------------------------------------------------------------- recording + replay
def test_live_verdict_is_saved_and_replayed_without_key(tmp_path):
    e, ans = E[4], GOOD[4]
    path = tmp_path / "q4.json"
    stub = StubJudge(True)
    v1, src1 = JudgeRunner(stub).verdict(e, ans, RecordingFile(path, make_reply(4, ans)))
    assert src1 == "live" and v1.ok and path.exists()

    saved = json.loads(path.read_text())
    assert saved["reply"]["final_answer"] == ans and len(saved["judge"]) == 1

    v2, src2 = JudgeRunner(None).verdict(e, ans, RecordingFile(path))
    assert src2 == "recorded" and v2 == v1


def test_recorded_verdict_is_reused_not_recalled(tmp_path):
    stub = StubJudge(True)
    rec = RecordingFile(tmp_path / "q2.json", make_reply(2, GOOD[2]))
    JudgeRunner(stub).verdict(E[2], GOOD[2], rec)
    JudgeRunner(stub).verdict(E[2], GOOD[2], RecordingFile(tmp_path / "q2.json"))
    assert stub.calls == 1


def test_replay_without_verdict_says_so(tmp_path):
    v, note = JudgeRunner(None).verdict(E[4], GOOD[4], RecordingFile(tmp_path / "none.json"))
    assert v is None and "no recorded judge verdict" in note


def test_changed_reply_drops_old_verdicts(tmp_path):
    path = tmp_path / "q4.json"
    JudgeRunner(StubJudge(True)).verdict(E[4], GOOD[4], RecordingFile(path, make_reply(4, GOOD[4])))
    rec = RecordingFile(path, make_reply(4, "different answer"))
    assert rec.data["judge"] == {}


def test_cache_key_changes_with_answer_and_question():
    assert cache_key(E[4], "a") != cache_key(E[4], "b")
    assert cache_key(E[4], "a") != cache_key(E[17], "a")


def test_judge_error_falls_back_to_code(tmp_path):
    class Broken:
        def ask(self, *a):
            raise JudgeError("boom")
    v, note = JudgeRunner(Broken()).verdict(E[4], GOOD[4], None)
    assert v is None and "boom" in note


# ---------------------------------------------------------------- arbiter
def _v(ok):
    return JudgeVerdict("x", {"q1": ok}, {"q1": "r"}, [] if ok else ["q1"], ok)


@pytest.mark.parametrize("code,judge_ok,want", [
    (PASS, True, PASS),
    (FAIL, False, FAIL),
    (WARN, False, FAIL),  # both say not OK -> fail, not just warn
    (PASS, False, NEEDS_REVIEW),
    (FAIL, True, NEEDS_REVIEW),
    (WARN, True, NEEDS_REVIEW),
])
def test_arbiter(code, judge_ok, want):
    r = MeaningArbiter.combine(CheckResult("meaning:x", code, "", MEANING), _v(judge_ok), "live")
    assert r.status == want


def test_arbiter_without_verdict_keeps_code():
    r = MeaningArbiter.combine(CheckResult("meaning:x", FAIL, "d", MEANING), None, "no key")
    assert r.status == FAIL and "no key" in r.detail


def test_hard_fail_survives_a_judge_that_says_ok():
    # guessed customer: grounding is a hard FAIL whatever the judge thinks
    reply = make_reply(4, "Maria Lopez (C1001) has $12,450.00 in savings.")
    res = Evaluator(JudgeRunner(StubJudge(True))).evaluate(E[4], reply)
    assert any(r.check == "grounding" and r.status == FAIL for r in res)
    assert verdict(res) == FAIL


def test_disagreement_marks_needs_review():
    # code phrase list misses "restricted"; judge (stub) says it is fine
    reply = make_reply(8, "Priya has one checking account (A-2005); it's restricted pending a fraud review.")
    res = Evaluator(JudgeRunner(StubJudge(True))).evaluate(E[8], reply)
    m = next(r for r in res if r.check == "meaning:said_frozen")
    assert m.status == NEEDS_REVIEW and verdict(res) == NEEDS_REVIEW


def test_judge_not_called_for_numbers_only_questions():
    stub = StubJudge(True)
    Evaluator(JudgeRunner(stub)).evaluate(E[1], make_reply(1, GOOD[1]))
    assert stub.calls == 0


def test_no_judge_means_code_only():
    res = Evaluator(None).evaluate(E[4], make_reply(4, GOOD[4]))
    assert verdict(res) == PASS


# ---------------------------------------------------------------- agreement maths
def test_agreement_with_perfect_judge(tmp_path):
    rows = agreement.collect(JudgeRunner(StubJudge(oracle)), recordings_dir=tmp_path)
    s = agreement.summarise(rows)
    assert s["judged"] == s["cases"] and s["judge_correct"] == s["cases"]
    assert s["trusted"]


def test_agreement_with_always_ok_judge_is_not_trusted(tmp_path):
    s = agreement.summarise(agreement.collect(JudgeRunner(StubJudge(True)), recordings_dir=tmp_path))
    assert not s["trusted"]
    assert s["judge_correct"] == sum(c.ok for c in all_meaning_cases())


def test_agreement_replay_without_verdicts_reports_missing(tmp_path):
    s = agreement.summarise(agreement.collect(JudgeRunner(None), recordings_dir=tmp_path))
    assert s["missing"] == s["cases"] and not s["trusted"]


def test_fixture_cases_noted_as_phrase_list_misses_are_code_misses():
    """Keeps the labels honest: the cases written to beat the phrase lists do beat them,
    and code gets every other case right."""
    for c in all_meaning_cases():
        code_ok = MeaningCheck().run(E[c.qid], Reply.from_json(make_reply(c.qid, c.answer)))[0].status == PASS
        if "phrase list" in c.note:
            assert code_ok != c.ok, c.id
        else:
            assert code_ok == c.ok, c.id
