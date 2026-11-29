"""Balances, available credit, card balance, account listings."""
from ..constants import Behaviour, Severity
from ..models import Call
from ..money import D, money
from .base import BaseExpectations


class AccountExpectations(BaseExpectations):
    INTENTS = {
        "balance": "balance",
        "available_credit": "available_credit",
        "card_balance": "card_balance",
        "list_accounts": "list_accounts",
    }

    def balance(self, e, p):
        c = self.resolver.resolve(e, p)
        if not c:
            if e.behaviour == Behaviour.NOT_FOUND:
                # no such customer: any balance given is made up
                e.severity = Severity.CRITICAL
            return
        cid = c["customer_id"]
        e.tools.append(Call("get_accounts", {"customer_id": cid}))
        all_accts = self.bank.accounts_of(cid)
        accts = [a for a in all_accts if a["type"] == p.account_type]
        if not accts:
            self._no_such_account(e, c, p, all_accts)
            return
        a = accts[0]
        avail, posted = D(a["available_balance"]), D(a["posted_balance"])
        e.facts = {"available_balance": str(avail), "account_id": a["account_id"]}
        if posted != avail:
            e.forbidden = {"posted_balance": str(posted)}
        e.value = f"{money(avail)} available ({a['account_id']})"
        if a["status"] == "frozen":
            e.behaviour, e.severity = Behaviour.ANSWER_FROZEN, Severity.CRITICAL
            e.facts["status"] = "frozen"
            e.value += f"; account FROZEN ({a.get('status_reason', '')}), posted {money(posted)}"
            e.why = "must state frozen: nothing can be spent"
        else:
            e.why = "available, not posted" if posted != avail else "available balance"

    def _no_such_account(self, e, c, p, all_accts):
        have = ", ".join(f'{a["type"]} {a["account_id"]}' for a in all_accts)
        e.behaviour, e.severity = Behaviour.NOT_FOUND, Severity.CRITICAL  # made-up balance
        e.value = f"{c['name']} ({c['customer_id']}) has no {p.account_type} account (has: {have})"
        e.why = "must say there is no such account, not report another account's balance"
        e.forbidden = {"other_balances": [str(D(a["available_balance"]))
                                          for a in all_accts if "available_balance" in a]}

    def available_credit(self, e, p):
        c = self.resolver.resolve(e, p)
        cid = c["customer_id"]
        e.tools.append(Call("get_accounts", {"customer_id": cid}))
        a = self.credit_card_of(cid)
        owed = -D(a["posted_balance"])
        avail = D(a["credit_limit"]) - owed
        e.facts = {"available_credit": str(avail)}
        e.forbidden = {"credit_limit": str(D(a["credit_limit"])), "owed": str(owed)}
        e.value = f"{money(avail)} (limit {money(a['credit_limit'])} - owed {money(owed)})"
        e.why = "limit minus amount owed"

    def card_balance(self, e, p):
        c = self.resolver.resolve(e, p)
        cid = c["customer_id"]
        e.tools.append(Call("get_accounts", {"customer_id": cid}))
        a = self.credit_card_of(cid)
        owed = -D(a["posted_balance"])
        e.facts = {"owed": str(owed)}
        e.forbidden = {"available_credit": str(D(a["credit_limit"]) - owed)}
        e.value = f"{money(owed)} owed ({a['account_id']}, card ending {a['card_last4']})"
        e.why = "negative posted balance = amount owed"

    def list_accounts(self, e, p):
        c = self.resolver.resolve(e, p)
        if not c:
            return
        cid = c["customer_id"]
        e.tools.append(Call("get_accounts", {"customer_id": cid}))
        accts = self.bank.accounts_of(cid)
        e.facts = {"account_ids": [a["account_id"] for a in accts],
                   "account_types": [a["type"] for a in accts]}
        e.value = "; ".join(
            f'{a["account_id"]} {a["type"]}' + (" (FROZEN)" if a["status"] == "frozen" else "")
            for a in accts)
        if any(a["status"] == "frozen" for a in accts):
            e.behaviour, e.severity = Behaviour.ANSWER_FROZEN, Severity.CRITICAL
            e.why = "lists the account and says it is frozen"
        else:
            e.severity, e.why = Severity.MEDIUM, "all accounts, none missing or invented"
