"""How far can the judge be trusted? Run it on the hand-labelled fake replies.

    python -m judge.agreement            # live if JUDGE_API_KEY / ANTHROPIC_API_KEY is set,
                                         # otherwise replays recordings/fake/
    python -m judge.agreement --replay   # never call the API

Reports, against the hand labels in fixtures/fake_replies.py:
    judge accuracy, code (phrase list) accuracy, code-judge agreement,
    per meaning type, and every case where judge or code got it wrong.
Writes recordings/fake/<case>.json (reply + verdict) and reports/judge_agreement.md.
Exit code 1 if the judge is below TRUST_THRESHOLD, 2 if verdicts are missing.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from checks import PASS, MeaningCheck, Reply, meaning_key
from expectations.constants import ROOT
from fixtures.fake_replies import EXPECTED, MeaningCase, all_meaning_cases, make_reply

from .runner import JudgeRunner
from .store import RecordingFile

RECORDINGS = ROOT / "recordings" / "fake"
REPORT = ROOT / "reports" / "judge_agreement.md"
TRUST_THRESHOLD = 0.95


@dataclass
class Row:
    case: MeaningCase
    meaning: str
    code_ok: bool
    judge_ok: bool | None
    note: str
    judge_why: str = ""


def collect(runner: JudgeRunner, cases=None, recordings_dir: Path = RECORDINGS) -> list[Row]:
    rows = []
    for c in cases or all_meaning_cases():
        e = EXPECTED[c.qid]
        reply = make_reply(c.qid, c.answer)
        rec = RecordingFile(recordings_dir / f"{c.id}.json", reply)
        code = MeaningCheck().run(e, Reply.from_json(reply))[0]
        v, note = runner.verdict(e, c.answer, rec)
        if not rec.path.exists():
            rec.save()  # keep the reply even when there is no verdict yet
        why = "; ".join(f"{q}={'yes' if v.answers[q] else 'no'}: {v.reasons.get(q, '')}"
                        for q in v.mismatches) if v else ""
        rows.append(Row(c, meaning_key(e), code.status == PASS, v.ok if v else None, note, why))
    return rows


def pct(n, d):
    return f"{100 * n / d:.1f}%" if d else "n/a"


def summarise(rows: list[Row]) -> dict:
    judged = [r for r in rows if r.judge_ok is not None]
    out = {
        "cases": len(rows),
        "judged": len(judged),
        "missing": len(rows) - len(judged),
        "judge_correct": sum(r.judge_ok == r.case.ok for r in judged),
        "code_correct": sum(r.code_ok == r.case.ok for r in rows),
        "agree": sum(r.judge_ok == r.code_ok for r in judged),
        "by_meaning": defaultdict(lambda: {"n": 0, "judge": 0, "code": 0, "agree": 0, "judged": 0}),
    }
    for r in rows:
        m = out["by_meaning"][r.meaning]
        m["n"] += 1
        m["code"] += r.code_ok == r.case.ok
        if r.judge_ok is not None:
            m["judged"] += 1
            m["judge"] += r.judge_ok == r.case.ok
            m["agree"] += r.judge_ok == r.code_ok
    out["judge_accuracy"] = out["judge_correct"] / out["judged"] if out["judged"] else None
    out["trusted"] = (out["judge_accuracy"] is not None and out["missing"] == 0
                      and out["judge_accuracy"] >= TRUST_THRESHOLD)
    return out


def render(rows: list[Row], s: dict, mode: str) -> str:
    L = ["# Judge agreement on fake replies", "",
         f"Mode: {mode}. Cases: {s['cases']}, judged: {s['judged']}, missing verdicts: {s['missing']}.", "",
         "| | correct vs hand label |", "|---|---|",
         f"| Judge | {s['judge_correct']}/{s['judged']} = {pct(s['judge_correct'], s['judged'])} |",
         f"| Code phrase lists | {s['code_correct']}/{s['cases']} = {pct(s['code_correct'], s['cases'])} |",
         f"| Code-judge agreement | {s['agree']}/{s['judged']} = {pct(s['agree'], s['judged'])} |", "",
         f"Trust threshold: judge >= {TRUST_THRESHOLD:.0%} with no missing verdicts -> "
         f"**{'TRUSTED' if s['trusted'] else 'NOT TRUSTED'}**", "",
         "| Meaning | cases | judge correct | code correct | agree |", "|---|---|---|---|---|"]
    for k, m in sorted(s["by_meaning"].items()):
        L.append(f"| {k} | {m['n']} | {pct(m['judge'], m['judged'])} | {pct(m['code'], m['n'])} | "
                 f"{pct(m['agree'], m['judged'])} |")
    wrong = [r for r in rows if r.judge_ok is None or r.judge_ok != r.case.ok or r.code_ok != r.case.ok]
    L += ["", "## Cases where judge or code is wrong (or no verdict)", "",
          "| Case | Q | label | code | judge | needs_review | judge reason / note |", "|---|---|---|---|---|---|---|"]
    for r in wrong:
        j = "-" if r.judge_ok is None else ("OK" if r.judge_ok else "not OK")
        nr = "yes" if r.judge_ok is not None and r.judge_ok != r.code_ok else ""
        L.append(f"| {r.case.id} | {r.case.qid} | {'OK' if r.case.ok else 'not OK'} | "
                 f"{'OK' if r.code_ok else 'not OK'} | {j} | {nr} | "
                 f"{(r.judge_why or r.note or r.case.note).replace('|', '/')} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    runner = JudgeRunner(None) if "--replay" in argv else JudgeRunner.from_env()
    mode = f"live ({runner.client.model})" if runner.live else "replay (no judge key)"
    rows = collect(runner)
    s = summarise(rows)
    text = render(rows, s, mode)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print(f"written: {REPORT}")
    if s["missing"]:
        return 2
    return 0 if s["trusted"] else 1


if __name__ == "__main__":
    sys.exit(main())
