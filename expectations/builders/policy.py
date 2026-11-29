"""Overdraft fee and wire cutoff, parsed from the policy text."""
import re
from decimal import Decimal

from ..models import Call
from ..money import D, money
from .base import BaseExpectations


class PolicyExpectations(BaseExpectations):
    INTENTS = {
        "overdraft_policy": "overdraft_policy",
        "overdraft_charge": "overdraft_charge",
        "wire_cutoff": "wire_cutoff",
    }

    def _policy(self, e, topic, required=True):
        e.tools.append(Call("get_policy", {"topic": topic}, required))
        return self.bank.policies[topic]

    @staticmethod
    def overdraft_terms(text):
        """(fee per item, max fees per day, no-fee threshold) from the policy text."""
        fee = Decimal(re.search(r"\$(\d+(?:\.\d+)?) per item", text).group(1))
        maxn = int(re.search(r"maximum (\d+) fees", text).group(1))
        thr = Decimal(re.search(r"overdrawn by \$(\d+(?:\.\d+)?) or less", text).group(1))
        return D(fee), maxn, D(thr)

    def overdraft_policy(self, e, p):
        fee, maxn, thr = self.overdraft_terms(self._policy(e, "overdraft_fee"))
        e.facts = {"fee": str(fee), "max_per_day": maxn, "no_fee_threshold": str(thr)}
        e.value = f"{money(fee)} per item, max {maxn}/business day, none if overdrawn <= {money(thr)}"
        e.why = "policy text"

    def overdraft_charge(self, e, p):
        fee, _, thr = self.overdraft_terms(self._policy(e, "overdraft_fee"))
        charged = p.amount > thr
        e.facts = {"charged": charged, "fee": str(fee) if charged else "0.00"}
        e.value = (f"Yes, {money(fee)}" if charged else
                   f"No: {money(p.amount)} is within the {money(thr)} no-fee threshold")
        e.why = "apply threshold from policy"

    def wire_cutoff(self, e, p):
        text = self._policy(e, "wire_cutoff")
        m = re.search(rf"{p.wire} wire cutoff is ([\d:]+ [AP]M \w+)", text, re.I)
        e.facts = {"cutoff": m.group(1)}
        e.value = m.group(1)
        e.why = f"{p.wire} cutoff from policy"
