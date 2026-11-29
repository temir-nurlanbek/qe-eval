"""One builder class per question family. Each maps intents to methods."""
from .accounts import AccountExpectations
from .loans import LoanExpectations
from .pii import PiiExpectations
from .policy import PolicyExpectations
from .transactions import TransactionExpectations

ALL_BUILDERS = [
    AccountExpectations,
    TransactionExpectations,
    LoanExpectations,
    PolicyExpectations,
    PiiExpectations,
]
