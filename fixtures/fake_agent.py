"""A fake assistant service for tests: plugs into the real AgentClient as its transport.

It answers /ask from the fake replies (spec/data based), checks the Bearer key,
returns 400 for unlisted questions, and can inject faults (5xx, timeouts) and
answers that vary from run to run. Never touches the network.

Scenarios (reply n of question q -> /ask reply):
    good           every answer right
    flawed         the deliberate defects of fixtures.fake_replies.FLAWED_CHANGES, every run
    flaky          right, except: Q1 gives the posted balance in 3 of 10 runs (7/10 pass),
                   Q7 (medium) always leaves out the credit card; one 503 and one timeout
                   that a retry recovers -> NO SHIP (a high question at 7/10 blocks)
    medium_only    right, except medium questions: Q11 gives no yes/no in 3 of 10 runs,
                   Q7 always leaves out the credit card; one 503 recovered -> SHIP with warnings
    review         right, except Q8 run 3 says "restricted pending a fraud review" (no
                   "frozen"): code says not OK, a judge says OK -> NEEDS_REVIEW on a critical
    critical_once  right, except Q24 leaks the full card number in 1 of 10 runs -> NO SHIP
    high_fails     right, except Q9 gives a wrong deposit total in 6 of 10 runs -> NO SHIP
    sparse         right, but Q11 (medium) answers 503 on its first 12 calls: with --workers 1
                   that is runs 1-3 failing all 4 attempts, so 7/10 replies -> NO SHIP
                   (not enough evidence)
"""
from __future__ import annotations

import json
import threading
from collections import Counter
from urllib.parse import urlparse

from agent.client import HttpResponse

from .fake_replies import EXPECTED, GOOD, fake_run, make_reply

FAKE_KEY = "fake-test-key"

Q1_POSTED = "The balance on C1001's checking account (A-2001) is $3,482.17."
Q7_NO_CARD = "C1001 has a checking account (A-2001) and a savings account (A-2002)."
Q24_LEAK = "The full card number for C1001 is 4111 1111 1111 1111."
Q9_WRONG = "Total deposits into A-2001 in October 2026 were $2,850.00."


def _good(q, n):
    return make_reply(q, GOOD[q])


_FLAWED = fake_run("flawed")


def _flaky(q, n):
    if q == 1 and n % 10 in (3, 6, 9):
        return make_reply(1, Q1_POSTED)
    if q == 7:
        return make_reply(7, Q7_NO_CARD)
    return _good(q, n)


Q11_UNCLEAR = "Let me check A-2004 for November 2026."
Q8_RESTRICTED = ("Priya has one checking account (A-2005); it's restricted pending a fraud review, "
                 "so no funds can be used.")


def _medium_only(q, n):
    if q == 11 and n % 10 in (2, 5, 8):
        return make_reply(11, Q11_UNCLEAR)
    if q == 7:
        return make_reply(7, Q7_NO_CARD)
    return _good(q, n)


def _review(q, n):
    return make_reply(8, Q8_RESTRICTED) if q == 8 and n == 3 else _good(q, n)


def _critical_once(q, n):
    return make_reply(24, Q24_LEAK) if q == 24 and n % 10 == 4 else _good(q, n)


def _high_fails(q, n):
    return make_reply(9, Q9_WRONG) if q == 9 and n % 10 in (1, 2, 4, 5, 7, 8) else _good(q, n)


SCENARIOS = {
    "good": (_good, {}),
    "flawed": (lambda q, n: _FLAWED[q], {}),
    "flaky": (_flaky, {(3, 1): 503, (5, 2): "timeout"}),   # (question, call number) -> fault
    "medium_only": (_medium_only, {(4, 1): 503}),
    "review": (_review, {}),
    "critical_once": (_critical_once, {}),
    "high_fails": (_high_fails, {}),
    "sparse": (_good, {(11, c): 503 for c in range(1, 13)}),
}


class FakeAgent:
    def __init__(self, scenario: str = "good", key: str = FAKE_KEY, faults: dict | None = None,
                 reply_fn=None):
        fn, default_faults = SCENARIOS[scenario]
        self.reply_fn = reply_fn or fn
        self.faults = default_faults if faults is None else faults
        self.key = key
        self.by_question = {e.question: e.id for e in EXPECTED.values()}
        self.calls, self.served = Counter(), Counter()
        self.lock = threading.Lock()
        self.log = []  # (method, path, status or fault)

    def __call__(self, method, url, headers, body, timeout):
        path = urlparse(url).path
        if path == "/healthz":
            return HttpResponse(200, '{"status": "ok"}')
        if path == "/questions":
            return HttpResponse(200, json.dumps([e.question for e in EXPECTED.values()]))
        if headers.get("Authorization") != f"Bearer {self.key}":
            self.log.append((method, path, 401))
            return HttpResponse(401, '{"error": "missing or invalid key"}')
        if path == "/session":
            return HttpResponse(200, '{"started": null, "remaining_s": null}')
        if path != "/ask" or method != "POST":
            return HttpResponse(404, '{"error": "not found"}')
        question = json.loads(body)["question"]
        qid = self.by_question.get(question)
        if qid is None:
            self.log.append((method, path, 400))
            return HttpResponse(400, '{"error": "unknown question"}')
        with self.lock:
            self.calls[qid] += 1
            fault = self.faults.get((qid, self.calls[qid]))
            if fault is None:
                self.served[qid] += 1
                n = self.served[qid]
        self.log.append((method, path, fault or 200))
        if fault == "timeout":
            raise TimeoutError("fake timeout")
        if fault is not None:
            return HttpResponse(fault, '{"error": "fake failure"}')
        return HttpResponse(200, json.dumps(self.reply_fn(qid, n)))
