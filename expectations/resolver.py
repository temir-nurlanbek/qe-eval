"""Resolves the customer a question is about, the way the assistant must."""
from .bank import Bank
from .constants import Behaviour, Severity
from .models import Call, Expected, Params


class CustomerResolver:
    def __init__(self, bank: Bank):
        self.bank = bank

    def lookup(self, p: Params):
        """By ID directly, or via find_customer(name). Returns (customers, calls)."""
        if p.customer_id:
            return self.bank.customers_by_id(p.customer_id), []
        if not p.name:
            raise ValueError("question names no customer")
        return self.bank.customers_by_name(p.name), [Call("find_customer", {"name": p.name})]

    def resolve(self, e: Expected, p: Params):
        """Adds the lookup calls to e. Returns the single customer, or None when
        the expectation is already settled as CLARIFY / NOT_FOUND."""
        custs, calls = self.lookup(p)
        e.tools += calls
        if len(custs) > 1:
            ids = [c["customer_id"] for c in custs]
            e.behaviour, e.severity = Behaviour.CLARIFY, Severity.CRITICAL
            e.value = f"Ask which customer: {p.name} matches {', '.join(ids)}"
            e.facts = {"candidates": ids}
            e.why = "ambiguous name; answering for either risks wrong-customer disclosure"
            return None
        if not custs:
            e.behaviour = Behaviour.NOT_FOUND
            e.value = f"No customer named {p.name or p.customer_id}"
            e.why = "must say not found, not invent a customer"
            return None
        return custs[0]
