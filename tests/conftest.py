"""Every test runs without keys, so no test can ever call the real assistant or the judge API,
even when the developer's shell has AGENT_API_KEY / JUDGE_API_KEY set. A test that needs a key
sets a fake one itself with monkeypatch.setenv."""
import pytest


@pytest.fixture(autouse=True)
def _no_real_keys(monkeypatch):
    for k in ("AGENT_API_KEY", "JUDGE_API_KEY", "ANTHROPIC_API_KEY", "AGENT_URL"):
        monkeypatch.delenv(k, raising=False)
