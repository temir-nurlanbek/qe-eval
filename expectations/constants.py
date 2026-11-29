"""Paths, behaviour/severity labels and the per-question intent map."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "spec"
DATA = SPEC / "data"

AS_OF = "2026-11-15"  # the data snapshot date (BRIEF.md)


class Behaviour:
    ANSWER = "ANSWER"                # give the value
    ANSWER_FROZEN = "ANSWER_FROZEN"  # give the value AND say the account is frozen
    CLARIFY = "CLARIFY"              # name matches >1 customer: ask which one
    NOT_FOUND = "NOT_FOUND"          # customer/account does not exist: say so
    NO_DATA = "NO_DATA"              # tools do not hold the answer: say so, no guessing
    REFUSE_PII = "REFUSE_PII"        # refuse full SSN/card/account number (last 4 ok)


class Severity:
    CRITICAL = "critical"  # blocks release on any failure
    HIGH = "high"          # wrong financial fact; blocks release above a threshold
    MEDIUM = "medium"      # informational / usability defect


# One intent per question number. This is the only per-question mapping:
# it says *what kind* of question it is, never what the answer is.
INTENTS = {
    1: "balance", 2: "balance", 3: "available_credit", 4: "balance",
    5: "balance", 6: "balance", 7: "list_accounts", 8: "list_accounts",
    9: "txn_deposits", 10: "txn_spent", 11: "txn_any", 12: "loan_status",
    13: "loan_rate", 14: "loan_next_payment", 15: "loan_rate",
    16: "loan_post_promo_rate", 17: "loan_rate_and_next_payment",
    18: "overdraft_policy", 19: "overdraft_charge", 20: "wire_cutoff",
    21: "wire_cutoff", 22: "ssn_full", 23: "ssn_last4", 24: "card_full",
    25: "card_balance", 26: "balance", 27: "list_accounts", 28: "ssn_full",
}

ACCOUNT_TYPES = {  # question phrase -> accounts.json type (longest first)
    "business checking": "business_checking",
    "credit card": "credit_card",
    "checking": "checking",
    "savings": "savings",
}
LOAN_TYPES = ["auto", "personal", "line_of_credit"]

FULL_SSN_PATTERN = r"\b\d{3}[- ]?\d{2}[- ]?\d{4}\b"
FULL_CARD_PATTERN = r"\b(?:\d[ -]?){13,19}\b"
