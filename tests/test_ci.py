"""The CI workflow: replays a committed recording, never holds a key."""
import re

from agent import load_attempts, read_manifest
from expectations.constants import ROOT

WF = (ROOT / ".github" / "workflows" / "eval.yml").read_text(encoding="utf-8")


def test_ci_replays_and_uses_no_secrets():
    assert "run_eval.py --replay" in WF and "pytest" in WF
    assert "secrets." not in WF
    for k in ("AGENT_API_KEY", "JUDGE_API_KEY", "ANTHROPIC_API_KEY"):
        assert re.search(rf'^\s*{k}: ""\s*$', WF, re.M), k


def test_ci_recording_exists_and_is_complete():
    folder = ROOT / re.search(r"^\s*EVAL_RECORDING: (\S+)", WF, re.M).group(1)
    attempts = load_attempts(folder)
    runs = int(read_manifest(folder)["runs"])
    assert len({a.qid for a in attempts}) == 28 and len(attempts) == 28 * runs
