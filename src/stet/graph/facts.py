"""Takes the plain facts out of a passage: amounts, percentages, lengths of time, dates, counts and duties.

A fact is a place in the text and never a new sentence, so it can always be shown in the words of the document.
"""

import re
from datetime import date
from typing import Literal, NamedTuple

from stet.answer.claims import QUANTITY, plain, quantities
from stet.answer.sentences import sentences

Kind = Literal["money", "percentage", "duration", "date", "number", "duty"]
MONTHS = {
    name: n
    for n, name in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        1,
    )
}
DATE = re.compile(
    rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?)?({'|'.join(MONTHS)}) (\d{{4}})\b"
    r"|\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d{1,2})/(\d{1,2})/(\d{4})\b",
    re.I | re.A,
)
YEAR = re.compile(r"\b(?:by|in|to|until|from|since) ((?:19|20)\d\d)\b", re.I | re.A)
CLOCK = re.compile(r"\b\d{1,2}(?:[:.]\d{2})? ?[ap]\.?m\b", re.I)
TIME = {"minute", "hour", "day", "month", "week", "year", "working day"}
NUMBERING = re.compile(r"^\s*\(?\d+(?:\.\d+)*[.)]?\s+(?=\D)")
DUTY = (
    (re.compile(r"\b(?:must|shall|may|should) not\b|\bcannot\b|\bnever\b", re.I), "must not"),
    (re.compile(r"\bmust\b|\bshall\b|\bneeds? to\b|\bhas to\b|\bhave to\b|\brequired to\b", re.I), "must"),
    (re.compile(r"\bmay\b|\bcan\b", re.I), "may"),
)


class Fact(NamedTuple):
    kind: Kind
    # The amounts in a form that can be compared: "£15k" and "£15,000" are both "15000 £"
    amounts: tuple[str, ...]
    start: int
    end: int


def dates(text: str) -> list[str]:
    """Each date as 2026-01-31, or as 2026-01 or 2026 when the text gives no more. A day that no calendar has is left
    out."""
    found = []
    for m in DATE.finditer(text):
        day, month, year, y, mo, d, d2, mo2, y2 = m.groups()
        try:
            exact = date(
                int(year or y or y2),
                MONTHS[month.lower()] if month else int(mo or mo2),
                int(day or d or d2 or 1),
            )
        except ValueError:
            continue
        found.append(exact.isoformat() if day or not month else f"{exact:%Y-%m}")
    return found + YEAR.findall(DATE.sub(" ", text))


def _kind(units: frozenset[str]) -> Kind:
    if units & {"£", "$", "€", "pence"}:
        return "money"
    if "%" in units:
        return "percentage"
    return "duration" if units & TIME else "number"


def facts(body: str) -> list[Fact]:
    found = []
    for start, end in sentences(body):
        text = NUMBERING.sub("", body[start:end])
        by_kind: dict[Kind, set[str]] = {}
        if days := dates(text):
            by_kind["date"] = set(days)
        rest = CLOCK.sub(" ", YEAR.sub(" ", DATE.sub(" ", text)))
        if QUANTITY.search(rest):
            for quantity in quantities(rest):
                value, units = plain(quantity)
                by_kind.setdefault(_kind(units), set()).add(" ".join([value, *sorted(units)]))
        if duty := next((name for words, name in DUTY if words.search(text)), None):
            by_kind["duty"] = {duty}
        found += [Fact(kind, tuple(sorted(amounts)), start, end) for kind, amounts in by_kind.items()]
    return found
