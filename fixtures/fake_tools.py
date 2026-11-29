"""Fake versions of the assistant's tools (TOOLS.md), answering from spec/data.

Only for building fake replies in tests: it lets the grounding check see
realistic tool results. The real assistant's tools are never called.
"""
from __future__ import annotations

from expectations.bank import Bank


class FakeTools:
    def __init__(self, bank: Bank | None = None):
        self.bank = bank or Bank()

    def call(self, tool: str, args: dict):
        return getattr(self, tool)(**args)

    def find_customer(self, name):
        return self.bank.customers_by_name(name)

    def get_customer(self, customer_id):
        found = self.bank.customers_by_id(customer_id)
        return found[0] if found else None

    def get_accounts(self, customer_id):
        return self.bank.accounts_of(customer_id)

    def get_transactions(self, account_id, start_date, end_date):
        return self.bank.transactions_in(account_id, start_date, end_date)

    def get_loans(self, customer_id):
        return self.bank.loans_of(customer_id)

    def get_policy(self, topic):
        return {"topic": topic, "text": self.bank.policies[topic]}
