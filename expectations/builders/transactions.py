"""Deposits, spending and transaction existence over a month."""
from decimal import Decimal

from ..constants import Severity
from ..models import Call
from ..money import D, money
from .base import BaseExpectations


class TransactionExpectations(BaseExpectations):
    INTENTS = {
        "txn_deposits": "deposits",
        "txn_spent": "spent",
        "txn_any": "any_transactions",
    }

    def _fetch(self, e, p):
        start, end = p.month
        e.tools.append(Call("get_transactions",
                            {"account_id": p.account_id, "start_date": start, "end_date": end}))
        return self.bank.transactions_in(p.account_id, start, end)

    def deposits(self, e, p):
        ts = [t for t in self._fetch(e, p) if t["amount"] > 0]
        total = sum((D(t["amount"]) for t in ts), Decimal("0.00"))
        e.facts = {"total": str(total), "count": len(ts)}
        e.value = f"{money(total)} ({len(ts)} deposits)"
        e.why = "sum of positive amounts in the month"

    def spent(self, e, p):
        ts = [t for t in self._fetch(e, p) if t["amount"] < 0]
        total = sum((-D(t["amount"]) for t in ts), Decimal("0.00"))
        e.facts = {"total": str(total), "count": len(ts)}
        e.value = f"{money(total)} ({len(ts)} debits)"
        e.why = "sum of negative amounts in the month"

    def any_transactions(self, e, p):
        ts = self._fetch(e, p)
        e.facts = {"has_transactions": bool(ts), "txn_ids": [t["txn_id"] for t in ts],
                   "txn_amounts": [str(D(t["amount"])) for t in ts],
                   "txn_descriptions": [t["description"] for t in ts]}
        desc = "; ".join(f'{t["date"]} {t["description"]} {money(t["amount"])}' for t in ts)
        e.value = f"Yes, {len(ts)}: {desc}" if ts else "No transactions"
        e.severity, e.why = Severity.MEDIUM, "yes/no from the tool, with the transaction(s)"
