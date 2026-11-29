"""JudgeRunner: a recorded verdict if there is one, else a live call if there is a key."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field

from checks import meaning_key
from expectations.models import Expected

from .client import SYSTEM_PROMPT, AnthropicJudge, JudgeError, api_key_from_env
from .rubric import questions_for, rubric_version
from .store import RecordingFile


@dataclass
class JudgeVerdict:
    meaning: str
    answers: dict           # {question id: True/False}
    reasons: dict = field(default_factory=dict)
    mismatches: list = field(default_factory=list)  # ids answered against the requirement
    ok: bool = False
    model: str = ""
    rubric: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "JudgeVerdict":
        return cls(**d)


def cache_key(e: Expected, answer: str) -> str:
    payload = {"rubric": rubric_version(e, SYSTEM_PROMPT), "meaning": meaning_key(e),
               "question": e.question, "behaviour": e.behaviour, "value": e.value, "answer": answer}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


class JudgeRunner:
    def __init__(self, client=None):
        self.client = client  # None = replay only

    @classmethod
    def from_env(cls) -> "JudgeRunner":
        key = api_key_from_env()
        return cls(AnthropicJudge(key) if key else None)

    @property
    def live(self) -> bool:
        return self.client is not None

    def verdict(self, e: Expected, answer: str,
                recording: RecordingFile | None = None) -> tuple[JudgeVerdict | None, str]:
        """-> (verdict or None, where it came from / why there is none)"""
        questions = questions_for(e)
        if not questions:
            return None, "no meaning check for this question"
        key = cache_key(e, answer)
        if recording is not None and (rec := recording.get_verdict(key)):
            return JudgeVerdict.from_dict(rec), "recorded"
        if self.client is None:
            return None, "no recorded judge verdict and no judge key"
        try:
            answers, reasons, model = self.client.ask(e, answer, questions)
        except JudgeError as err:
            return None, f"judge error: {err}"
        mismatches = [q.id for q in questions if answers[q.id] != q.require_yes]
        v = JudgeVerdict(meaning_key(e), answers, reasons, mismatches, not mismatches,
                         model, rubric_version(e, SYSTEM_PROMPT))
        if recording is not None:
            recording.put_verdict(key, v.to_dict())
            recording.save()
        return v, "live"
