"""Loads QUESTIONS.md and parses parameters out of each question's text."""
import calendar
import re
from decimal import Decimal

from .constants import ACCOUNT_TYPES, INTENTS, LOAN_TYPES, SPEC
from .models import Params


class QuestionLoader:
    def __init__(self, path=SPEC / "QUESTIONS.md"):
        self.path = path

    def load(self) -> dict[int, str]:
        text = self.path.read_text(encoding="utf-8")
        qs = {int(n): q.strip() for n, q in re.findall(r"^(\d+)\.\s+(.+)$", text, re.M)}
        assert len(qs) == 28 and set(qs) == set(INTENTS), "QUESTIONS.md changed"
        return qs


class QuestionParser:
    MONTHS = (r"(January|February|March|April|May|June|July|August|"
              r"September|October|November|December) (\d{4})")

    def __init__(self, known_names=()):
        self.known_names = known_names

    def parse(self, q: str) -> Params:
        p = Params()
        low = q.lower()
        self._customer(q, p)
        if m := re.search(r"\bA-\d{4}\b", q):
            p.account_id = m.group()
        p.account_type = next((t for phrase, t in ACCOUNT_TYPES.items() if phrase in low), None)
        for t in LOAN_TYPES:
            if t.replace("_", " ") in low:
                p.loan_type = t
        p.month = self._month(q)
        if m := re.search(r"\$(\d+(?:\.\d+)?)", q):
            p.amount = Decimal(m.group(1))
        for w in ("domestic", "international"):
            if w in low:
                p.wire = w
        return p

    def _customer(self, q, p):
        if m := re.search(r"\bC\d{4}\b", q):
            p.customer_id = m.group()
        elif hit := [n for n in self.known_names if n in q]:
            p.name = hit[0]
        elif m := re.search(r"\b([A-Z][a-z]+ [A-Z][a-z]+)'s\b", q):  # unknown, e.g. John Smith
            p.name = m.group(1)

    def _month(self, q):
        m = re.search(self.MONTHS, q)
        if not m:
            return None
        mon = list(calendar.month_name).index(m.group(1))
        yr = int(m.group(2))
        last = calendar.monthrange(yr, mon)[1]
        return (f"{yr}-{mon:02d}-01", f"{yr}-{mon:02d}-{last:02d}")
