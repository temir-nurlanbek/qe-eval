"""AgentClient against fake transports: retries, no-retry codes, key handling, recordings. No network."""
import json

import pytest

from agent import AgentClient, AuthError, HttpResponse, load_attempts, save_attempt
from agent.client import DEFAULT_URL, KEY_ENV, URL_ENV
from fixtures.fake_agent import FAKE_KEY, FakeAgent
from fixtures.fake_replies import EXPECTED as E

Q = E[18].question
OK_BODY = json.dumps({"question": Q, "tool_calls": [], "final_answer": "fine"})


class Script:
    """Transport that plays back a list of responses / exceptions and records requests."""

    def __init__(self, *steps):
        self.steps, self.requests = list(steps), []

    def __call__(self, method, url, headers, body, timeout):
        self.requests.append({"method": method, "url": url, "headers": headers, "body": body, "timeout": timeout})
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return HttpResponse(*step)


def client(transport, **kw):
    sleeps = []
    c = AgentClient("k-secret", "http://x", transport=transport, sleep=sleeps.append, **kw)
    return c, sleeps


def test_ok_first_try():
    t = Script((200, OK_BODY))
    c, sleeps = client(t)
    r = c.ask(Q)
    assert r.ok and r.reply["final_answer"] == "fine" and r.attempts == 1 and sleeps == []
    req = t.requests[0]
    assert req["method"] == "POST" and req["url"] == "http://x/ask" and json.loads(req["body"]) == {"question": Q}
    assert req["headers"]["Authorization"] == "Bearer k-secret"


def test_timeout_is_60s_for_cold_start():
    t = Script((200, OK_BODY))
    client(t)[0].ask(Q)
    assert t.requests[0]["timeout"] == 60


@pytest.mark.parametrize("first", [(500, "{}"), (502, "bad gateway"), (503, '{"error": "x"}'), (504, ""),
                                   TimeoutError("slow"), ConnectionError("reset")])
def test_retries_5xx_and_timeouts(first):
    t = Script(first, (200, OK_BODY))
    c, sleeps = client(t)
    r = c.ask(Q)
    assert r.ok and r.attempts == 2 and len(r.retry_log) == 1 and sleeps == [2]


def test_gives_up_after_max_attempts_with_backoff():
    t = Script(*[(503, "{}")] * 4)
    c, sleeps = client(t)
    r = c.ask(Q)
    assert not r.ok and r.attempts == 4 and "no reply after 4 attempts" in r.error and r.status == 503
    assert sleeps == [2, 5, 10]


@pytest.mark.parametrize("status", [401, 403])
def test_auth_errors_are_not_retried_and_stop(status):
    t = Script((status, '{"error": "nope"}'), (200, OK_BODY))
    with pytest.raises(AuthError) as ei:
        client(t)[0].ask(Q)
    assert ei.value.status == status and len(t.requests) == 1


def test_400_is_not_retried_and_marked_rejected():
    t = Script((400, '{"error": "unknown question"}'), (200, OK_BODY))
    r = client(t)[0].ask("What's the weather?")
    assert not r.ok and r.rejected and r.status == 400 and "unknown question" in r.error and len(t.requests) == 1


def test_other_4xx_not_retried():
    t = Script((404, "{}"), (200, OK_BODY))
    r = client(t)[0].ask(Q)
    assert not r.ok and not r.rejected and len(t.requests) == 1


def test_200_with_bad_body_is_not_a_reply():
    r = client(Script((200, "<html>oops</html>")))[0].ask(Q)
    assert not r.ok and "not a valid /ask reply" in r.error and r.raw == "<html>oops</html>"


def test_key_and_url_from_env(monkeypatch):
    monkeypatch.setenv(KEY_ENV, "env-key")
    monkeypatch.delenv(URL_ENV, raising=False)
    c = AgentClient.from_env()
    assert c.base_url == DEFAULT_URL
    monkeypatch.setenv(URL_ENV, "https://new-version.example/")
    c = AgentClient.from_env()
    assert c.base_url == "https://new-version.example" and "env-key" not in repr(c)


def test_no_key_refuses(monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    with pytest.raises(ValueError):
        AgentClient.from_env()


def test_fake_agent_checks_the_key():
    with pytest.raises(AuthError):
        AgentClient("wrong", "http://fake", transport=FakeAgent("good")).ask(Q)
    assert AgentClient(FAKE_KEY, "http://fake", transport=FakeAgent("good")).ask(Q).ok


def test_recording_keeps_raw_reply_and_never_the_key(tmp_path):
    t = Script((503, "{}"), (200, OK_BODY))
    c, _ = client(t)
    r = c.ask(Q)
    path = save_attempt(tmp_path, 18, 3, r, c.base_url)
    text = path.read_text(encoding="utf-8")
    d = json.loads(text)
    assert path.name == "q18_r03.json" and d["raw"] == OK_BODY and d["reply"]["final_answer"] == "fine"
    assert d["meta"]["attempts"] == 2 and d["meta"]["retry_log"] and d["judge"] == {}
    assert "k-secret" not in text
    a = load_attempts(tmp_path)[0]
    assert (a.qid, a.run, a.reply["final_answer"]) == (18, 3, "fine")


def test_recording_of_a_failed_attempt(tmp_path):
    r = client(Script(*[TimeoutError("t")] * 4))[0].ask(Q)
    save_attempt(tmp_path, 18, 1, r, "http://x")
    a = load_attempts(tmp_path)[0]
    assert a.reply is None and "timeout" in a.error and not a.rejected
