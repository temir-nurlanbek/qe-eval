"""Common base for builders."""
from ..bank import Bank
from ..resolver import CustomerResolver


class BaseExpectations:
    # intent name -> method name; each subclass fills this in
    INTENTS: dict[str, str] = {}

    def __init__(self, bank: Bank, resolver: CustomerResolver):
        self.bank = bank
        self.resolver = resolver

    def handlers(self):
        return {intent: getattr(self, method) for intent, method in self.INTENTS.items()}

    def credit_card_of(self, cid):
        return next(a for a in self.bank.accounts_of(cid) if a["type"] == "credit_card")
