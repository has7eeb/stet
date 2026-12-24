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
from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from decimal import Decimal
from itertools import combinations_with_replacement
from types import MappingProxyType
from typing import Literal, NamedTuple, Protocol

import numpy as np

from stet.answer.claims import subjects
from stet.dates import Status
from stet.graph.facts import FROM, MONTHS, UNTIL, Fact, dates, first_day
from stet.graph.links import codes
from stet.models.local import Floats

Label = Literal["same meaning", "replaced", "different scope", "not in force yet", "real conflict", "unclear"]
# Set on the planted pairs of the example company, before the held-back pairs were used. They fit this model only, so
# it stays when the search gets another one. It works once after a load and never on the live server.
MODEL = "bge-small"
CLOSE, NEAREST = 0.73, 3
# Two sentences answer the same question when they are this close and share this part of their words. A sentence of at
# least three words that all stand in the other one may be less close: the rest of the longer one pulls it away.
SURE, SHARED, WHOLE = 0.8, 0.5, 3
MEASURES = ("money", "percentage", "duration", "date", "number")
DIGITS = re.compile(r"\d[\d,.]*")
WORD = re.compile(r"[^\W\d_]+")
# Words with a capital inside a sentence. At the start of one every word has a capital, so it says nothing there.
INSIDE = re.compile(r"(?<=[a-z,:] )[A-Z][\w'’-]*(?: [A-Z][\w'’-]*)*")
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
# The heading that the reader of emails makes. Who wrote it and who got it are not its subject.
WRITERS = re.compile(r"^Email from .+? to .+?, \d{1,2} \w+ \d{4}: ")
# "Certificate 2025" and "Certificate 2026", or a policy and "a policy, draft of version 4"
EDITION = re.compile(r"\W*\b(?:(?:19|20)\d\d(?: ?(?:to|[-–/]) ?\d{2,4})?|(?:draft|version)\b.*)$", re.I)
# Two sentences that share only "within 10 working days before" are not about the same thing
UNITS = re.compile(
    r"\b(?:(?:working|calendar) )?(?:hour|day|week|month|year)s?\b"
    r"|\b(?:thousand|million|billion|within|average|least|most|before|after)\b",
    re.I,
)
WITHOUT_VAT = re.compile(r"\b(?:plus|excluding|excl?\.?|exclusive of|without|before) VAT\b", re.I)
AVERAGE = re.compile(r"\baverage\b", re.I)
# The link between two documents says this already
REPLACES = re.compile(r"\b(?:replaces|supersedes)\b", re.I)
CALENDAR = {*MONTHS, "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
# Words with a capital that name no customer, place or person
NO_NAME = {*CALENDAR, "vat"}
OPEN = "The rules cannot tell whether both answer the same question."
BOTH = "Both seem to apply and they give different figures."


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
    # The day on which the old figure was replaced, or from which one of the two sentences says that it counts
    from_day: date | None = None


class Judge(Protocol):
    """Decides a pair that the rules leave open, for example with a language model. It sees the two statements only."""

    name: str

    def __call__(self, one: Statement, other: Statement) -> tuple[Label, str]: ...


class Words:
    """Which words a group of documents writes with a capital inside a sentence, and which in small letters."""

    def __init__(self, texts: Iterable[str]) -> None:
        self.capital: set[str] = set()
        self.small: set[str] = set()
        for text in texts:
            self.small.update(w for w in WORD.findall(text) if w[0].islower())
            self.capital.update(w.lower() for run in INSIDE.findall(text) for w in WORD.findall(run))

    def always_capital(self, other: "Words") -> set[str]:
        """Words that neither side ever writes in small letters: the names of people, places and customers."""
        return (self.capital | other.capital) - self.small - other.small


def without_numbers(s: Statement) -> str:
    return DIGITS.sub("#", f"{s.heading}\n{s.sentence}")


def near(statements: list[Statement], vectors: Floats, members: list[int]) -> list[tuple[int, int, float]]:
    """Pairs of members from different versions that are among the nearest of at least one side, and how near.

    Each of the two is also the nearest one to the other in its own version. So "central bodies: 30 days" is never held
    against "other bodies: 90 days" of a document that has a sentence about central bodies too.
    """
    pairs = {}
    version = {(s.document_id, s.version): n for n, s in enumerate(statements)}
    versions = np.array([version[s.document_id, s.version] for s in statements])
    for kind in MEASURES:
        found = {}
        rows = np.array([i for i in members if statements[i].fact.kind == kind], dtype=int)
        for start in range(0, len(rows), 1000):
            part = rows[start : start + 1000]
            close = vectors[part] @ vectors[rows].T
            close[versions[part][:, None] == versions[rows][None, :]] = -1
            for i, line in zip(part.tolist(), close, strict=True):
                for n in np.argsort(-line, kind="stable")[:NEAREST]:
                    if line[n] >= CLOSE:
                        j = int(rows[n])
                        found[min(i, j), max(i, j)] = float(line[n])
        of_version = {v: rows[versions[rows] == v] for v in np.unique(versions[rows])}
        for (i, j), close in found.items():
            nearest = max((vectors[of_version[versions[y]]] @ vectors[x]).max() for x, y in ((i, j), (j, i)))
            # Two sentences with the same words are equally near, so a rounding error must not part them
            if close >= nearest - 1e-6:
                pairs[i, j] = close
    return sorted((i, j, near) for (i, j), near in pairs.items())


def editions(one: str, other: str) -> bool:
    """Two titles that differ in their year or version only. A record of certain months is not an edition."""
    if one != other and any(w.lower() in MONTHS for w in WORD.findall(one)):
        return False
    return EDITION.sub("", one) == EDITION.sub("", other)


def _later_edition(new: str, past: str) -> bool:
    """ "Carbon plan 2026" comes after "Carbon plan 2025", also when it does not say so."""
    years = [re.findall(r"\b(?:19|20)\d\d\b", title) for title in (new, past)]
    return all(years) and editions(new, past) and max(years[0]) > max(years[1])


def _names(s: Statement, names: set[str]) -> set[str]:
    words = WORD.findall(f"{s.title} {WRITERS.sub('', s.heading)} {SPEAKER.sub('', s.sentence)}")
    return ({w.lower() for w in words} & names) - NO_NAME


def _periods(s: Statement) -> set[str]:
    """The years in the title. A sentence about an amount can name its own period: "35 calls in August 2026"."""
    titled = set(re.findall(r"\b(?:19|20)\d\d\b", s.title)) | {d[:7] for d in dates(s.title)}
    return titled or (set(dates(s.sentence)) if s.fact.kind != "date" else set())


def _own_case(a: Statement, b: Statement) -> bool:
    """Two forms of one sort: "Rail depot: bid summary" and "Court repairs: bid summary", or a field of two records."""
    one, other = (s.title.partition(": ") for s in (a, b))
    if one[2] and one[2] == other[2] and one[0] != other[0]:
        # "ABC 02/23: Steel" is a later note than "ABC 11/16: Steel", not the same form for another case
        return not (codes(one[0]) and codes(other[0]))
    fields = FIELD.findall(a.sentence)
    return (
        len(fields) == 1
        and fields == FIELD.findall(b.sentence)
        and a.publisher is not None
        and a.publisher == b.publisher
    )


def _vat(s: Statement) -> str:
    """What a price says about the tax in it. A price that says nothing cannot be held against one that does."""
    if s.fact.kind != "money" or not re.search(r"\bVAT\b", s.sentence):
        return ""
    return "without" if WITHOUT_VAT.search(s.sentence) else "with"


def _working_days(s: Statement) -> bool:
    return any(amount.endswith(" working day") for amount in s.fact.amounts)


def _words(s: Statement) -> str:
    return " ".join(s.sentence.lower().split())


def _fits(least: Statement, most: Statement) -> bool | None:
    """Whether any amount can meet both limits. Several amounts, or two units, give no answer."""
    if len(least.fact.amounts) > 1 or len(most.fact.amounts) > 1:
        return None
    (low, _, unit), (high, _, other) = (s.fact.amounts[0].partition(" ") for s in (least, most))
    if least.fact.kind == "date":
        return low <= high if len(low) == len(high) else None
    return Decimal(low) <= Decimal(high) if unit == other else None


def _same_question(a: Statement, b: Statement, close: float) -> bool:
    one, other = (subjects(UNITS.sub(" ", s.sentence)) for s in (a, b))
    if REPLACES.search(a.sentence) and REPLACES.search(b.sentence):
        return False
    shared, least = len(one & other), min(len(one), len(other))
    if (close < SURE and not shared == least >= WHOLE) or not shared or shared < SHARED * least:
        return False
    # A line without a full stop is a row of a table or a heading. Only the same row of another table answers it.
    if one != other and not all(s.sentence.rstrip().endswith((".", "?", "!")) for s in (a, b)):
        return False
    if a.fact.kind != "number":
        return True
    # "14 characters" and "14 days" count two different things
    counted = ({n.split(" ", 1)[1] for n in s.fact.amounts} for s in (a, b))
    return next(counted) == next(counted)


def label(
    a: Statement,
    b: Statement,
    close: float,
    names: set[str],
    repeats_old: Callable,
    *,
    replaced: bool = False,
) -> tuple[Label, str]:
    """`replaced` says that one of the two documents replaced the other."""
    if not _same_question(a, b, close):
        return "unclear", OPEN
    one, other = set(a.fact.amounts), set(b.fact.amounts)
    limits = [(bool(LEAST.search(s.sentence)), bool(MOST.search(s.sentence))) for s in (a, b)]
    least_and_most = sorted(limits) == [(False, True), (True, False)]
    if one == other:
        # "The adult fee is £40 and the child fee is £10" has the same figures as the other way round
        if (
            least_and_most
            or {_vat(a), _vat(b)} == {"with", "without"}
            or (len(one) > 1 and _words(a) != _words(b))
        ):
            return "unclear", OPEN
        return "same meaning", "Both give the same figure."
    if bool(AVERAGE.search(a.sentence)) != bool(AVERAGE.search(b.sentence)):
        return (
            "different scope",
            "One is an average and the other a limit for each case, so both can be true.",
        )
    if a.document_id == b.document_id:
        return "real conflict", "Two versions of one document give different figures."
    if replaced:
        return "real conflict", "One document replaces the other and they give different figures."
    if _own_case(a, b):
        return "different scope", "Each gives this for its own case."
    if repeats_old(a, b) or repeats_old(b, a):
        return "replaced", "One repeats a figure that the other document has replaced."
    if ONLY_HERE.search(a.sentence) or ONLY_HERE.search(b.sentence):
        return "different scope", "One of the two is about a single case only."
    one_publisher = a.publisher is not None and a.publisher == b.publisher
    if not one_publisher and _names(a, names) != _names(b, names):
        return "different scope", "They name different customers, places or people."
    if _periods(a) and _periods(b) and _periods(a) != _periods(b):
        return "different scope", PERIODS
    if one < other or other < one or _vat(a) != _vat(b) or _working_days(a) != _working_days(b):
        return "unclear", OPEN
    if least_and_most:
        if (fits := _fits(*((b, a) if limits[0][1] else (a, b)))) is None:
            return "unclear", OPEN
        if fits:
            return "different scope", "One gives the least and the other the most, so both can be true."
    if one_publisher:
        return "unclear", "One publisher wrote both. Its own dates and notes tell which one applies."
    return "real conflict", BOTH


PERIODS = "They are about different periods."
ENDS = "One of the two figures counts only until a day that it names."


def on_the_day(
    label: str, reason: str, one: Status, other: Status, *, one_line: bool, started: bool = True
) -> tuple[str, str]:
    """The label on one day, from the standing of both on that day. `one_line`: they are editions of one paper.
    `started`: the day that the finding itself names had come."""
    states = {one, other}
    # Of two editions the later one counts, but an average and a limit in them are still two things
    if label in ("same meaning", "unclear") or (
        label == "different scope" and not (one_line and reason == PERIODS)
    ):
        return label, reason
    if "draft" in states:
        return "not in force yet", "One of the two is a draft."
    if "not yet in force" in states:
        return "not in force yet", "One of the two has not started yet."
    if "replaced" in states:
        return "replaced", "One of the two no longer applies."
    if not started and reason == ENDS:
        # Nothing says that the other figure starts only after that day
        return (
            "real conflict",
            "They give different figures, and one of them names the last day on which it counts.",
        )
    if not started and label in ("replaced", "real conflict"):
        return "not in force yet", "One of the two figures counts only from a later day."
    # Only the reason of the rules claims that both apply. The reason of a judge stays.
    if reason == BOTH and "unknown" in states:
        return label, "They give different figures, and one of the two does not say when it applies."
    return label, reason


def compare(
    statements: list[Statement],
    vectors: Floats,
    texts: Mapping[int, Iterable[str]],
    replaced: Mapping[tuple[int, int], date | None] = MappingProxyType({}),
    judge: Judge | None = None,
) -> list[Finding]:
    """`texts` holds every passage of each access group with its title and heading, `replaced` the day for an old
    document and the new one."""
    words = {group: Words(bodies) for group, bodies in texts.items()}
    members = defaultdict(list)
    for i, s in enumerate(statements):
        members[s.access_group].append(i)
    found = []
    for x, y in combinations_with_replacement(sorted(members), 2):
        pairs = near(statements, vectors, sorted({*members[x], *members[y]}))
        names = words[x].always_capital(words[y])
        # The figures that a statement replaced, each with its day: from an older version or from a document it replaced
        old: dict[Statement, dict[tuple[str, ...], date | None]] = defaultdict(dict)
        for i, j, close in pairs:
            if statements[i].document_id != statements[j].document_id and not _same_question(
                statements[i], statements[j], close
            ):
                continue
            for new, past in ((statements[i], statements[j]), (statements[j], statements[i])):
                if _comes_after(new, past, replaced):
                    day = replaced.get((past.document_id, new.document_id), new.valid_from)
                    known = old[new].setdefault(past.fact.amounts, day)
                    # No day means that it has happened. Else the first one counts.
                    old[new][past.fact.amounts] = min(known, day) if known and day else None

        def repeats_old(copy: Statement, rule: Statement, old: dict = old) -> bool:
            return copy.fact.amounts in old.get(rule, ())

        for i, j, close in pairs:
            a, b = statements[i], statements[j]
            if sorted((a.access_group, b.access_group)) != [x, y]:
                continue
            line = {(a.document_id, b.document_id), (b.document_id, a.document_id)}
            decision = label(a, b, close, names, repeats_old, replaced=not line.isdisjoint(replaced))
            by = "rules"
            if decision[0] == "real conflict" and (last := _day_of_one(a, b, UNTIL)):
                # The last day of the calendar has no day after it
                ended = min(last, date.max - timedelta(days=1)) + timedelta(days=1)
                found.append(Finding("replaced", i, j, ENDS, by, ended))
                continue
            if judge and decision[0] in ("unclear", "real conflict"):
                decision, by = judge(a, b), judge.name
            since = _day_of_one(a, b, FROM)
            if decision[0] == "replaced":
                days = [old[y][x.fact.amounts] for x, y in ((a, b), (b, a)) if repeats_old(x, y)]
                since = days[0] if days else None
            found.append(Finding(decision[0], i, j, decision[1], by, since))
    return found


def _day_of_one(a: Statement, b: Statement, words: re.Pattern[str]) -> date | None:
    """The day from which, or until which, one of the two counts by its own words. Two such days give no answer."""
    days = [first_day(s.sentence, words) if s.fact.kind != "date" else None for s in (a, b)]
    return next(filter(None, days), None) if None in days else None


def _comes_after(new: Statement, past: Statement, replaced: Mapping[tuple[int, int], date | None]) -> bool:
    if new.fact.amounts == past.fact.amounts or new.draft or past.draft:
        return False
    if new.document_id == past.document_id:
        return bool(new.valid_from and past.valid_from and new.valid_from > past.valid_from)
    return (past.document_id, new.document_id) in replaced or _later_edition(new.title, past.title)
