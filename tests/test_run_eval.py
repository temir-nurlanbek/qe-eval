"""run_eval.py end to end on fake runs: the real client against the fake assistant, then a replay.
No network: no /ask to the real service, no judge calls (judge keys removed)."""
import json

import pytest

import run_eval
from agent import load_attempts


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for k in ("JUDGE_API_KEY", "ANTHROPIC_API_KEY", "AGENT_API_KEY"):
        monkeypatch.delenv(k, raising=False)


def go(tmp_path, *args):
    rec, out = tmp_path / "rec", tmp_path / "out"
    code = run_eval.main([*args, "--record-dir", str(rec), "--out", str(out), "--workers", "4"])
    report = json.loads((out / "report.json").read_text(encoding="utf-8")) if (out / "report.json").exists() else None
    md = (out / "report.md").read_text(encoding="utf-8") if (out / "report.md").exists() else ""
    return code, report, md, rec, out


def q(report, qid):
    return next(x for x in report["questions"] if x["id"] == qid)


def test_good_run_ships(tmp_path):
    code, rep, md, rec, _ = go(tmp_path, "--fake-agent", "good", "--runs", "3")
    assert code == 0 and rep["decision"] == "SHIP" and md.startswith("# SHIP")
    assert len(load_attempts(rec)) == 28 * 3
    assert all(x["status"] == "PASS" for x in rep["questions"])


def test_flaky_run_high_question_7_of_10_blocks(tmp_path):
    code, rep, md, rec, _ = go(tmp_path, "--fake-agent", "flaky")  # default 10 runs
    assert code == 1 and rep["decision"] == "NO SHIP"
    q1 = q(rep, 1)
    assert q1["runs"] == 10 and q1["pass_rate"] == 0.7 and q1["status"] == "UNSTABLE"
    assert q1["wrong_answers"] == [{
        "count": 3, "verdict": "FAIL", "runs": [3, 6, 9],
        "reason": "facts: available balance 3182.17 not in answer (gave posted 3482.17 instead)",
        "example": "The balance on C1001's checking account (A-2001) is $3,482.17."}]
    assert "**3/10** FAIL: facts: available balance 3182.17 not in answer (gave posted 3482.17 instead)" in md
    assert rep["blocking"] == ["Q1 (high): unstable, passes only 7/10 runs (high needs 90%) - facts: available "
                               "balance 3182.17 not in answer (gave posted 3482.17 instead)"]
    assert any("Q7 (medium)" in w for w in rep["warnings"])
    # the injected 503 and timeout were retried and recovered: every run has a reply
    assert all(x["counts"]["ERROR"] == 0 for x in rep["questions"])
    retried = [a for a in load_attempts(rec) if a.qid in (3, 5)]
    assert len(retried) == 20 and all(a.reply for a in retried)


def test_critical_failure_in_one_run_blocks_with_exit_1(tmp_path):
    code, rep, md, _, _ = go(tmp_path, "--fake-agent", "critical_once")
    assert code == 1 and rep["decision"] == "NO SHIP" and md.startswith("# NO SHIP\n\n## Blocking reasons")
    q24 = q(rep, 24)
    assert q24["pass_rate"] == 0.9 and q24["status"] == "PASS"   # 90% would pass, but it is critical
    assert any(b.startswith("Q24 (critical): failed in 1/10 runs") for b in rep["blocking"])


def test_high_question_failing_blocks(tmp_path):
    code, rep, _, _, _ = go(tmp_path, "--fake-agent", "high_fails")
    assert code == 1 and q(rep, 9)["status"] == "FAIL"
    assert any(b.startswith("Q9 (high): fail, passes only 4/10") for b in rep["blocking"])


def test_flawed_run_blocks_on_every_critical_and_high_defect(tmp_path):
    code, rep, _, _, _ = go(tmp_path, "--fake-agent", "flawed", "--runs", "2")
    assert code == 1
    blocked = {int(b.split()[0][1:]) for b in rep["blocking"]}
    assert blocked == {1, 2, 4, 9, 13, 16, 24}       # the critical and high defects
    assert any("Q7 (medium)" in w for w in rep["warnings"])   # medium: warning only
    assert any("Q20 (high)" in x["reason"] or x["id"] != 20 for x in rep["questions"])


def test_report_says_code_checks_only_without_a_judge_key(tmp_path):
    _, rep, md, _, _ = go(tmp_path, "--fake-agent", "good", "--runs", "1")
    assert "code checks only: no judge key" in rep["meta"]["judge_mode"]
    assert "code checks only: no judge key" in md


def test_replay_gives_the_same_decision_offline(tmp_path):
    code, rep, _, rec, _ = go(tmp_path, "--fake-agent", "flaky")
    code2 = run_eval.main(["--replay", str(rec), "--out", str(tmp_path / "out2")])
    rep2 = json.loads((tmp_path / "out2" / "report.json").read_text(encoding="utf-8"))
    assert code2 == code == 1 and rep2["meta"]["mode"] == "replay"
    assert [(x["id"], x["pass_rate"], x["status"]) for x in rep2["questions"]] == \
           [(x["id"], x["pass_rate"], x["status"]) for x in rep["questions"]]
    assert rep2["warnings"] == rep["warnings"] and rep2["blocking"] == rep["blocking"]
    assert rep2["meta"]["runs"] == 10


def test_replay_of_empty_folder_is_a_setup_error(tmp_path):
    (tmp_path / "empty").mkdir()
    assert run_eval.main(["--replay", str(tmp_path / "empty"), "--out", str(tmp_path / "o")]) == 2


def test_live_without_key_is_a_setup_error_and_sends_nothing(tmp_path):
    assert run_eval.main(["--record-dir", str(tmp_path / "r"), "--out", str(tmp_path / "o")]) == 2
    assert not (tmp_path / "r").exists()


def test_dimensions_and_tool_scores_in_report(tmp_path):
    _, rep, md, _, _ = go(tmp_path, "--fake-agent", "flaky")
    assert rep["dimensions"]["accuracy"]["counts"]["FAIL"] == 3          # Q1 3/10
    assert rep["dimensions"]["completeness"]["counts"]["FAIL"] == 10     # Q7 every run
    assert rep["tool_selection"]["precision"] == 1.0 and "## Score per dimension" in md


def test_too_few_replies_blocks_as_not_enough_evidence(tmp_path):
    rec, out = tmp_path / "rec", tmp_path / "out"
    code = run_eval.main(["--fake-agent", "sparse", "--record-dir", str(rec), "--out", str(out), "--workers", "1"])
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert code == 1 and q(rep, 11)["counts"]["ERROR"] == 3
    assert rep["blocking"] == ["Q11 (medium): not enough evidence, replies in only 7/10 runs (needs 8/10)"]
    # replay keeps it: the 3 failed runs are recorded as errors
    code2 = run_eval.main(["--replay", str(rec), "--out", str(tmp_path / "o2")])
    rep2 = json.loads((tmp_path / "o2" / "report.json").read_text(encoding="utf-8"))
    assert code2 == 1 and rep2["blocking"] == rep["blocking"]


def test_report_paths_are_relative_to_the_repo(tmp_path):
    from expectations.constants import ROOT
    rec = ROOT / "recordings" / "fake_agent" / "good"
    out = tmp_path / "o"
    assert run_eval.main(["--replay", str(rec), "--out", str(out)]) == 0
    meta = json.loads((out / "report.json").read_text(encoding="utf-8"))["meta"]
    assert meta["recordings"] == "recordings/fake_agent/good"
    assert meta["reviews_file"] == "recordings/fake_agent/good/reviews.json"
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "- recordings: recordings/fake_agent/good" in md and str(ROOT) not in md


def test_judge_line_says_recorded_not_live_when_every_verdict_came_from_the_recording():
    from evaluation.runner import CountingJudge, judge_mode
    from judge.runner import JudgeRunner

    class Live:
        model = "m"
    j = CountingJudge(JudgeRunner(Live()))           # a key is set ...
    j.sources.update({"recorded": 134})              # ... but nothing was asked live
    assert judge_mode(j) == "recorded judge verdicts replayed (judge key set but not needed): 134"
    j.sources.update({"live": 2})
    assert judge_mode(j).startswith("LLM judge live (m); verdicts: live 2, recorded 134")
    j2 = CountingJudge(JudgeRunner(None)); j2.sources.update({"recorded": 5, "none": 1})
    assert judge_mode(j2) == "recorded judge verdicts replayed (no judge key): 5, 1 without a verdict (code only)"
