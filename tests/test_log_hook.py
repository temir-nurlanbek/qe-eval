"""The prompt-log hook never writes a key (assistant or judge) into prompt-log.md."""
import importlib.util
import io
import json

from expectations.constants import ROOT

spec = importlib.util.spec_from_file_location("log_prompt", ROOT / ".claude" / "hooks" / "log_prompt.py")
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def test_redacts_every_key_env(monkeypatch):
    monkeypatch.setenv("AGENT_API_KEY", "agent-secret-123")
    monkeypatch.setenv("JUDGE_API_KEY", "judge-secret-456")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anth-secret-789")
    out = hook.redact("a agent-secret-123 j judge-secret-456 x anth-secret-789")
    assert "secret" not in out
    assert "<redacted JUDGE_API_KEY>" in out and "<redacted AGENT_API_KEY>" in out


def test_redacts_anthropic_shaped_key_even_without_env(monkeypatch):
    for k in hook.SECRET_ENVS:
        monkeypatch.delenv(k, raising=False)
    assert hook.redact("key sk-ant-api03-AbC_dEf-123456 ok") == "key <redacted key> ok"


def test_prompt_and_reply_are_both_redacted(monkeypatch, tmp_path):
    monkeypatch.setenv("JUDGE_API_KEY", "judge-secret-456")
    monkeypatch.setattr(hook, "LOG", str(tmp_path / "log.md"))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(
        {"hook_event_name": "UserPromptSubmit", "prompt": "use judge-secret-456"})))
    hook.main()
    tr = tmp_path / "t.jsonl"
    tr.write_text("\n".join(json.dumps(x) for x in [
        {"type": "user", "message": {"content": "hi"}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "got judge-secret-456"}]}}]),
        encoding="utf-8")
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(
        {"hook_event_name": "Stop", "transcript_path": str(tr)})))
    hook.main()
    log = (tmp_path / "log.md").read_text(encoding="utf-8")
    assert "judge-secret-456" not in log and log.count("<redacted JUDGE_API_KEY>") == 2
