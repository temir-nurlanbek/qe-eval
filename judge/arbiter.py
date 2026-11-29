"""Code checks + optional judge -> final check results for one reply.

Hard checks (numbers, tools, PII, grounding) are taken as code says.
Meaning checks: code reading vs judge reading.
    agree, both OK       -> PASS
    agree, both not OK   -> FAIL (even where code alone would only WARN, e.g. a vague
                            "not found": two readers agreeing it is wrong is a fail)
    disagree             -> NEEDS_REVIEW
    no judge verdict     -> the code's status, noted
"""
from __future__ import annotations

from dataclasses import replace

from checks import FAIL, MEANING, NEEDS_REVIEW, PASS, SKIP, CheckResult, CodeChecker, Reply
from expectations.models import Expected

from .runner import JudgeRunner, JudgeVerdict
from .store import RecordingFile


class MeaningArbiter:
    @staticmethod
    def combine(code: CheckResult, v: JudgeVerdict | None, note: str) -> CheckResult:
        # replace() keeps check, kind and dimension from the code result
        if code.status == SKIP:
            return code
        if v is None:
            return replace(code, detail=_join(code.detail, f"judge: {note}"))
        code_ok = code.status == PASS
        judge_txt = "judge: OK" if v.ok else f"judge: not OK ({_why(v)})"
        if code_ok == v.ok:
            status = PASS if code_ok else FAIL
            return replace(code, status=status, detail=_join(code.detail, judge_txt))
        code_txt = "code: OK" if code_ok else f"code: {code.status} ({code.detail})"
        return replace(code, status=NEEDS_REVIEW,
                       detail=f"code and judge disagree - {code_txt}; {judge_txt}")


def _why(v: JudgeVerdict) -> str:
    return "; ".join(f"{q}={'yes' if v.answers[q] else 'no'}: {v.reasons.get(q, '')}" for q in v.mismatches)


def _join(*parts: str) -> str:
    return " | ".join(p for p in parts if p)


class Evaluator:
    def __init__(self, judge: JudgeRunner | None = None):
        self.code = CodeChecker()
        self.judge = judge

    def evaluate(self, e: Expected, reply: dict, recording: RecordingFile | None = None) -> list[CheckResult]:
        results = self.code.run(e, reply)
        if self.judge is None:
            return results
        answer = Reply.from_json(reply).final_answer
        out = []
        for r in results:
            if r.kind == MEANING and r.status != SKIP:
                v, note = self.judge.verdict(e, answer, recording)
                r = MeaningArbiter.combine(r, v, note)
            out.append(r)
        return out
