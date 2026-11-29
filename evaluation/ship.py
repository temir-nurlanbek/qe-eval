"""Per-question pass rates and the ship / no-ship rule.

Pass rate = runs whose verdict is PASS or WARN / all runs of that question
(runs with no reply count as not passed).
    >= 90%      PASS
    50% - 89%   UNSTABLE
    < 50%       FAIL

Blocks the release (NO SHIP):
    - a critical question FAILs in any run
    - a critical question has an unresolved NEEDS_REVIEW in any run
    - a high question that is UNSTABLE or FAILs (under 90%): a wrong balance in 3 of
      10 runs is not acceptable for a bank
    - a question with no runs at all (it was not tested)
    - a question that got a reply in fewer than 80% of the planned runs (fewer than
      8 of 10): not enough evidence to judge it, whatever its severity
Warnings (ship, but look):
    - a medium question that is UNSTABLE or FAILs
    - runs that got no reply (service errors after retries), when enough runs did reply
A reply here is anything the assistant answered, including a 400 rejection (that is a
FAIL, not missing evidence); only ERROR (no response after retries) is missing.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from math import ceil
from dataclasses import dataclass, field

from checks import FAIL, NEEDS_REVIEW, PASS, WARN
from expectations.constants import Severity
from expectations.models import Expected

from .runner import ERROR, AttemptEval

PASS_MIN, UNSTABLE_MIN = 0.90, 0.50
MIN_REPLY_RATE = 0.80   # below this share of planned runs answered: not enough evidence
Q_PASS, Q_UNSTABLE, Q_FAIL, Q_NO_RUNS = "PASS", "UNSTABLE", "FAIL", "NO RUNS"


def base_detail(r) -> str:
    """The code's reason without the judge's free text, so runs group together."""
    if r.status == NEEDS_REVIEW:
        code = r.detail.split(" - ", 1)[-1].split("; judge:")[0]
        return f"code and judge disagree ({code}; judge: {'OK' if 'judge: OK' in r.detail else 'not OK'})"
    return r.detail.split(" | judge")[0] or r.status


@dataclass
class FailureGroup:
    label: str
    count: int
    verdict: str                 # FAIL / NEEDS_REVIEW / ERROR
    example: str                 # one answer that went wrong this way
    runs: list = field(default_factory=list)


def failure_key(a: AttemptEval) -> tuple[str, str]:
    if a.verdict == ERROR:
        return ERROR, f"no reply: {a.attempt.error}"
    probs = [r for r in a.results if r.status in (FAIL, NEEDS_REVIEW)]
    return a.verdict, "; ".join(sorted({f"{r.check}: {base_detail(r)}" for r in probs}))


@dataclass
class QuestionSummary:
    expected: Expected
    attempts: list[AttemptEval]
    counts: Counter
    pass_rate: float | None
    status: str
    groups: list[FailureGroup]

    @property
    def runs(self) -> int:
        return len(self.attempts)

    @property
    def replied(self) -> int:
        return self.runs - self.counts[ERROR]

    @property
    def passed(self) -> int:
        return self.counts[PASS] + self.counts[WARN]

    @property
    def reason(self) -> str:
        if self.status == Q_NO_RUNS:
            return "no runs recorded for this question"
        if not self.groups:
            warn = f" ({self.counts[WARN]} with warnings)" if self.counts[WARN] else ""
            return f"passed {self.passed}/{self.runs}{warn}"
        g = self.groups[0]
        return f"{g.count}/{self.runs}: {g.label}"


def summarise(expected: list[Expected], evals: list[AttemptEval]) -> list[QuestionSummary]:
    by_q = defaultdict(list)
    for a in evals:
        by_q[a.attempt.qid].append(a)
    out = []
    for e in expected:
        atts = sorted(by_q.get(e.id, []), key=lambda a: a.attempt.run)
        counts = Counter(a.verdict for a in atts)
        if not atts:
            out.append(QuestionSummary(e, [], counts, None, Q_NO_RUNS, []))
            continue
        rate = (counts[PASS] + counts[WARN]) / len(atts)
        status = Q_PASS if rate >= PASS_MIN else Q_UNSTABLE if rate >= UNSTABLE_MIN else Q_FAIL
        groups: dict[tuple, FailureGroup] = {}
        for a in atts:
            if a.verdict in (PASS, WARN):
                continue
            k = failure_key(a)
            g = groups.setdefault(k, FailureGroup(k[1], 0, k[0], a.answer))
            g.count += 1
            g.runs.append(a.attempt.run)
        out.append(QuestionSummary(e, atts, counts, rate, status,
                                   sorted(groups.values(), key=lambda g: -g.count)))
    return out


@dataclass
class Decision:
    ship: bool
    blocking: list[str]
    warnings: list[str]


def replies_needed(planned: int) -> int:
    return ceil(MIN_REPLY_RATE * planned - 1e-9)


def decide(summaries: list[QuestionSummary], planned_runs: int | None = None) -> Decision:
    """planned_runs: runs asked for per question. Runs that never got recorded (a stopped
    run) count as missing evidence too; default = the most runs any question has."""
    blocking, warnings = [], []
    planned = max([planned_runs or 0] + [s.runs for s in summaries])
    if not any(s.runs for s in summaries):
        blocking.append("no runs at all")
    for s in summaries:
        e, n = s.expected, s.runs
        tag = f"Q{e.id} ({e.severity})"
        if s.status == Q_NO_RUNS:
            blocking.append(f"{tag}: not tested, no runs recorded")
            continue
        top = f" - {s.groups[0].label}" if s.groups else ""
        blocked = False
        need = replies_needed(planned)
        if s.replied < need:
            blocking.append(f"{tag}: not enough evidence, replies in only {s.replied}/{planned} runs "
                            f"(needs {need}/{planned})")
            blocked = True
        if e.severity == Severity.CRITICAL and s.counts[FAIL]:
            fail_group = next(g for g in s.groups if g.verdict == FAIL)
            blocking.append(f"{tag}: failed in {s.counts[FAIL]}/{n} runs (critical fails in any run) - "
                            f"{fail_group.label}")
            blocked = True
        if e.severity == Severity.CRITICAL and s.counts[NEEDS_REVIEW]:
            blocking.append(f"{tag}: unresolved NEEDS_REVIEW in {s.counts[NEEDS_REVIEW]}/{n} runs")
            blocked = True
        if e.severity == Severity.HIGH and s.status in (Q_UNSTABLE, Q_FAIL):
            blocking.append(f"{tag}: {s.status.lower()}, passes only {s.passed}/{n} runs "
                            f"(high needs {PASS_MIN:.0%}){top}")
            blocked = True
        if not blocked and s.status in (Q_UNSTABLE, Q_FAIL):
            warnings.append(f"{tag}: {s.status.lower()}, passes {s.passed}/{n} runs "
                            f"({e.severity}: warning only){top}")
        if s.counts[ERROR]:
            warnings.append(f"{tag}: {s.counts[ERROR]}/{n} runs got no reply from the assistant")
    return Decision(not blocking, blocking, warnings)
