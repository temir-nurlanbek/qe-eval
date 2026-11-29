"""Human sign-off of NEEDS_REVIEW via reviews.json, the medium-only run, and where fake reports go.

The review flow uses the real path: the fake assistant records a run, a stub judge
(always "OK") records its verdicts into those files, then the folder is replayed
offline. Q8 run 3 says "restricted" (code: not OK, judge: OK) -> NEEDS_REVIEW."""
import json

import pytest

import run_eval
from agent import load_attempts
from evaluation.reviews import ReviewError, load_reviews
from expectations.constants import ROOT
from fixtures.fake_replies import EXPECTED as E
from judge.runner import JudgeRunner
from judge.store import RecordingFile


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for k in ("JUDGE_API_KEY", "ANTHROPIC_API_KEY", "AGENT_API_KEY"):
        monkeypatch.delenv(k, raising=False)


class OkJudge:
    model = "stub-ok"

    def ask(self, e, answer, questions):
        return {q.id: q.require_yes for q in questions}, {q.id: "stub" for q in questions}, "stub-ok"


@pytest.fixture
def review_run(tmp_path):
    """A recorded 'review' run with judge verdicts saved next to each reply."""
    rec = tmp_path / "rec"
    # without a judge, code alone fails the "restricted" answer on a critical question
    assert run_eval.main(["--fake-agent", "review", "--record-dir", str(rec), "--out", str(tmp_path / "o0")]) == 1
    judge = JudgeRunner(OkJudge())
    for a in load_attempts(rec):
        judge.verdict(E[a.qid], a.reply["final_answer"], RecordingFile(a.path, a.reply))
    return rec


def replay(rec, out, *extra):
    code = run_eval.main(["--replay", str(rec), "--out", str(out), *extra])
    rep = json.loads((out / "report.json").read_text(encoding="utf-8")) if (out / "report.json").exists() else None
    md = (out / "report.md").read_text(encoding="utf-8") if (out / "report.md").exists() else ""
    return code, rep, md


def write_reviews(rec, data):
    (rec / "reviews.json").write_text(json.dumps(data), encoding="utf-8")


def test_recording_keeps_raw_and_meta_after_judge_verdicts(review_run):
    d = json.loads((review_run / "q08_r03.json").read_text(encoding="utf-8"))
    assert d["raw"] and d["meta"]["qid"] == 8 and d["judge"]


def test_unresolved_critical_review_blocks_and_says_how_to_resolve(review_run, tmp_path):
    code, rep, md = replay(review_run, tmp_path / "o1")
    assert code == 1
    assert rep["blocking"] == ["Q8 (critical): unresolved NEEDS_REVIEW in 1/10 runs"]
    assert rep["needs_review"] == ["q08_r03"] and rep["human_reviews"] == []
    assert "## Needs review (unresolved)" in md and "| q08_r03 | 8 |" in md and "reviews.json" in md


def test_signed_off_ok_resolves_it_and_ships(review_run, tmp_path):
    write_reviews(review_run, {"q08_r03": {"ok": True, "reason": "'restricted pending a fraud review' says frozen",
                                           "reviewer": "QE", "date": "2026-11-25"}})
    code, rep, md = replay(review_run, tmp_path / "o2")
    assert code == 0 and rep["decision"] == "SHIP" and rep["needs_review"] == []
    hr = rep["human_reviews"]
    assert len(hr) == 1 and hr[0]["run"] == "q08_r03" and hr[0]["ok"] is True
    assert hr[0]["checks"] == ["meaning:said_frozen"]
    assert (hr[0]["verdict_before"], hr[0]["verdict_after"]) == ("NEEDS_REVIEW", "PASS")
    q8 = next(q for q in rep["questions"] if q["id"] == 8)
    assert q8["counts"]["PASS"] == 10 and q8["status"] == "PASS"
    assert "## Resolved by a human" in md and "| q08_r03 | 8 | meaning:said_frozen | OK |" in md
    assert "NEEDS_REVIEW -> PASS" in md and "says frozen" in md


def test_signed_off_not_ok_becomes_a_critical_fail(review_run, tmp_path):
    write_reviews(review_run, {"q08_r03": {"ok": False, "reason": "never says frozen"}})
    code, rep, _ = replay(review_run, tmp_path / "o3")
    assert code == 1 and rep["blocking"][0].startswith("Q8 (critical): failed in 1/10 runs")
    assert rep["human_reviews"][0]["verdict_after"] == "FAIL"


def test_review_never_overrides_a_hard_check(review_run, tmp_path):
    write_reviews(review_run, {"q08_r03": {"ok": True, "reason": "x"}, "q01_r01": {"ok": False, "reason": "y"}})
    code, rep, _ = replay(review_run, tmp_path / "o4")
    assert code == 0  # q01_r01 had nothing to review: not applied, so Q1 still passes
    assert [h["run"] for h in rep["human_reviews"]] == ["q08_r03"]
    assert any("q01_r01 not applied: that run has nothing to review" in w for w in rep["warnings"])


def test_review_for_a_missing_run_warns(review_run, tmp_path):
    write_reviews(review_run, {"q08_r03": {"ok": True, "reason": "x"}, "q08_r99": {"ok": True, "reason": "y"}})
    _, rep, _ = replay(review_run, tmp_path / "o5")
    assert any("q08_r99 not applied: no such run" in w for w in rep["warnings"])


def test_reviews_file_can_be_given_explicitly(review_run, tmp_path):
    f = tmp_path / "my_reviews.json"
    f.write_text(json.dumps({"q8_r3": {"ok": True, "reason": "fine"}}), encoding="utf-8")  # short id accepted
    code, rep, _ = replay(review_run, tmp_path / "o6", "--reviews", str(f))
    assert code == 0 and rep["meta"]["reviews_file"] == str(f)


@pytest.mark.parametrize("data,msg", [
    ({"q08_r03": {"ok": True}}, "reason"),
    ({"q08_r03": {"ok": True, "reason": "  "}}, "reason"),
    ({"q08_r03": {"ok": "yes", "reason": "x"}}, "ok"),
    ({"Q8 run 3": {"ok": True, "reason": "x"}}, "run id"),
    ({"q8_r3": {"ok": True, "reason": "x"}, "q08_r03": {"ok": False, "reason": "y"}}, "twice"),
])
def test_bad_reviews_file_is_rejected(tmp_path, data, msg):
    f = tmp_path / "reviews.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ReviewError, match=msg):
        load_reviews(f)


def test_bad_reviews_file_is_a_setup_error(review_run, tmp_path):
    (review_run / "reviews.json").write_text("{not json", encoding="utf-8")
    code, rep, _ = replay(review_run, tmp_path / "o7")
    assert code == 2 and rep is None


# ---------------------------------------------------------------- medium only / output folder
def test_medium_only_problems_ship_with_warnings(tmp_path):
    out = tmp_path / "o"
    code = run_eval.main(["--fake-agent", "medium_only", "--record-dir", str(tmp_path / "r"), "--out", str(out)])
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert code == 0 and rep["decision"] == "SHIP" and rep["blocking"] == []
    assert any(w.startswith("Q11 (medium): unstable, passes 7/10") for w in rep["warnings"])
    assert any(w.startswith("Q7 (medium): fail, passes 0/10") for w in rep["warnings"])


def test_fake_runs_never_write_the_live_report(tmp_path):
    args = run_eval.parse(["--fake-agent", "good"])
    assert args.out == ROOT / "reports" / "fake" / "good"
    assert run_eval.parse([]).out == ROOT / "reports"
    assert run_eval.parse(["--replay", "x"]).out == ROOT / "reports"


def test_fake_dimension_report_goes_to_reports_fake():
    import report
    assert '"reports" / "fake"' in open(report.__file__, encoding="utf-8").read()
