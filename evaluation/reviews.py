"""Human sign-off for NEEDS_REVIEW results (code and judge disagree).

The file sits next to the replies it judges, so a sign-off is tied to one
recorded run and travels with it to CI:

    recordings/live/<folder>/reviews.json
    {
      "q08_r03": {"ok": true,  "reason": "'restricted pending fraud review' does say frozen",
                  "reviewer": "QE", "date": "2026-11-25"},
      "q27_r07": {"ok": false, "reason": "never asks which Maria Lopez"}
    }

    ok true   -> that run's NEEDS_REVIEW results become PASS
    ok false  -> they become FAIL
A review only resolves NEEDS_REVIEW: it never overrides a hard check (numbers,
tools, PII, grounding). Every entry needs a reason. A review that matches no
run, or a run with nothing to review, is reported as a warning and not applied.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from checks import FAIL, NEEDS_REVIEW, PASS, verdict

from .runner import AttemptEval

REVIEWS_FILE = "reviews.json"
RUN_ID = re.compile(r"^q(\d{1,2})_r(\d{1,3})$")


class ReviewError(Exception):
    """reviews.json is malformed: fail loudly, a sign-off must never be guessed."""


@dataclass(frozen=True)
class Review:
    qid: int
    run: int
    ok: bool
    reason: str
    reviewer: str = ""
    date: str = ""

    @property
    def run_id(self) -> str:
        return run_id(self.qid, self.run)


def run_id(qid: int, run: int) -> str:
    return f"q{qid:02d}_r{run:02d}"


def load_reviews(path: Path) -> dict[tuple[int, int], Review]:
    path = Path(path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ReviewError(f"{path}: not valid JSON ({e})") from e
    if not isinstance(data, dict):
        raise ReviewError(f"{path}: expected an object of run id -> review")
    out = {}
    for key, v in data.items():
        m = RUN_ID.match(key.strip().lower())
        if not m:
            raise ReviewError(f"{path}: {key!r} is not a run id like 'q08_r03'")
        if not isinstance(v, dict) or not isinstance(v.get("ok"), bool):
            raise ReviewError(f"{path}: {key}: needs \"ok\": true or false")
        reason = v.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ReviewError(f"{path}: {key}: needs a non-empty \"reason\"")
        r = Review(int(m.group(1)), int(m.group(2)), v["ok"], reason.strip(),
                   str(v.get("reviewer", "")), str(v.get("date", "")))
        if (r.qid, r.run) in out:
            raise ReviewError(f"{path}: {r.run_id} reviewed twice")
        out[(r.qid, r.run)] = r
    return out


@dataclass
class AppliedReview:
    review: Review
    checks: list = field(default_factory=list)   # check names resolved
    before: str = ""                            # run verdict before
    after: str = ""                             # run verdict after
    was: list = field(default_factory=list)     # the disagreement text that was resolved


def apply_reviews(evals: list[AttemptEval], reviews: dict) -> tuple[list[AppliedReview], list[str]]:
    """Resolve NEEDS_REVIEW results in place. -> (applied, warnings about unused reviews)"""
    applied, warnings, seen = [], [], set()
    for a in evals:
        key = (a.attempt.qid, a.attempt.run)
        rv = reviews.get(key)
        if rv is None:
            continue
        seen.add(key)
        idx = [i for i, r in enumerate(a.results) if r.status == NEEDS_REVIEW]
        if not idx:
            warnings.append(f"review {rv.run_id} not applied: that run has nothing to review "
                            f"(verdict {a.verdict})")
            continue
        who = f" by {rv.reviewer}" if rv.reviewer else ""
        ap = AppliedReview(rv, before=a.verdict)
        for i in idx:
            r = a.results[i]
            ap.checks.append(r.check)
            ap.was.append(r.detail)
            a.results[i] = replace(r, status=PASS if rv.ok else FAIL,
                                   detail=f"resolved by human{who}: {'OK' if rv.ok else 'not OK'} - {rv.reason} "
                                          f"| was: {r.detail}")
        if a.evaluated is not None:
            a.evaluated.results = a.results
        a.verdict = verdict(a.results)
        ap.after = a.verdict
        applied.append(ap)
    for key, rv in reviews.items():
        if key not in seen:
            warnings.append(f"review {rv.run_id} not applied: no such run in this recording")
    return applied, warnings


def pending(evals: list[AttemptEval]) -> list[AttemptEval]:
    """Runs that still have an unresolved NEEDS_REVIEW."""
    return [a for a in evals if any(r.status == NEEDS_REVIEW for r in a.results)]
