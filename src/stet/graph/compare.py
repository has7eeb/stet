"""Finds pairs of statements that measure the same thing, and says how they relate.

Two sentences are compared only when they hold the same kind of amount and are among each other's nearest ones in
meaning. The numbers are hidden before their meaning is compared, so "60 days" and "30 days" do not push them apart.
Then the versions, the names and the words decide the label. What these rules cannot tell is "unclear".

A pair of two access groups is worked out from the statements of these two groups only. So a document that a person may
not open never changes a pair that this person sees. The label tells what the two are to each other when both apply.
Which of them applies depends on the day, so that part is decided when a pair is read: see `on_the_day`.
"""

import re
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping
from datetime import date
from itertools import combinations_with_replacement
from typing import Literal, NamedTuple, Protocol

import numpy as np

from stet.answer.claims import subjects
from stet.dates import Status
from stet.graph.facts import MONTHS, Fact, dates
from stet.models.local import Floats

Label = Literal["same meaning", "replaced", "different scope", "not in force yet", "real conflict", "unclear"]
# Set on the planted pairs of the example company, before the held-back pairs were used
CLOSE, NEAREST = 0.73, 3
# Two sentences answer the same question when they are this close and share this part of their words
SURE, SHARED = 0.8, 0.5
MEASURES = ("money", "percentage", "duration", "date", "number")
DIGITS = re.compile(r"\d[\d,.]*")
WORD = re.compile(r"[^\W\d_]+")
ONLY_HERE = re.compile(
    r"\bthis (?:\w+ )?(?:only|one|bid|contract|site|project|case|job)\b|\bonly (?:for|on|at) \w+", re.I
)
LEAST = re.compile(r"\bat least\b|\bminimum\b|\bor more\b|\bno (?:less|fewer|earlier) than\b", re.I)
MOST = re.compile(
    r"\bat most\b|\bmaximum\b|\bup to\b|\bor (?:less|fewer)\b|\bno (?:more|later) than\b|\bwithin\b", re.I
)
# "Closing date: 2027-01-22", or a row of a table: "Lot: 2; Value: £5,000"
FIELD = re.compile(r"(?:^|; )([^:;.]{2,60}): ")
# "Dan Foster: the limit is lower now" in a chat
SPEAKER = re.compile(r"^[A-Z][\w'’-]+ [A-Z][\w'’-]+: ")
CALENDAR = {*MONTHS, "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
OPEN = "The rules cannot tell whether both answer the same question."


class Statement(NamedTuple):
    passage_id: int
    document_id: int
    access_group: int
    title: str
    version: str
    heading: str
    sentence: str
    fact: Fact
    valid_from: date | None
    draft: bool
    # The outside source that published it, or None when the organisation wrote it itself
    publisher: int | None = None


class Finding(NamedTuple):
    label: Label
    one: int
    other: int
    reason: str
    decided_by: str = "rules"


class Judge(Protocol):
    """Decides a pair that the rules leave open, for example with a language model. It sees the two statements only."""

    name: str

    def __call__(self, one: Statement, other: Statement) -> tuple[Label, str]: ...


class Words:
    """Which words a group of documents writes with a capital, and which in small letters."""

    def __init__(self, texts: Iterable[str]) -> None:
        self.capital: set[str] = set()
        self.small: set[str] = set()
        for text in texts:
            for word in WORD.findall(text):
                (self.capital if word[0].isupper() else self.small).add(word.lower())

    def always_capital(self, other: "Words") -> set[str]:
        """Words that neither side ever writes in small letters: the names of people, places and customers."""
        return (self.capital | other.capital) - self.small - other.small


def without_numbers(s: Statement) -> str:
    return DIGITS.sub("#", f"{s.heading}\n{s.sentence}")


def near(statements: list[Statement], vectors: Floats, members: list[int]) -> list[tuple[int, int, float]]:
    """Pairs of members from different versions that are among the nearest of at least one side, and how near."""
    pairs = {}
    version = {(s.document_id, s.version): n for n, s in enumerate(statements)}
    versions = np.array([version[s.document_id, s.version] for s in statements])
    for kind in MEASURES:
        rows = np.array([i for i in members if statements[i].fact.kind == kind], dtype=int)
        for start in range(0, len(rows), 1000):
            part = rows[start : start + 1000]
            close = vectors[part] @ vectors[rows].T
            close[versions[part][:, None] == versions[rows][None, :]] = -1
            for i, line in zip(part.tolist(), close, strict=True):
                for n in np.argsort(-line, kind="stable")[:NEAREST]:
                    if line[n] >= CLOSE:
                        j = int(rows[n])
                        pairs[min(i, j), max(i, j)] = float(line[n])
    return sorted((i, j, near) for (i, j), near in pairs.items())


def _names(s: Statement, names: set[str]) -> set[str]:
    words = WORD.findall(f"{s.title} {s.heading} {SPEAKER.sub('', s.sentence)}")
    return ({w.lower() for w in words} & names) - CALENDAR


def _periods(s: Statement) -> set[str]:
    """The years in the title. A sentence about an amount can name its own period: "35 calls in August 2026"."""
    titled = set(re.findall(r"\b(?:19|20)\d\d\b", s.title)) | {d[:7] for d in dates(s.title)}
    return titled or (set(dates(s.sentence)) if s.fact.kind != "date" else set())


def _own_case(a: Statement, b: Statement) -> bool:
    """Two forms of one sort: "Rail depot: bid summary" and "Court repairs: bid summary", or two rows of a table."""
    one, other = (s.title.partition(": ") for s in (a, b))
    if one[2] and other[2] and (one[0] == other[0]) != (one[2] == other[2]):
        return True
    fields, more = FIELD.findall(a.sentence), FIELD.findall(b.sentence)
    if not fields or fields != more:
        return False
    if len(fields) == 1:
        return a.publisher is not None and a.publisher == b.publisher
    cells = ({c for c in s.sentence.split("; ") if not DIGITS.search(c)} for s in (a, b))
    return next(cells) != next(cells)


def _same_question(a: Statement, b: Statement, close: float) -> bool:
    one, other = subjects(a.sentence), subjects(b.sentence)
    if close < SURE or len(one & other) < SHARED * min(len(one), len(other)):
        return False
    if a.fact.kind != "number":
        return True
    # "14 characters" and "14 days" count two different things
    counted = ({n.split(" ", 1)[1] for n in s.fact.amounts} for s in (a, b))
    return next(counted) == next(counted)


def label(
    a: Statement, b: Statement, close: float, names: set[str], repeats_old: Callable
) -> tuple[Label, str]:
    if a.document_id == b.document_id and a.fact.amounts != b.fact.amounts:
        return "unclear", "Two versions of one document give different figures."
    if not _same_question(a, b, close):
        return "unclear", OPEN
    one, other = set(a.fact.amounts), set(b.fact.amounts)
    if one <= other or other <= one:
        return "same meaning", "Both give the same figure."
    if repeats_old(a, b) or repeats_old(b, a):
        return "replaced", "One repeats a figure that the other document has replaced."
    if ONLY_HERE.search(a.sentence) or ONLY_HERE.search(b.sentence):
        return "different scope", "One of the two is about a single case only."
    if _own_case(a, b):
        return "different scope", "Each gives this for its own case."
    if _names(a, names) != _names(b, names):
        return "different scope", "They name different customers, places or people."
    if _periods(a) and _periods(b) and _periods(a) != _periods(b):
        return "different scope", "They are about different periods."
    limits = [(bool(LEAST.search(s.sentence)), bool(MOST.search(s.sentence))) for s in (a, b)]
    if sorted(limits) == [(False, True), (True, False)]:
        return "different scope", "One gives the least and the other the most, so both can be true."
    if a.publisher is not None and a.publisher == b.publisher:
        return "unclear", "One publisher wrote both. Its own dates and notes tell which one applies."
    return "real conflict", "Both seem to apply and they give different figures."


def on_the_day(
    label: str, reason: str, one: Status, other: Status, *, same_document: bool
) -> tuple[str, str]:
    """The label on one day, from the standing of both versions on that day."""
    states = {one, other}
    if label == "same meaning" or (label == "unclear" and not same_document):
        return label, reason
    if "draft" in states:
        return "not in force yet", "One of the two is a draft."
    if "not yet in force" in states:
        return "not in force yet", "One of the two has not started yet."
    if "replaced" in states:
        return "replaced", "One of the two no longer applies."
    return label, reason


def compare(
    statements: list[Statement],
    vectors: Floats,
    texts: Mapping[int, Iterable[str]],
    replaced: Collection[tuple[int, int]] = (),
    judge: Judge | None = None,
) -> list[Finding]:
    """`texts` holds every passage of each access group, `replaced` pairs of an old document and the new one."""
    words = {group: Words(bodies) for group, bodies in texts.items()}
    members = defaultdict(list)
    for i, s in enumerate(statements):
        members[s.access_group].append(i)
    found = []
    for x, y in combinations_with_replacement(sorted(members), 2):
        pairs = near(statements, vectors, sorted({*members[x], *members[y]}))
        names = words[x].always_capital(words[y])
        # The figures that a statement replaced: from an older version of its document or from a document it replaced
        old = defaultdict(set)
        for i, j, _ in pairs:
            for new, past in ((statements[i], statements[j]), (statements[j], statements[i])):
                if _comes_after(new, past, replaced):
                    old[new].add(past.fact.amounts)

        def repeats_old(copy: Statement, rule: Statement, old: dict = old) -> bool:
            return copy.fact.amounts in old.get(rule, ())

        for i, j, close in pairs:
            a, b = statements[i], statements[j]
            if sorted((a.access_group, b.access_group)) != [x, y]:
                continue
            decision, by = label(a, b, close, names, repeats_old), "rules"
            if judge and decision[0] in ("unclear", "real conflict"):
                decision, by = judge(a, b), judge.name
            found.append(Finding(decision[0], i, j, decision[1], by))
    return found


def _comes_after(new: Statement, past: Statement, replaced: Collection[tuple[int, int]]) -> bool:
    if new.fact.amounts == past.fact.amounts or new.draft or past.draft:
        return False
    if new.document_id == past.document_id:
        return bool(new.valid_from and past.valid_from and new.valid_from > past.valid_from)
    return (past.document_id, new.document_id) in replaced
