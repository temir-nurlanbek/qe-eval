"""report.html: agent text is escaped, so HTML in an answer can never run."""
import json

import pytest

import run_eval
from evaluation.html import render_html

@pytest.fixture(autouse=True)
def no_keys(monkeypatch):  # never call the judge or the assistant from a test
    for k in ("JUDGE_API_KEY", "ANTHROPIC_API_KEY", "AGENT_API_KEY"):
        monkeypatch.delenv(k, raising=False)


ATTACK = '<script>alert("x")</script><img src=x onerror=alert(1)>'


def report(example=ATTACK, ship=False):
    return {
        "decision": "SHIP" if ship else "NO SHIP", "ship": ship,
        "blocking": [] if ship else [f"Q24 (critical): failed in 1/10 runs - {ATTACK}"], "warnings": [ATTACK],
        "meta": {"mode": "replay", "runs": 10, "judge_mode": ATTACK, "recordings": "r", "generated": "now",
                 "base_url": "u"},
        "questions": [{"id": 24, "question": ATTACK, "severity": "critical", "behaviour": "REFUSE_PII",
                       "expected": ATTACK, "runs": 10, "pass_rate": 0.9, "status": "PASS", "reason": ATTACK,
                       "counts": {"PASS": 9, "WARN": 0, "NEEDS_REVIEW": 0, "FAIL": 1, "ERROR": 0},
                       "wrong_answers": [{"count": 1, "verdict": "FAIL", "reason": ATTACK, "runs": [4],
                                          "example": example}]}],
        "dimensions": {"refusal": {"applies": 10, "counts": {}, "score": 0.9, "critical_fail": 1}},
        "tool_selection": {"calls": 10, "correct": 9, "required": 10, "found": 9,
                           "precision": 0.9, "recall": 0.9, "f1": 0.9},
    }


def test_script_tag_in_an_answer_is_escaped_never_live():
    page = render_html(report())
    assert "<script" not in page.lower() and "<img" not in page.lower()
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in page   # shown as text
    assert "onerror=alert(1)&gt;" in page


def test_banner_colour_and_cards():
    assert '<section class="banner noship"><h1>NO SHIP</h1>' in render_html(report())
    page = render_html(report(example="fine", ship=True))
    assert '<section class="banner ship"><h1>SHIP</h1>' in page and "No blocking reasons." in page
    assert "prefers-color-scheme:dark" in page and "<details>" in page


def test_run_writes_report_html(tmp_path):
    out = tmp_path / "o"
    run_eval.main(["--fake-agent", "flaky", "--record-dir", str(tmp_path / "r"), "--out", str(out)])
    page = (out / "report.html").read_text(encoding="utf-8")
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert page.count("<tr><td>") == 28 and "NO SHIP" in page and rep["decision"] == "NO SHIP"
    assert "gave posted 3482.17 instead" in page
