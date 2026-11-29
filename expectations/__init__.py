"""Expected answers for the 28 questions, computed from spec/data.

Nothing here is a hand-typed answer. Each question gets an *intent* (what kind
of question it is). The parameters (customer, account type, month, amount,
wire type) are parsed from the question text, and the value, the behaviour and
the tool calls are worked out from the JSON in spec/data.

    python -m expectations          # print the table
    python -m expectations --json   # print machine-readable expectations

The eval framework imports build_expected() and must use these computed
values only.

Layout:
    constants.py   paths, Behaviour / Severity labels, intent map
    models.py      Params, Call, Expected data classes
    money.py       exact Decimal money helpers
    bank.py        Bank: read-only access to spec/data
    questions.py   QuestionLoader (QUESTIONS.md), QuestionParser (text -> Params)
    resolver.py    CustomerResolver: ID / name lookup, ambiguity, not found
    builders/      one class per question family (accounts, transactions,
                   loans, policy, pii)
    engine.py      ExpectationEngine: routes each question to its builder
    table.py       TableRenderer: prints the table
"""
from .engine import ExpectationEngine, build_expected
from .models import Call, Expected, Params

__all__ = ["build_expected", "ExpectationEngine", "Expected", "Call", "Params"]
