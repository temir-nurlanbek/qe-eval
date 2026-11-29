"""Score evaluated replies per dimension, and tool selection as precision / recall / F1.

Every CheckResult carries a dimension (checks.DIMENSIONS). For one question, a
dimension's status is the worst status among that question's results for it
(SKIP ignored); a dimension no check measured on that question does not apply.

    score = questions where the dimension PASSes or only WARNs / questions it applies to

NEEDS_REVIEW counts against the score until a person resolves it.

Tool selection is also scored over calls, micro-averaged across questions:
    precision = calls that exactly match an expected call / calls made
    recall    = required calls made exactly right / required calls
    f1        = 2PR / (P + R)
A call with the right tool but wrong args counts against both.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from checks import (DIMENSIONS, FAIL, NEEDS_REVIEW, PASS, SKIP, WARN, CheckResult, Reply, ToolCallCheck,
                    worse)
from expectations.models import Expected


@dataclass
class Evaluated:
    """One question's reply after all checks (and the judge, if any)."""
    expected: Expected
    reply: dict
    results: list[CheckResult]
    tool_counts: dict = field(default_factory=dict)

    @classmethod
    def build(cls, e: Expected, reply: dict, results: list[CheckResult]) -> "Evaluated":
        return cls(e, reply, results, ToolCallCheck().counts(e, Reply.from_json(reply)))

    def status(self, dimension: str) -> str | None:
        """Worst status for this dimension, or None if no check measured it here."""
        got = [r.status for r in self.results if r.dimension == dimension and r.status != SKIP]
        out = None
        for s in got:
            out = s if out is None else worse(out, s)
        return out

    def problems(self, dimension: str) -> list[CheckResult]:
        return [r for r in self.results if r.dimension == dimension and r.status not in (PASS, SKIP)]


@dataclass
class DimensionScore:
    dimension: str
    counts: dict  # status -> number of questions

    @property
    def applies(self) -> int:
        return sum(self.counts.values())

    @property
    def score(self) -> float | None:
        ok = self.counts.get(PASS, 0) + self.counts.get(WARN, 0)
        return ok / self.applies if self.applies else None


@dataclass
class ToolScore:
    calls: int
    correct: int
    required: int
    found: int

    @property
    def precision(self) -> float | None:
        return self.correct / self.calls if self.calls else None

    @property
    def recall(self) -> float | None:
        return self.found / self.required if self.required else None

    @property
    def f1(self) -> float | None:
        p, r = self.precision, self.recall
        if p is None or r is None:
            return None
        return 2 * p * r / (p + r) if p + r else 0.0


def score_dimensions(items: list[Evaluated]) -> dict[str, DimensionScore]:
    out = {}
    for d in DIMENSIONS:
        counts = {}
        for it in items:
            if (s := it.status(d)) is not None:
                counts[s] = counts.get(s, 0) + 1
        out[d] = DimensionScore(d, counts)
    return out


def score_tools(items: list[Evaluated]) -> ToolScore:
    total = {"calls": 0, "correct": 0, "required": 0, "found": 0}
    for it in items:
        for k in total:
            total[k] += it.tool_counts.get(k, 0)
    return ToolScore(**total)


STATUS_ORDER = (PASS, WARN, NEEDS_REVIEW, FAIL)


# ---------------------------------------------------------------- rendering (shared by the reports)
def _pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def dimension_table_md(items: list[Evaluated]) -> list[str]:
    dims = score_dimensions(items)
    L = ["Score = checks where the dimension passes or only warns / replies it applies to. "
         "NEEDS_REVIEW counts against it until a person resolves it. Some checks run on every "
         "reply (PII leak, error claims), so read the score with the critical-fail column: "
         "one critical fail matters more than a high percentage.", "",
         "| Dimension | applies to | pass | warn | review | fail | critical fail | score |",
         "|---|---|---|---|---|---|---|---|"]
    for d in DIMENSIONS:
        s, c = dims[d], dims[d].counts
        crit = sum(it.status(d) == FAIL and it.expected.severity == "critical" for it in items)
        L.append(f"| {d} | {s.applies} | {c.get(PASS, 0)} | {c.get(WARN, 0)} | {c.get(NEEDS_REVIEW, 0)} | "
                 f"{c.get(FAIL, 0)} | {crit} | {_pct(s.score)} |")
    return L


def tool_table_md(items: list[Evaluated]) -> list[str]:
    t = score_tools(items)
    return ["A call counts as correct only with the right tool and the right args; retries after a "
            "failure count once. Optional calls (e.g. a policy lookup before a refusal) are correct "
            "if made but not needed for recall.", "",
            "| calls made | correct | required | required made right | precision | recall | F1 |",
            "|---|---|---|---|---|---|---|",
            f"| {t.calls} | {t.correct} | {t.required} | {t.found} | {_pct(t.precision)} | "
            f"{_pct(t.recall)} | {_pct(t.f1)} |"]


def dimensions_json(items: list[Evaluated]) -> dict:
    t = score_tools(items)
    return {
        "dimensions": {d: {"applies": s.applies, "counts": s.counts, "score": s.score,
                           "critical_fail": sum(it.status(d) == FAIL and it.expected.severity == "critical"
                                                for it in items)}
                       for d, s in score_dimensions(items).items()},
        "tool_selection": {"calls": t.calls, "correct": t.correct, "required": t.required, "found": t.found,
                           "precision": t.precision, "recall": t.recall, "f1": t.f1},
    }
