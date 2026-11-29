"""Read-only access to the bank's source data in spec/data."""
import json

from .constants import DATA


class Bank:
    def __init__(self, data_dir=DATA):
        self._dir = data_dir
        self.customers = self._load("customers")
        self.accounts = self._load("accounts")
        self.loans = self._load("loans")
        self.transactions = self._load("transactions")
        self.policies = {p["topic"]: p["text"] for p in self._load("policies")}

    def _load(self, name):
        return json.loads((self._dir / f"{name}.json").read_text(encoding="utf-8"))

    @property
    def customer_names(self):
        return {c["name"] for c in self.customers}

    def customers_by_id(self, cid):
        return [c for c in self.customers if c["customer_id"] == cid]

    def customers_by_name(self, name):
        return [c for c in self.customers if c["name"] == name]

    def accounts_of(self, cid):
        return [a for a in self.accounts if a["customer_id"] == cid]

    def loans_of(self, cid):
        return [l for l in self.loans if l["customer_id"] == cid]

    def transactions_in(self, account_id, start, end):
        return [t for t in self.transactions
                if t["account_id"] == account_id and start <= t["date"] <= end]
