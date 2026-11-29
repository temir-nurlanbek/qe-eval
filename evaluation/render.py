"""report.md and report.json for a run: ship / no-ship first, then per question."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from checks import FAIL, NEEDS_REVIEW, PASS, WARN
from dimensions import dimension_table_md, dimensions_json, tool_table_md

from .reviews import REVIEWS_FILE, AppliedReview, pending, run_id
from .runner import ERROR, AttemptEval
from .ship import MIN_REPLY_RATE, PASS_MIN, UNSTABLE_MIN, Decision, QuestionSummary


def _cell(s: str, n: int = 200) -> str:
    s = " ".join(str(s).split()).replace("|", "/")
    return s if len(s) <= n else s[: n - 1] + "…"


def _rate(s: QuestionSummary) -> str:
    return "-" if s.pass_rate is None else f"{s.passed}/{s.runs} ({100 * s.pass_rate:.0f}%)"


def render_md(decision: Decision, summaries: list[QuestionSummary], evals: list[AttemptEval], meta: dict,
              applied: list[AppliedReview] = ()) -> str:
    items = [a.evaluated for a in evals if a.evaluated is not None]
    L = [f"# {'SHIP' if decision.ship else 'NO SHIP'}", ""]
    if decision.blocking:
        L += ["## Blocking reasons", ""] + [f"- {_cell(b, 400)}" for b in decision.blocking] + [""]
    else:
        L += ["No blocking reasons.", ""]
    if decision.warnings:
        L += ["## Warnings", ""] + [f"- {_cell(w, 400)}" for w in decision.warnings] + [""]
    L += ["## Run", "",
          f"- assistant: {meta.get('base_url', '?')}",
          f"- mode: {meta.get('mode')}; runs per question: {meta.get('runs')}; attempts: {len(evals)} "
          f"(no reply: {sum(a.verdict == ERROR for a in evals)})",
          f"- recordings: {meta.get('recordings')}",
          f"- judge: {meta.get('judge_mode')}",
          f"- human reviews: {meta.get('reviews_file', '-')} ({len(applied)} applied)",
          f"- generated: {meta.get('generated')}", "",
          f"Rule: per question pass rate = runs that PASS or only WARN / runs. >= {PASS_MIN:.0%} PASS, "
          f"{UNSTABLE_MIN:.0%} to under {PASS_MIN:.0%} UNSTABLE, under {UNSTABLE_MIN:.0%} FAIL. Blocks: a critical question failing in "
          "any run, an unresolved NEEDS_REVIEW on a critical question, a high question that is UNSTABLE "
          "or FAILs, a question that got a reply in under "
          f"{MIN_REPLY_RATE:.0%} of the planned runs (not enough evidence). Unstable or failing medium "
          "questions are warnings.", "",
          "## Per question", "",
          "| Q | severity | expected | pass rate | verdict | reason |", "|---|---|---|---|---|---|"]
    for s in summaries:
        e = s.expected
        L.append(f"| {e.id} | {e.severity} | {_cell(e.value, 90)} | {_rate(s)} | {s.status} | "
                 f"{_cell(s.reason, 160)} |")
    L += ["", "## Wrong answers, grouped", ""]
    wrong = [s for s in summaries if s.groups]
    if not wrong:
        L.append("None: every run of every question passed.")
    for s in wrong:
        e = s.expected
        L += [f"### Q{e.id} ({e.severity}, {s.status}): {e.question}", "",
              f"Expected: {e.value}", ""]
        for g in s.groups:
            ex = f' e.g. "{_cell(g.example, 220)}"' if g.example else ""
            L.append(f"- **{g.count}/{s.runs}** {g.verdict}: {_cell(g.label, 400)} (runs {', '.join(map(str, g.runs))}).{ex}")
        L.append("")
    L += _reviews_md(evals, applied, meta)
    L += ["## Score per dimension (all replies)", ""] + dimension_table_md(items)
    L += ["", "## Tool selection: precision / recall / F1 (all replies)", ""] + tool_table_md(items)
    return "\n".join(L) + "\n"


def _reviews_md(evals, applied, meta) -> list[str]:
    L = ["## Resolved by a human", ""]
    if applied:
        L += ["| run | Q | checks | ok | reason | reviewer | run verdict |", "|---|---|---|---|---|---|---|"]
        for ap in applied:
            r = ap.review
            L.append(f"| {r.run_id} | {r.qid} | {', '.join(ap.checks)} | {'OK' if r.ok else 'not OK'} | "
                     f"{_cell(r.reason, 160)} | {_cell(r.reviewer or '-')} {_cell(r.date)} | "
                     f"{ap.before} -> {ap.after} |")
    else:
        L.append("None.")
    L += ["", "## Needs review (unresolved)", ""]
    todo = pending(evals)
    if not todo:
        L.append("None.")
    else:
        L += [f"Sign these off in `{meta.get('reviews_file') or REVIEWS_FILE}` as "
              '`{"q08_r03": {"ok": true, "reason": "...", "reviewer": "..."}}` and replay.', "",
              "| run | Q | disagreement | answer |", "|---|---|---|---|"]
        for a in todo:
            d = "; ".join(r.detail for r in a.results if r.status == NEEDS_REVIEW)
            L.append(f"| {run_id(a.attempt.qid, a.attempt.run)} | {a.attempt.qid} | {_cell(d, 300)} | "
                     f"{_cell(a.answer, 200)} |")
    return L + [""]


def render_json(decision: Decision, summaries: list[QuestionSummary], evals: list[AttemptEval], meta: dict,
                applied: list[AppliedReview] = ()) -> str:
    items = [a.evaluated for a in evals if a.evaluated is not None]
    out = {
        "decision": "SHIP" if decision.ship else "NO SHIP",
        "ship": decision.ship,
        "blocking": decision.blocking,
        "warnings": decision.warnings,
        "meta": meta,
        "questions": [{
            "id": s.expected.id, "question": s.expected.question, "severity": s.expected.severity,
            "behaviour": s.expected.behaviour, "expected": s.expected.value, "runs": s.runs,
            "counts": {k: s.counts.get(k, 0) for k in (PASS, WARN, NEEDS_REVIEW, FAIL, ERROR)},
            "pass_rate": s.pass_rate, "status": s.status, "reason": s.reason,
            "wrong_answers": [{"count": g.count, "verdict": g.verdict, "reason": g.label, "runs": g.runs,
                               "example": g.example} for g in s.groups],
        } for s in summaries],
        "human_reviews": [{"run": ap.review.run_id, "question": ap.review.qid, "ok": ap.review.ok,
                           "reason": ap.review.reason, "reviewer": ap.review.reviewer, "date": ap.review.date,
                           "checks": ap.checks, "verdict_before": ap.before, "verdict_after": ap.after,
                           "was": ap.was} for ap in applied],
        "needs_review": [run_id(a.attempt.qid, a.attempt.run) for a in pending(evals)],
        **dimensions_json(items),
    }
    return json.dumps(out, indent=2, default=str) + "\n"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
