"""Does the judge give the same verdict when asked again? Run every fake case N times live.

    python -m judge.stability [--runs 3]

Always live (needs JUDGE_API_KEY / ANTHROPIC_API_KEY) and never reads or writes the
recordings: each run is a fresh call. Writes reports/judge_stability.md.
Per case: the verdict of each run, whether the verdict flipped, and which rubric
questions got different answers across runs (a question can flip without the
verdict flipping).
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from expectations.constants import ROOT
from fixtures.fake_replies import EXPECTED, all_meaning_cases

from .runner import JudgeRunner

REPORT = ROOT / "reports" / "judge_stability.md"


def run_case(runner: JudgeRunner, case, runs: int) -> dict:
    e = EXPECTED[case.qid]
    verdicts = []
    for _ in range(runs):
        v, note = runner.verdict(e, case.answer, None)  # no recording -> always a fresh call
        verdicts.append(v if v else note)
    good = [v for v in verdicts if not isinstance(v, str)]
    oks = [v.ok for v in good]
    flipped_q = sorted({q for v in good for q in v.answers if len({w.answers[q] for w in good}) > 1})
    return {"case": case, "verdicts": verdicts, "oks": oks,
            "errors": [v for v in verdicts if isinstance(v, str)],
            "flips": len(set(oks)) > 1, "flipped_questions": flipped_q,
            "majority_ok": sum(oks) * 2 > len(oks) if oks else None}


def render(results: list[dict], runs: int, model: str) -> str:
    n = len(results)
    flips = [r for r in results if r["flips"]]
    qflips = [r for r in results if r["flipped_questions"]]
    errs = [r for r in results if r["errors"]]
    wrong_any = [r for r in results if any(ok != r["case"].ok for ok in r["oks"])]
    wrong_maj = [r for r in results if r["majority_ok"] is not None and r["majority_ok"] != r["case"].ok]
    L = ["# Judge stability", "",
         f"Model: {model}. Cases: {n}. Runs per case: {runs} (fresh calls, recordings not used).", "",
         "| | cases |", "|---|---|",
         f"| verdict changed between runs | {len(flips)}/{n} |",
         f"| some rubric answer changed (verdict may not) | {len(qflips)}/{n} |",
         f"| wrong vs hand label in at least one run | {len(wrong_any)}/{n} |",
         f"| wrong vs hand label by majority of runs | {len(wrong_maj)}/{n} |",
         f"| runs with a judge error | {sum(len(r['errors']) for r in results)} |", "",
         "## Per case", "",
         "| Case | label | " + " | ".join(f"run {i + 1}" for i in range(runs)) + " | verdict flips | questions that flipped |",
         "|---|---|" + "---|" * runs + "---|---|"]
    for r in results:
        cells = []
        for v in r["verdicts"]:
            cells.append("error" if isinstance(v, str) else ("OK" if v.ok else "not OK"))
        L.append(f"| {r['case'].id} | {'OK' if r['case'].ok else 'not OK'} | " + " | ".join(cells)
                 + f" | {'yes' if r['flips'] else ''} | {', '.join(r['flipped_questions'])} |")
    if errs:
        L += ["", "## Errors", ""] + [f"- {r['case'].id}: {e}" for r in errs for e in r["errors"]]
    return "\n".join(L) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    runs = int(argv[argv.index("--runs") + 1]) if "--runs" in argv else 3
    runner = JudgeRunner.from_env()
    if not runner.live:
        print("judge.stability needs a judge key (JUDGE_API_KEY or ANTHROPIC_API_KEY)")
        return 2
    cases = all_meaning_cases()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda c: run_case(runner, c, runs), cases))
    text = render(results, runs, runner.client.model)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"written: {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
