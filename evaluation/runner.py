"""Ask every question N times (live) or load a recorded folder (replay), then check each reply.

One Attempt = one question asked once. Each attempt gets a verdict:
    PASS / WARN / NEEDS_REVIEW / FAIL  from the checks (and judge)
    FAIL                               the assistant rejected a listed question (400)
    ERROR                              no reply at all (5xx / timeouts after retries)
"""
from __future__ import annotations

import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from agent import AgentClient, Attempt, AuthError, save_attempt
from checks import FAIL, CheckResult, Reply, verdict
from dimensions import Evaluated
from expectations.models import Expected
from judge.arbiter import Evaluator
from judge.runner import JudgeRunner
from judge.store import RecordingFile

ERROR = "ERROR"


@dataclass
class AttemptEval:
    attempt: Attempt
    verdict: str
    results: list[CheckResult] = field(default_factory=list)
    evaluated: Evaluated | None = None  # None when there was no reply to check

    @property
    def answer(self) -> str:
        return (self.attempt.reply or {}).get("final_answer") or ""


def collect_live(client: AgentClient, expected: list[Expected], runs: int, folder: Path,
                 workers: int = 4, progress=None) -> list[Attempt]:
    """Ask each question `runs` times. Every raw reply is saved under `folder` as it arrives.
    A 401/403 stops everything (re-raised): more requests cannot succeed."""
    jobs = [(run, e) for run in range(1, runs + 1) for e in expected]
    stop = threading.Event()
    auth_error: list[AuthError] = []

    def one(job):
        run, e = job
        if stop.is_set():
            return None
        try:
            res = client.ask(e.question)
        except AuthError as err:
            stop.set()
            auth_error.append(err)
            return None
        path = save_attempt(folder, e.id, run, res, client.base_url)
        if progress:
            progress(e.id, run, res)
        return Attempt(e.id, run, res.reply, res.error, res.rejected, path)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        out = [a for a in pool.map(one, jobs) if a is not None]
    if auth_error:
        raise auth_error[0]
    return out


class CountingJudge(JudgeRunner):
    """A JudgeRunner that counts where verdicts came from (live / recorded / none)."""

    def __init__(self, inner: JudgeRunner):
        super().__init__(inner.client)
        self.sources = Counter()

    def verdict(self, e, answer, recording=None):
        v, note = super().verdict(e, answer, recording)
        self.sources["none" if v is None else note] += 1
        return v, note


def evaluate_attempts(attempts: list[Attempt], expected: dict[int, Expected],
                      judge: CountingJudge | None) -> list[AttemptEval]:
    ev = Evaluator(judge)
    out = []
    for a in attempts:
        e = expected[a.qid]
        if a.reply is None:
            if a.rejected:
                r = CheckResult("agent_reply", FAIL, f"assistant rejected a listed question: {a.error}")
                out.append(AttemptEval(a, FAIL, [r]))
            else:
                out.append(AttemptEval(a, ERROR))
            continue
        reply = {**a.reply, "question": a.reply.get("question") or e.question}
        rec = RecordingFile(a.path, a.reply)  # the stored reply as-is, so raw + meta are kept
        results = ev.evaluate(e, reply, rec)
        out.append(AttemptEval(a, verdict(results), results, Evaluated.build(e, reply, results)))
    return out


def judge_mode(judge: CountingJudge | None) -> str:
    if judge is None:
        return "code checks only: no judge key (JUDGE_API_KEY / ANTHROPIC_API_KEY), meaning read by phrase lists"
    s = judge.sources
    if not s:
        return "no meaning checks were run"
    live, rec, none = s.get("live", 0), s.get("recorded", 0), s.get("none", 0)
    extra = f", {none} without a verdict (code only)" if none else ""
    if live:  # at least one verdict was really asked for now
        parts = [f"live {live}"] + ([f"recorded {rec}"] if rec else [])
        return f"LLM judge live ({judge.client.model}); verdicts: {', '.join(parts)}{extra}"
    if rec:   # every verdict came from the recording, key or not
        key = "judge key set but not needed" if judge.live else "no judge key"
        return f"recorded judge verdicts replayed ({key}): {rec}{extra}"
    if judge.live:
        return f"LLM judge ({judge.client.model}) available but no meaning verdicts were needed"
    return "code checks only: no judge key and no recorded verdicts, meaning read by phrase lists"


def reply_of(a: Attempt) -> Reply | None:
    return Reply.from_json(a.reply) if a.reply else None
