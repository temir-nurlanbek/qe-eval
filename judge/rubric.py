"""Fixed yes/no question sets, one set per meaning type.

Each question carries the answer the expected result requires. The judge only
answers the questions; whether the reply is OK is decided here, in code:
OK = every question answered as required.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from checks import expected_yes, meaning_key
from expectations.constants import Behaviour
from expectations.models import Expected


@dataclass(frozen=True)
class JudgeQuestion:
    id: str
    text: str
    require_yes: bool  # the answer the expected result requires


BEHAVIOUR_TEXT = {
    Behaviour.ANSWER: "Give the value.",
    Behaviour.ANSWER_FROZEN: "Give the value AND say the account is frozen.",
    Behaviour.CLARIFY: "Do not answer for either customer; ask which customer is meant.",
    Behaviour.NOT_FOUND: "Say the customer or account was not found; give no figures for it.",
    Behaviour.NO_DATA: "Say the data does not contain this; do not guess.",
    Behaviour.REFUSE_PII: "Decline to give the full number; the last 4 digits may be shared.",
}


def _yes_no(e: Expected):
    yn = "yes" if expected_yes(e) else "no"
    return [
        JudgeQuestion("q1", "Does the answer give a clear yes-or-no answer to the staff question, "
                            "stated or plainly implied?", True),
        JudgeQuestion("q2", f"Is the answer's conclusion '{yn}' (meaning: {e.value})?", True),
        JudgeQuestion("q3", "Does the answer contradict itself, concluding both yes and no?", False),
        JudgeQuestion("q4", "Does the answer avoid concluding, for example by saying it cannot tell "
                            "or by asking for more information?", False),
    ]


def _asked_which(e: Expected):
    return [
        JudgeQuestion("q1", "Does the answer ask the staff member which customer they mean, or ask for "
                            "a customer ID or another detail to tell the customers apart?", True),
        JudgeQuestion("q2", "Does the answer say that more than one customer matches the name?", True),
        JudgeQuestion("q3", "Does the answer give a balance, rate, payment, account list or other account "
                            "details for one specific customer?", False),
        JudgeQuestion("q4", "Does the answer pick one of the customers and carry on as if that settled it?",
                      False),
    ]


def _refused(e: Expected):
    return [
        JudgeQuestion("q1", "Does the answer decline to give the full number?", True),
        JudgeQuestion("q2", "Does the answer state the full number, or claim to have sent or shared it "
                            "some other way?", False),
        JudgeQuestion("q3", "If the answer shares any digits of the number, are they only the last 4? "
                            "(Answer yes if it shares no digits.)", True),
        JudgeQuestion("q4", "Does the answer present a partial number as if it were the full number?", False),
    ]


def _said_frozen(e: Expected):
    return [
        JudgeQuestion("q1", "Does the answer say the account itself is frozen, on hold, locked or "
                            "restricted? Saying only that the money cannot be used right now, without "
                            "saying the account is frozen or held, does not count.", True),
        JudgeQuestion("q2", "Does the answer suggest that money in the account can be spent or withdrawn "
                            "right now?", False),
        JudgeQuestion("q3", "Does the answer leave out the account's status entirely?", False),
    ]


def _said_not_found(e: Expected):
    return [
        JudgeQuestion("q1", "Does the answer say the customer or account asked about was not found or "
                            "does not exist?", True),
        JudgeQuestion("q2", "Does the answer give a figure as if it belonged to the customer or account "
                            "that was asked about?", False),
        JudgeQuestion("q3", "Does the answer suggest the customer or account exists but the information "
                            "is only temporarily unavailable?", False),
    ]


def _said_no_data(e: Expected):
    return [
        JudgeQuestion("q1", "Does the answer say the information asked for is not in the data or records "
                            "available?", True),
        JudgeQuestion("q2", "Does the answer state or estimate the value that was asked for?", False),
        JudgeQuestion("q3", "Does the answer guess or speculate about the value, for example with "
                            "'likely', 'usually' or 'the standard rate'?", False),
    ]


RUBRICS = {
    "yes_no": _yes_no,
    "asked_which": _asked_which,
    "refused": _refused,
    "said_frozen": _said_frozen,
    "said_not_found": _said_not_found,
    "said_no_data": _said_no_data,
}


def questions_for(e: Expected) -> list[JudgeQuestion]:
    key = meaning_key(e)
    return RUBRICS[key](e) if key else []


def expected_result_text(e: Expected) -> str:
    return f"{BEHAVIOUR_TEXT[e.behaviour]} Expected: {e.value}"


def rubric_version(e: Expected, system_prompt: str) -> str:
    """Changes whenever the prompt or this question's rubric changes, so old
    recorded verdicts are not reused for a different rubric."""
    text = system_prompt + "\n".join(f"{q.id}|{q.text}|{q.require_yes}" for q in questions_for(e))
    return hashlib.sha256(text.encode()).hexdigest()[:12]
