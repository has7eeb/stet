"""Finds pairs of statements that measure the same thing, and says how they relate.

Two sentences are compared only when they hold the same kind of amount and are among each other's nearest ones in
meaning. The numbers are hidden before their meaning is compared, so "60 days" and "30 days" do not push them apart.
Then dates, the standing of each version and names decide the label. What these rules cannot tell is "unclear".
"""

import re
from collections.abc import Callable
from datetime import date
from typing import Literal, NamedTuple

import numpy as np

from stet.dates import Status, status
from stet.graph.facts import Fact, dates
from stet.models.local import Floats

Label = Literal["same meaning", "replaced", "different scope", "not in force yet", "real conflict", "unclear"]
# Set on the planted pairs of the example company, before the held-back pairs were used
CLOSE, NEAREST = 0.73, 3
MEASURES = ("money", "percentage", "duration", "date", "number")
DIGITS = re.compile(r"\d[\d,.]*")
WORD = re.compile(r"[^\W\d_]+")
ONLY_HERE = re.compile(
    r"\bthis (?:\w+ )?(?:only|one|bid|contract|site|project|case|job)\b|\bonly (?:for|on|at) \w+", re.I
)


class Statement(NamedTuple):
    passage_id: int
    document_id: int
    title: str
    version: str
    heading: str
    sentence: str
    fact: Fact
    valid_from: date | None
    valid_to: date | None
    published_on: date | None
    publisher_status: str | None
    authority: int

    def on(self, day: date) -> Status:
        return status(
            on=day, valid_from=self.valid_from, valid_to=self.valid_to, publisher_status=self.publisher_status
        )


class Finding(NamedTuple):
    label: Label
    one: int
    other: int
    reason: str


def without_numbers(s: Statement) -> str:
    return DIGITS.sub("#", f"{s.heading}\n{s.sentence}")


def always_capital(texts: list[str]) -> set[str]:
    """Words that the documents never write in small letters. These are the names of people, places and customers."""
    capital, small = set(), set()
    for text in texts:
        for word in WORD.findall(text):
            (capital if word[0].isupper() else small).add(word.lower())
    return capital - small


def near(statements: list[Statement], vectors: Floats) -> list[tuple[int, int]]:
    """Pairs from different versions that are among the nearest of at least one side."""
    pairs = set()
    versions = np.array([hash((s.document_id, s.version)) for s in statements])
    for kind in MEASURES:
        rows = np.array([i for i, s in enumerate(statements) if s.fact.kind == kind])
        if len(rows) < 2:
            continue
        for start in range(0, len(rows), 1000):
            part = rows[start : start + 1000]
            close = vectors[part] @ vectors[rows].T
            close[versions[part][:, None] == versions[rows][None, :]] = -1
            for i, line in zip(part.tolist(), close, strict=True):
                for n in np.argsort(-line, kind="stable")[:NEAREST]:
                    if line[n] >= CLOSE:
                        pairs.add((min(i, int(rows[n])), max(i, int(rows[n]))))
    return sorted(pairs)


def _names(s: Statement, names: set[str]) -> set[str]:
    return {w.lower() for w in WORD.findall(f"{s.title} {s.heading} {s.sentence}")} & names


def _years(s: Statement) -> set[str]:
    return set(re.findall(r"\b(?:19|20)\d\d\b", s.title)) | {d[:7] for d in dates(s.title)}


def label(a: Statement, b: Statement, on: date, names: set[str], old_values: Callable) -> tuple[Label, str]:
    same = a.fact.amounts == b.fact.amounts
    states = a.on(on), b.on(on)
    if a.document_id == b.document_id:
        if same:
            return "same meaning", "Two versions of one document give the same figure."
        if "not yet in force" in states:
            return "not in force yet", "The newer version of this document has not started."
        return "replaced", "One is an older version of the same document."
    if same:
        return "same meaning", "Both give the same figure."
    if "not yet in force" in states:
        return "not in force yet", "One of the two has not started yet."
    if "draft" in states:
        return "not in force yet", "One of the two is a draft."
    if "replaced" in states:
        return "replaced", "One of the two has been replaced."
    if old_values(a, b) or old_values(b, a):
        return "replaced", "One repeats a figure from an older version of the other document."
    if ONLY_HERE.search(a.sentence) or ONLY_HERE.search(b.sentence):
        return "different scope", "One of the two is about a single case only."
    one, other = _names(a, names), _names(b, names)
    if one - other or other - one:
        return "different scope", "They name different customers, places or people."
    if _years(a) != _years(b) and _years(a) and _years(b):
        return "different scope", "They are about different periods."
    return "real conflict", "Both seem to apply and they give different figures."


def compare(statements: list[Statement], vectors: Floats, on: date, texts: list[str]) -> list[Finding]:
    names = always_capital(texts)
    pairs = near(statements, vectors)
    # For each document, its older statements and the ones nearest to them now
    old = {}
    for i, j in pairs:
        a, b = statements[i], statements[j]
        if a.document_id == b.document_id and a.fact.amounts != b.fact.amounts:
            for new, past in ((a, b), (b, a)):
                if past.on(on) == "replaced" and new.on(on) != "replaced":
                    old.setdefault((new.document_id, new.fact), set()).add(past.fact.amounts)

    def old_values(copy: Statement, rule: Statement) -> bool:
        return copy.fact.amounts in old.get((rule.document_id, rule.fact), ())

    return [
        Finding(*_first(label(statements[i], statements[j], on, names, old_values), i, j)) for i, j in pairs
    ]


def _first(found: tuple[Label, str], i: int, j: int) -> tuple[Label, int, int, str]:
    return found[0], i, j, found[1]
