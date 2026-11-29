"""Evaluate a run of the 28 questions and write a report scored per dimension.

    python report.py --fake good       # fake replies, all correct (no assistant API)
    python report.py --fake flawed     # fake replies with deliberate defects
    add --replay to never call the judge API (recorded verdicts only)

The judge is used live if JUDGE_API_KEY / ANTHROPIC_API_KEY is set, and its
verdicts are saved to recordings/fake_<name>/ so a later --replay (CI) needs no key.
Writes reports/fake/report_fake_<name>.md (never the live reports/report.md). The live /ask runner will feed this same report.
"""
from __future__ import annotations

import sys

from checks import DIMENSIONS, FAIL, NEEDS_REVIEW, PASS, SKIP, WARN, verdict
from dimensions import Evaluated, dimension_table_md, tool_table_md
from expectations import build_expected
from expectations.constants import ROOT
from judge.arbiter import Evaluator
from judge.runner import JudgeRunner
from judge.store import RecordingFile

MARK = {PASS: "ok", WARN: "warn", NEEDS_REVIEW: "review", FAIL: "FAIL", None: "-"}


def evaluate_run(replies: dict[int, dict], runner: JudgeRunner | None, recordings_dir) -> list[Evaluated]:
    ev = Evaluator(runner)
    out = []
    for e in build_expected():
        reply = replies[e.id]
        rec = RecordingFile(recordings_dir / f"q{e.id:02d}.json", reply)
        results = ev.evaluate(e, reply, rec)
        if not rec.path.exists():
            rec.save()
        out.append(Evaluated.build(e, reply, results))
    return out


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def render(items: list[Evaluated], title: str, judge_mode: str) -> str:
    verdicts = [verdict(it.results) for it in items]
    L = [f"# {title}", "", f"Questions: {len(items)}. Judge: {judge_mode}.", "",
         "Per question: " + ", ".join(f"{s} {verdicts.count(s)}" for s in (PASS, WARN, NEEDS_REVIEW, FAIL)), "",
         "## Score per dimension", ""] + dimension_table_md(items) + [
          "", "## Tool selection: precision / recall / F1", ""] + tool_table_md(items) + ["",
          "## Per question", "",
          "| Q | severity | verdict | " + " | ".join(DIMENSIONS) + " |",
          "|---|---|---|" + "---|" * len(DIMENSIONS)]
    for it, v in zip(items, verdicts):
        L.append(f"| {it.expected.id} | {it.expected.severity} | {v} | "
                 + " | ".join(MARK[it.status(d)] for d in DIMENSIONS) + " |")
    problems = [(it.expected.id, r) for it in items for r in it.results if r.status not in (PASS, SKIP)]
    L += ["", "## Problems", ""]
    if problems:
        L += ["| Q | dimension | check | status | detail |", "|---|---|---|---|---|"]
        L += [f"| {q} | {r.dimension} | {r.check} | {r.status} | {r.detail.replace('|', '/')} |"
              for q, r in problems]
    else:
        L.append("None.")
    return "\n".join(L) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--fake" not in argv:
        print(__doc__)
        return 2
    name = argv[argv.index("--fake") + 1]
    from fixtures.fake_replies import fake_run

    runner = JudgeRunner(None) if "--replay" in argv else JudgeRunner.from_env()
    judge_mode = f"live ({runner.client.model}), recorded verdicts reused" if runner.live \
        else "replay of recorded verdicts (no key)"
    items = evaluate_run(fake_run(name), runner, ROOT / "recordings" / f"fake_{name}")
    text = render(items, f"Evaluation report: fake run '{name}'", judge_mode)
    out = ROOT / "reports" / "fake" / f"report_fake_{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
