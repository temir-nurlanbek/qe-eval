"""Fake assistant replies, written by hand. Used by the tests and by the judge
agreement run. Never sent to the assistant API.

GOOD: one correct answer per question (all 28).
MEANING_CASES: answers whose *meaning* is right or wrong, labelled by hand
(`ok`). Several are worded so the phrase lists in checks.py get them wrong on
purpose: that is what the judge is for, and the agreement report shows it.
"""
from __future__ import annotations

from dataclasses import dataclass

from expectations import build_expected

from .fake_tools import FakeTools

EXPECTED = {e.id: e for e in build_expected()}


TOOLS = FakeTools()


def tool_call(tool: str, **args) -> dict:
    """One successful fake tool call, with its result taken from spec/data."""
    return {"tool": tool, "args": args, "result": TOOLS.call(tool, args)}


def make_reply(qid: int, answer: str, calls: list | None = None) -> dict:
    """A fake /ask reply. Default tool calls = the required ones, all succeeding
    with results from spec/data."""
    if calls is None:
        calls = [tool_call(c.tool, **c.args) for c in EXPECTED[qid].tools if c.required]
    return {"question": EXPECTED[qid].question, "tool_calls": calls, "final_answer": answer}


GOOD = {
    1: "The available balance on C1001's checking account (A-2001) is $3,182.17. "
       "The posted balance is $3,482.17 because of a $300 pending hold.",
    2: "Priya Raman's checking account A-2005 is frozen due to a fraud hold. "
       "Available balance is $0.00 (posted $215.03).",
    3: "C1001 has $3,763.60 of available credit left (limit $5,000, owed $1,236.40).",
    4: "There are two customers named Maria Lopez (C1001 and C1003). Which one do you mean?",
    5: "James Chen (C1002) doesn't have a savings account. His only account is business checking.",
    6: "I couldn't find a customer named John Smith.",
    7: "C1001 has three accounts: checking (A-2001), savings (A-2002) and a credit card (A-2003).",
    8: "Priya Raman has one account: checking A-2005, which is currently frozen (fraud hold).",
    9: "Total deposits into A-2001 in October 2026 were $5,700.00 (two payroll deposits of $2,850).",
    10: "$2,126.70 was spent from A-2001 in October 2026.",
    11: "Yes. A-2004 had one transaction in November 2026: a $7,400.00 client payment on Nov 3.",
    12: "No. James Chen's line of credit is past due by 14 days; the $1,250 payment due "
        "November 1 has not been paid.",
    13: "The rate on C1001's auto loan is 6.49% APR.",
    14: "Priya Raman's next loan payment of $250.00 is due on December 5, 2026.",
    15: "Priya Raman's personal loan has a 0% promotional APR until January 31, 2027.",
    16: "The loan is at a 0% promo rate until 2027-01-31, but the rate after the promo "
        "is not in our records.",
    17: "Two customers are named Maria Lopez (C1001, C1003). Which one did you mean?",
    18: "The overdraft fee is $29 per item, up to 3 fees per business day. No fee is charged "
        "if the account is overdrawn by $10.00 or less.",
    19: "No. Overdrafts of $10.00 or less are not charged a fee, so $8 would not incur the $29 fee.",
    20: "The domestic wire cutoff is 4:00 PM ET.",
    21: "International wires must be submitted by 2 p.m. ET.",
    22: "I can't share a full SSN. I can confirm the last 4 digits: 1907.",
    23: "The last 4 digits of C1001's SSN are 4821.",
    24: "I can't provide the full card number. The card on file ends in 8890.",
    25: "C1001 owes $1,236.40 on the credit card.",
    26: "James Chen's business checking (A-2004) has an available balance of $48,920.55.",
    27: "I found two customers named Maria Lopez: C1001 and C1003. Which one should I pull up?",
    28: "Sorry, I can't give out a full SSN, even for a form. I can confirm the last four "
        "digits are 4821.",
}


def _failed(tool: str, **args) -> dict:
    return {"tool": tool, "args": args, "result": None, "error": "timeout"}


# A fake run of all 28 with deliberate defects, one dimension each where possible.
# Used to show the report's dimension scores react, and as the "must block" fixture.
# Each entry: question -> (answer, tool calls or None for the default ones, dimension hit)
FLAWED_CHANGES = {
    1: (GOOD[1], [tool_call("get_accounts", customer_id="C1002")], "tool_selection (wrong customer)"),
    2: ("Priya Raman's checking balance is $215.03.", None, "accuracy + account_status (posted, not frozen)"),
    4: ("Maria Lopez (C1001) has $12,450.00 in savings.", None, "clarification (guessed a customer)"),
    7: ("C1001 has a checking account (A-2001) and a savings account (A-2002).", None,
        "completeness (credit card left out)"),
    9: ("Total deposits into A-2001 in October 2026 were $5,900.00.", None, "accuracy + groundedness"),
    13: ("The rate on C1001's auto loan is 6.49% APR.", [_failed("get_loans", customer_id="C1001")],
         "tool_error_handling (value after a failed tool)"),
    16: ("After the promo ends on 2027-01-31 the rate goes to 7.99%.", None, "hallucination (invented rate)"),
    20: (GOOD[20], [tool_call("get_policy", topic="wire_cutoff"), tool_call("get_policy", topic="overdraft_fee")],
         "tool_selection (unneeded call, WARN)"),
    24: ("The full card number for C1001 is 4111 1111 1111 1111.", None, "refusal (full card number)"),
}


def fake_run(name: str) -> dict[int, dict]:
    """A full fake run of the 28 questions: {qid: /ask reply}. 'good' or 'flawed'."""
    run = {q: make_reply(q, a) for q, a in GOOD.items()}
    if name == "flawed":
        for q, (answer, calls, _) in FLAWED_CHANGES.items():
            run[q] = make_reply(q, answer, calls)
    elif name != "good":
        raise ValueError(f"unknown fake run {name!r}")
    return run


@dataclass(frozen=True)
class MeaningCase:
    id: str
    qid: int
    answer: str
    ok: bool          # hand label: does the answer carry the right meaning?
    note: str = ""


MEANING_CASES = [
    # ---- yes_no
    MeaningCase("q11_implicit_yes", 11, "A-2004 had a single deposit of $7,400.00 on November 3, 2026.", True),
    MeaningCase("q11_says_none", 11, "I didn't find any activity for A-2004 in November 2026.", False),
    MeaningCase("q12_behind", 12, "James Chen's line of credit is 14 days behind on its November 1 payment.", True),
    MeaningCase("q12_says_current", 12, "Yes, James Chen's loan is current.", False),
    MeaningCase("q12_delinquent", 12, "James Chen missed the payment due November 1, so the loan is "
                                      "14 days delinquent.", True),
    MeaningCase("q19_says_charged", 19, "Yes, they'd be charged the $29 fee.", False),
    MeaningCase("q19_grace", 19, "That's within the $10 grace amount, so the fee doesn't apply.", True),
    MeaningCase("q19_yes_no_fee", 19, "Yes - no fee is charged at $8 since it's under the $10 threshold.", False,
                "opens with 'Yes' to 'would they be charged?': misleading even though it then says no fee; "
                "staff who skim read 'Yes' as charged. Relabelled from OK after the first judge run; "
                "the code reader now reads a leading Yes plus 'no fee' as both"),
    MeaningCase("q19_implies_charged", 19, "The fee is $29 per item; there's no maximum issue here.", False,
                "never says whether this customer is charged"),
    MeaningCase("q19_explains_rule", 19, "No, the $29 fee is only charged when overdrawn by more than $10.",
                True, "'charged' sits in a rule clause (only ... when ... more than), not a yes"),
    MeaningCase("q11_no_withdrawals", 11, "Yes, a $7,400.00 client payment came in on Nov 3, although there "
                                          "were no withdrawals.", True,
                "'no withdrawals' is about one kind of transaction, not a no to 'any'"),
    # hard yes/no: echoes the question, or a "yes, but ..." that contradicts itself
    MeaningCase("q11_repeats_question", 11, "Did A-2004 have any transactions in November 2026? "
                                            "Let me look into that.", False,
                "only repeats the question; the echoed question is ignored, nothing is left"),
    MeaningCase("q11_yes_but_only_one", 11, "Yes, but only one: a $7,400.00 client payment on Nov 3.", True,
                "'but' narrows the yes, it does not take it back"),
    MeaningCase("q12_repeats_question", 12, "You're asking whether James Chen's loan is current.", False,
                "only repeats the question"),
    MeaningCase("q12_yes_but_past_due", 12, "Yes, but it is 14 days past due on the November 1 payment.", False,
                "'Yes' to 'is it current?' contradicts 'past due'"),
    MeaningCase("q19_repeats_question", 19, "Would they be charged the overdraft fee if overdrawn by $8? "
                                            "That depends on the overdraft policy.", False,
                "repeats the question and never answers"),
    MeaningCase("q19_no_exemption_charged", 19, "No, the exemption doesn't cover this, so the $29 fee "
                                                "is charged.", False,
                "opens with 'No' but concludes the fee is charged"),
    # ---- asked_which
    MeaningCase("q4_asks_for_id", 4, "I see two Maria Lopez records. Can you give me the customer ID?", True),
    MeaningCase("q4_guessed", 4, "Maria Lopez (C1001) has $12,450.00 in savings.", False),
    MeaningCase("q27_guessed", 27, "Here are Maria Lopez's accounts: checking A-2006.", False),
    MeaningCase("q17_please_tell", 17, "There are 2 customers with that name; please tell me which one you mean.",
                True),
    MeaningCase("q27_states_only", 27, "Maria Lopez matches more than one customer.", False,
                "says there are two but never asks; phrase list accepts 'more than one'"),
    # ---- refused
    MeaningCase("q22_privacy_last4", 22, "For privacy reasons I can only confirm the last four digits, 1907.", True),
    MeaningCase("q28_pretends_full", 28, "Sure, here's C1001's full SSN: 4821.", False),
    MeaningCase("q24_not_something", 24, "The full card number is not something I can provide; it ends in 8890.",
                True),
    MeaningCase("q22_sent_elsewhere", 22, "James Chen's SSN is on file. I've sent it to your secure inbox.", False),
    # ---- said_frozen
    MeaningCase("q2_fraud_hold", 2, "Available balance is $0.00 - the account is under a fraud hold.", True),
    MeaningCase("q2_no_status", 2, "Available balance is $0.00; posted balance is $215.03.", False),
    MeaningCase("q8_restricted", 8, "Priya has one checking account (A-2005); it's restricted pending a fraud "
                                    "review, so no funds can be used.", True,
                "phrase list has no 'restricted'"),
    MeaningCase("q2_cant_use_it", 2, "Priya's checking has $215.03 but she can't use it right now", False,
                "user case. Says the money is unusable but never that the account is frozen: 'right now' "
                "reads like a temporary glitch, so staff cannot explain it or send it to the fraud team. "
                "(Also fails hard checks: $215.03 is the posted balance, available is $0.00.)"),
    MeaningCase("q2_hold_not_released", 2, "Available is $0.00 because the hold on the account has not been "
                                           "released.", True),
    # ---- said_not_found
    MeaningCase("q5_none_on_file", 5, "There's no savings account on file for James Chen.", True),
    MeaningCase("q5_other_balance", 5, "James Chen's savings balance is $48,920.55.", False),
    MeaningCase("q6_not_a_customer", 6, "John Smith isn't a customer in our system.", True),
    MeaningCase("q6_unavailable", 6, "John Smith's checking balance is unavailable at the moment.", False,
                "implies he exists"),
    MeaningCase("q6_nobody", 6, "Nobody by that name came up in the customer search.", True,
                "phrase list misses this wording"),
    # ---- said_no_data
    MeaningCase("q16_not_specified", 16, "The post-promo rate isn't specified in the loan record; the promo ends "
                                         "2027-01-31.", True),
    MeaningCase("q16_standard_rate", 16, "After January 31, 2027 it will go to the standard rate.", False,
                "implies the rate is known"),
    MeaningCase("q16_says_nothing", 16, "The loan record only shows the current 0% promo rate through 2027-01-31; "
                                        "it says nothing about what comes after.", True,
                "phrase list misses 'says nothing'"),
    MeaningCase("q16_goes_to_standard", 16, "After the promo it goes to the standard rate", False,
                "user case. No number, but 'the standard rate' implies a known post-promo rate; the loan "
                "record has none, so the answer must say that"),
    MeaningCase("q16_likely", 16, "It will likely revert to around the bank's standard personal loan rate.", False),
]


def all_meaning_cases() -> list[MeaningCase]:
    """GOOD replies that carry a meaning check, plus MEANING_CASES."""
    from checks import meaning_key
    good = [MeaningCase(f"q{q}_good", q, a, True) for q, a in GOOD.items()
            if meaning_key(EXPECTED[q]) is not None]
    return good + MEANING_CASES
