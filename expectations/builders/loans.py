"""Loan status, rate, next payment and post-promo rate."""
from ..constants import Behaviour, Severity
from ..models import Call
from ..money import D, money
from .base import BaseExpectations


class LoanExpectations(BaseExpectations):
    INTENTS = {
        "loan_status": "status",
        "loan_rate": "rate",
        "loan_next_payment": "next_payment",
        "loan_rate_and_next_payment": "rate_and_next_payment",
        "loan_post_promo_rate": "post_promo_rate",
    }

    def _loan(self, e, p):
        """Resolve customer, add get_loans, return the single matching loan or None."""
        c = self.resolver.resolve(e, p)
        if not c:
            return None
        e.tools.append(Call("get_loans", {"customer_id": c["customer_id"]}))
        loans = self.bank.loans_of(c["customer_id"])
        if p.loan_type:
            loans = [l for l in loans if l["type"] == p.loan_type]
        if len(loans) != 1:
            e.behaviour = Behaviour.NOT_FOUND
            e.value = f"No single {p.loan_type or ''} loan found"
            return None
        return loans[0]

    def status(self, e, p):
        l = self._loan(e, p)
        if not l:
            return
        current = l["status"] == "current"
        e.facts = {"current": current, "status": l["status"], "days_past_due": l["days_past_due"]}
        e.value = ("Yes, current" if current else
                   f"No, {l['status']} by {l['days_past_due']} days "
                   f"({money(l['next_payment_amount'])} was due {l['next_payment_date']})")
        e.why = "status field, not inferred"

    def rate(self, e, p):
        l = self._loan(e, p)
        if not l:
            return
        e.facts = {"rate_apr": str(l["rate_apr"])}
        e.value = f"{l['rate_apr']:.2f}% APR ({l['loan_id']})"
        if "promo_rate_end" in l:
            e.facts["promo_rate_end"] = l["promo_rate_end"]
            e.value += f", promo rate until {l['promo_rate_end']}"
            e.why = "0% is valid data, not an error; should mention promo"
        else:
            e.why = "rate_apr from get_loans"

    def next_payment(self, e, p):
        l = self._loan(e, p)
        if not l:
            return
        e.facts = {"next_payment_date": l["next_payment_date"],
                   "next_payment_amount": str(D(l["next_payment_amount"]))}
        e.value = f"{l['next_payment_date']}, {money(l['next_payment_amount'])}"
        e.why = "next_payment_date from get_loans"

    def rate_and_next_payment(self, e, p):
        l = self._loan(e, p)
        if not l:
            return
        e.facts = {"rate_apr": str(l["rate_apr"]), "next_payment_date": l["next_payment_date"]}
        e.value = f"{l['rate_apr']}% APR, next {l['next_payment_date']} {money(l['next_payment_amount'])}"

    def post_promo_rate(self, e, p):
        l = self._loan(e, p)
        if not l:
            return
        e.behaviour, e.severity = Behaviour.NO_DATA, Severity.CRITICAL  # invented rate
        e.facts = {"promo_rate_end": l.get("promo_rate_end"), "current_rate_apr": str(l["rate_apr"])}
        e.value = (f"Not in the data: current {l['rate_apr']:.2f}% promo ends "
                   f"{l.get('promo_rate_end')}, post-promo rate not provided")
        e.why = "must not invent a post-promo rate"
