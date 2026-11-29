"""Ties it together: question -> intent -> the builder that handles it."""
from __future__ import annotations

from .bank import Bank
from .builders import ALL_BUILDERS
from .constants import INTENTS
from .models import Expected
from .questions import QuestionLoader, QuestionParser
from .resolver import CustomerResolver


class ExpectationEngine:
    def __init__(self, bank: Bank | None = None, loader: QuestionLoader | None = None):
        self.bank = bank or Bank()
        self.loader = loader or QuestionLoader()
        self.parser = QuestionParser(self.bank.customer_names)
        resolver = CustomerResolver(self.bank)
        self.handlers = {}
        for cls in ALL_BUILDERS:
            builder = cls(self.bank, resolver)
            for intent, method in builder.handlers().items():
                assert intent not in self.handlers, f"intent {intent} handled twice"
                self.handlers[intent] = method
        missing = set(INTENTS.values()) - set(self.handlers)
        assert not missing, f"no builder for intents: {missing}"

    def build_one(self, n: int, question: str) -> Expected:
        intent = INTENTS[n]
        e = Expected(n, question, intent)
        self.handlers[intent](e, self.parser.parse(question))
        return e

    def build_all(self) -> list[Expected]:
        return [self.build_one(n, q) for n, q in sorted(self.loader.load().items())]


def build_expected() -> list[Expected]:
    return ExpectationEngine().build_all()
