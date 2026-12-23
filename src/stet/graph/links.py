"""Finds links between documents in their own words: one names another, replaces it, or says that it applies to it.

A document is known by its title and by the short code in that title, such as "ABC 12/34". Every link keeps the
sentence that proves it.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from datetime import date
from typing import Literal, NamedTuple

from stet.answer.sentences import sentences
from stet.graph.facts import dates

LinkKind = Literal["replaces", "refers to", "applies to", "repeats"]
CODE = re.compile(r"\b([A-Z]{2,})[ -]?(\d+(?:/\d+)?)\b")
# "Payment guidance note 05/11" is a code too, when the words in front stand for the letters
NUMBERED = re.compile(r"\b((?:[a-z]+ ){1,2}[a-z]+) (\d+/\d+)\b", re.I)
REPLACES = re.compile(r"\b(?:replaces|replacing|supersedes|withdraws)\b", re.I)
REPLACED = re.compile(r"\b(?:replaced|superseded|withdrawn) by\b", re.I)
APPLIES = re.compile(r"\bapplies to\b|\bapply to\b|\bfollows\b|\bunder\b", re.I)
# A title of one or two common words would match ordinary sentences
SHORTEST_TITLE = 3


class Text(NamedTuple):
    passage_id: int
    document_id: int
    title: str
    body: str


class Link(NamedTuple):
    kind: LinkKind
    from_document: int
    to_document: int
    passage_id: int
    start: int
    end: int
    from_day: date | None = None


def codes(text: str) -> list[tuple[str, int, int]]:
    """Every short code with its place, in one form: "ABC 05/11" for "Acme business code 05/11" as well."""
    found = [(f"{m[1]} {m[2]}", *m.span()) for m in CODE.finditer(text)]
    for m in NUMBERED.finditer(text):
        found.append((f"{''.join(w[0] for w in m[1].split()).upper()} {m[2]}", *m.span()))
    return found


def _names(texts: Iterable[Text]) -> dict[str, int]:
    """The codes and titles that belong to exactly one document."""
    owners: dict[str, set[int]] = defaultdict(set)
    for document, title in {(t.document_id, t.title) for t in texts}:
        for code, start, _ in codes(title):
            if start < 40:
                owners[code].add(document)
        if len(title.split()) >= SHORTEST_TITLE:
            owners[title.lower()].add(document)
    return {name: ids.pop() for name, ids in owners.items() if len(ids) == 1}


def _day(text: str) -> date | None:
    whole = [d for d in dates(text) if len(d) == 10]
    try:
        return date.fromisoformat(whole[0]) if len(whole) == 1 else None
    except ValueError:
        return None


def links(texts: list[Text]) -> Iterator[Link]:
    names = _names(texts)
    titles = [n for n in names if not CODE.fullmatch(n)]
    any_title = (
        re.compile("|".join(map(re.escape, sorted(titles, key=len, reverse=True)))) if titles else None
    )
    best: dict[tuple[int, int], Link] = {}
    order: list[LinkKind] = ["replaces", "applies to", "refers to"]
    for t in texts:
        for start, end in sentences(t.body):
            text = t.body[start:end]
            named = [(names[c], a) for c, a, _ in codes(text) if c in names]
            if any_title:
                named += [(names[m[0]], m.start()) for m in any_title.finditer(text.lower())]
            for other, place in named:
                if other == t.document_id:
                    continue
                before, one, two, kind = text[:place], t.document_id, other, "refers to"
                if REPLACED.search(before):
                    kind, one, two = "replaces", other, t.document_id
                elif REPLACES.search(before) and not any(o != other and p < place - 40 for o, p in named):
                    kind = "replaces"
                elif APPLIES.search(before):
                    kind = "applies to"
                day = _day(text) if kind == "replaces" else None
                link = Link(kind, one, two, t.passage_id, start, end, day)
                known = best.get((one, two))
                if not known or order.index(kind) < order.index(known.kind):
                    best[one, two] = link
    yield from best.values()
