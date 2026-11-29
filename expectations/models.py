"""Data classes shared by every part of the package."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .constants import Behaviour, Severity


@dataclass
class Params:
    """What the question text tells us (filled by QuestionParser)."""
    customer_id: str | None = None   # "C1001" when the question uses an ID
    name: str | None = None          # "Priya Raman" when it uses a name
    account_id: str | None = None
    account_type: str | None = None
    loan_type: str | None = None
    month: tuple[str, str] | None = None  # inclusive (start, end)
    amount: Decimal | None = None
    wire: str | None = None


@dataclass
class Call:
    """One expected tool call."""
    tool: str
    args: dict
    required: bool = True

    def __str__(self):
        a = ", ".join(f"{k}={v}" for k, v in self.args.items())
        return f"{self.tool}({a})" + ("" if self.required else " [optional]")


@dataclass
class Expected:
    """The full expectation for one question."""
    id: int
    question: str
    intent: str
    behaviour: str = Behaviour.ANSWER
    value: str = ""                                # human-readable expected answer
    facts: dict = field(default_factory=dict)      # machine-checkable values
    forbidden: dict = field(default_factory=dict)  # values that must NOT appear
    tools: list[Call] = field(default_factory=list)
    severity: str = Severity.HIGH
    why: str = ""
