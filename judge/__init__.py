"""Optional LLM judge for MEANING only (yes/no answers, asked which customer,
refused, said frozen, said not found, said no data).

It never scores freely: for each reply it answers 3-5 fixed yes/no questions
(rubric.py), and code compares those answers with what the expected result
requires. Numbers, tools, PII and grounding stay code-only hard checks.

    rubric.py     fixed yes/no question sets per meaning type
    client.py     AnthropicJudge: one structured-output call per reply; key from env only
    store.py      RecordingFile: reply + judge verdicts saved together, for CI replay
    runner.py     JudgeRunner: recorded verdict first, live call only with a key
    arbiter.py    Evaluator: code checks + judge; code/judge disagreement -> NEEDS_REVIEW
    agreement.py  python -m judge.agreement: judge vs hand labels on the fake replies
"""
from .arbiter import Evaluator, MeaningArbiter
from .runner import JudgeRunner, JudgeVerdict
from .store import RecordingFile

__all__ = ["Evaluator", "MeaningArbiter", "JudgeRunner", "JudgeVerdict", "RecordingFile"]
