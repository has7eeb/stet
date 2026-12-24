"""Finds links between documents in their own words: one names another, replaces it, or says that it applies to it.

A document is known by its title, by the short code in that title, such as "ABC 12/34", and by what the title is about.
Every link keeps the sentence that proves it. A link between two documents is worked out from the documents of their two
access groups only, so a hidden document can never add a visible link, change it or take it away.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from datetime import date
from typing import Literal, NamedTuple

from stet.answer.claims import denies
from stet.answer.sentences import sentences
from stet.graph.facts import first_day

LinkKind = Literal["replaces", "refers to", "applies to", "repeats"]
CODE = re.compile(r"\b([A-Z]{2,}?)s?\)?[ -]?(\d+(?:/\d+)?)\b")
# "Payment guidance note 05/11" is a code too, when the words in front stand for the letters
NUMBERED = re.compile(r"\b((?:[a-z]+ ){1,2}[a-z]+) (\d+/\d+)\b", re.I)
NEXT_CODE = re.compile(r"(?:,? and |,? or |, )(\d+/\d+)\b")
REPLACES = re.compile(r"\b(?:replaces?|replaced|replacing|supersedes?|superseded|withdraws)\b:?", re.I)
# The document that holds the sentence must speak about itself: "this note", "it", or nothing in front of "Replaces:"
ITSELF = re.compile(r"\b(?:this|it)\b|^[\W\d]*$", re.I)
PART = re.compile(
    r"\b(?:parts?|sections?|provisions?|paragraphs?|annex(?:es)?|appendix|chapters?|tables?|guidance on)\b",
    re.I,
)
APPLIES = re.compile(r"\s+(?:still |also )?appl(?:y|ies)\b", re.I)
APPLIES_TO = re.compile(r"\bappl(?:y|ies) to (?:the |our )?$", re.I)
UNDER = re.compile(r"\b(?:under|follows?) (?:the |our )?$", re.I)
# The last word of a title, or of the part before its colon, when it says what sort of document this is
SORTS = {"certificate", "checklist", "guidance", "guide", "handbook", "letter", "memo", "minutes", "note", "notice", "paper",
         "performance", "plan", "playbook", "policy", "procedure", "record", "report", "review", "statement"}  # fmt: skip
TAIL = re.compile(r"\s*\([^()]*\)$|,? v(?:ersion )?\d[\d.]*$", re.I)
# "It replaces ABC 12 and ABC 13, but only for contractors" leaves the old notes in force for everybody else
CONDITION = re.compile(
    r"(?:(?:,|,? and|,? or) (?:[A-Z]+ ?)?\d+(?:/\d+)?)*,?(?: but)? "
    r"(?:only|for|if|unless|except|until|when|where|in part|partly|subject to|to the extent|as far as)\b",
    re.I,
)
ANY = re.compile(r"\ban? $", re.I)
SHORT_END = re.compile(r"(?: (?:and|&|in|for|of))+$")
WORDS = re.compile(r"\w+")
# A name of one or two common words would match ordinary sentences
SHORTEST_NAME = 3
# So many documents may be about one job. A name with more owners than this says too little.
MOST_FOR_ONE_JOB = 5
# Between "replaces" and the name there may be a short list, but not another statement: "replaces our letter and refers to"
FARTHEST = 100
STATEMENT = re.compile(
    r"\b(?:refers?|relates?|appl(?:y|ies)|amends?|updates?|supplements?|complements?|extends?|follows?|builds?|cites?"
    r"|mentions?|quotes?|explains?|describes?|supports?|see|read|should|must|may|will|can|is|are|has|have|does|do)\b",
    re.I,
)


class Text(NamedTuple):
    passage_id: int
    document_id: int
    title: str
    body: str
    access_group: int = 0
    draft: bool = False
    # Written by an outside publisher and not by the organisation
    outside: bool = False


class Link(NamedTuple):
    kind: LinkKind
    from_document: int
    to_document: int
    passage_id: int
    start: int
    end: int
    from_day: date | None = None


class Name(NamedTuple):
    text: str
    # Whether capital letters must be the same, because the words alone are ordinary ones
    exact: bool
    # 0 for a name of its own, 1 for the job or customer that comes first in the title, 2 for one mentioned later in it
    rank: int


class Mention(NamedTuple):
    start: int
    end: int
    rank: int
    documents: frozenset[int]


def codes(text: str) -> list[tuple[str, int, int]]:
    """Every short code with its place, in one form: "ABC 5/11" for "ABC 05/11" and "Acme business code 05/11"."""

    def code(letters: str, number: str) -> str:
        return f"{letters.upper()} {'/'.join(part.lstrip('0') or '0' for part in number.split('/'))}"

    found = []
    for m in CODE.finditer(text):
        found.append((code(m[1], m[2]), *m.span()))
        while "/" in m[2] and (more := NEXT_CODE.match(text, found[-1][2])):
            found.append((code(m[1], more[1]), *more.span(1)))
    for m in NUMBERED.finditer(text):
        found.append((code("".join(w[0] for w in m[1].split()), m[2]), *m.span()))
    return found


def names(title: str) -> Iterator[Name]:
    """What other documents may call the document with this title, apart from its code."""
    title = TAIL.sub("", title.strip())
    sort = title.split()[-1].lower() in SORTS if title else False
    if len(title.split()) >= SHORTEST_NAME:
        yield Name(title, not sort, 0)
        # "Prices 2025" is also "the prices of 2025". With its year the name is no ordinary phrase.
        if edition := re.fullmatch(r"(.+) ((?:19|20)\d\d)", title):
            yield from (
                Name(form.format(*edition.groups()), False, 0)
                for form in ("{0} of {1}", "{0} for {1}", "{1} {0}")
            )
    first, _, rest = re.sub(r" [-–] ", ": ", title).partition(": ")
    about = rest.split(",")[0].strip().removeprefix("The ")
    if not first.split() or not about:
        return
    capitals = len(about.split()) > 1 and all(w[0].isupper() for w in about.split())
    last = first.split()[-1].lower()
    if any(start < 40 for _, start, _ in codes(first)):
        if capitals and about.split()[-1].lower() in SORTS:
            yield Name(about, True, 0)
    elif last in SORTS:
        for subject in {about, about.split(" and ")[0]}:
            yield Name(f"{last} on {subject}", False, 0)
            yield Name(f"{last} on the {subject}", False, 0)
        # What a guide is about is only a subject, but a record or a report is about something with a name of its own
        named = last not in {"guidance", "guide"} or about.split()[-1].lower() in SORTS
        if named and (capitals or len(about.split()) >= SHORTEST_NAME):
            yield Name(about, True, 2)
    elif len(job := first.split()) > 1 and rest[0].islower() and not SORTS & set(first.lower().split()):
        # "River bridge painting: bid summary". Small letters after the colon tell what sort of paper this is.
        yield Name(first, False, 1)
        if len(job) >= SHORTEST_NAME:
            yield Name(SHORT_END.sub("", " ".join(job[:-1])), False, 1)


def series(title: str) -> set[str]:
    return {code.split()[0] for code, start, _ in codes(title) if start < 40}


class Names:
    """Finds the names of documents in a sentence, as they are known to someone who reads certain access groups."""

    def __init__(self, texts: Iterable[Text]) -> None:
        self._codes: dict[str, set[tuple[int, int]]] = defaultdict(set)
        # By their first word, so that a sentence is read once and not once for each title
        self._names: dict[str, dict[Name, set[tuple[int, int]]]] = defaultdict(lambda: defaultdict(set))
        for document, title, group in {(t.document_id, t.title, t.access_group) for t in texts}:
            for code, start, _ in codes(title):
                if start < 40:
                    self._codes[code].add((document, group))
            for name in names(title):
                # A title such as "* * *" has no word to look for
                for word in WORDS.findall(name.text.lower())[:1]:
                    self._names[word][name].add((document, group))

    def candidates(self, text: str) -> list[tuple[int, int, int, set[tuple[int, int]]]]:
        """Every name that stands in the text, with all its owners. Who may know it is decided afterwards."""
        found = [(a, z, 0, self._codes[c]) for c, a, z in codes(text) if c in self._codes]
        small = text.lower()
        for word in WORDS.finditer(small):
            for name, owners in self._names.get(word[0], {}).items():
                a, z = word.start(), word.start() + len(name.text)
                there = text[a:z] == name.text if name.exact else small[a:z] == name.text.lower()
                # "A payment policy" is any payment policy
                if (
                    there
                    and not ANY.search(text[:a])
                    and not re.match(r"\w| [A-Z]" if name.exact else r"\w", text[z : z + 2])
                ):
                    found.append((a, z, name.rank, owners))
        return found


def _known(candidates: list, groups: set[int]) -> list[Mention]:
    """The names that these two groups together would see. The longest one at a place counts, then the lowest rank."""
    seen = []
    for a, z, rank, owners in candidates:
        if documents := frozenset(d for d, g in owners if g in groups):
            seen.append(Mention(a, z, rank, documents))
    kept: list[Mention] = []
    for m in sorted(seen, key=lambda m: (m.start - m.end, m.rank, m.start)):
        if all(m.end <= k.start or m.start >= k.end for k in kept) and len(m.documents) <= (
            MOST_FOR_ONE_JOB if m.rank == 1 else 1
        ):
            kept.append(m)
    return sorted(kept)


def _says(words: re.Pattern[str], before: str) -> bool:
    found = words.search(before)
    return bool(found) and not denies(before[: found.start()][-20:])


def _kind(
    text: str, own: int, m: Mention, mentions: list[Mention], one_series: bool
) -> tuple[LinkKind, bool]:
    """What the sentence says about the document it names, and whether the link starts at that document."""
    before, after = text[: m.start], text[m.end :]
    for verb in REPLACES.finditer(before):
        subject, between = before[: verb.start()], before[verb.end() :]
        others = [k for k in mentions if k.end <= verb.start() and own not in k.documents]
        passive = re.match(r"\s*by\b", between)
        speaks = ITSELF.search(subject) or any(own in k.documents for k in mentions if k.end <= verb.start())
        whole = not PART.search(subject) and not PART.search(between)
        # "Replaced" without "by" tells about something else: "ABC 12, which replaced ABC 11"
        active = not verb[0].lower().startswith(("replaced", "superseded"))
        if (
            not speaks
            or others
            or not whole
            or denies(subject[-20:])
            or CONDITION.match(after)
            or len(between) > FARTHEST
            or STATEMENT.search(between)
        ):
            continue
        if passive or active:
            return "replaces", bool(passive)
    # A note that tells when another note of its own series applies is not a case to which that note applies
    if not one_series and (APPLIES.match(after) or _says(UNDER, before)):
        return "applies to", True
    if _says(APPLIES_TO, before):
        return "applies to", False
    return "refers to", False


def links(texts: list[Text]) -> Iterator[Link]:
    everyone = Names(texts)
    groups = sorted({t.access_group for t in texts})
    order: list[LinkKind] = ["replaces", "applies to", "refers to"]
    # The strongest kind counts, and for one kind a sentence outside a draft is the better proof
    best: dict[tuple[int, int], tuple[tuple[int, bool], Link]] = {}
    days: dict[tuple[int, int, bool], dict[date, Link]] = defaultdict(dict)
    group_of = {t.document_id: t.access_group for t in texts}
    outside = {t.document_id for t in texts if t.outside}
    series_of = {t.document_id: series(t.title) for t in texts}
    for t in texts:
        for start, end in sentences(t.body):
            text = t.body[start:end]
            if not (candidates := everyone.candidates(text)):
                continue
            for group in groups:
                mentions = _known(candidates, {t.access_group, group})
                for m in mentions:
                    for other in sorted(m.documents):
                        if other == t.document_id or t.document_id in m.documents or group_of[other] != group:
                            continue
                        # An outside publisher does not know the papers of the organisation. The words only look alike.
                        if t.outside and other not in outside:
                            continue
                        kind, turned = _kind(
                            text,
                            t.document_id,
                            m,
                            mentions,
                            bool(series_of[t.document_id] & series_of[other]),
                        )
                        pair = (other, t.document_id) if turned else (t.document_id, other)
                        link = Link(kind, *pair, t.passage_id, start, end)
                        if kind == "replaces" and (day := first_day(text)):
                            days[*pair, t.draft].setdefault(day, link._replace(from_day=day))
                        rank = order.index(kind), t.draft
                        if pair not in best or rank < best[pair][0]:
                            best[pair] = rank, link
    for pair, ((_, draft), link) in best.items():
        # The days in a draft count only when nothing else says it. The sentence with the day is then the proof. Of two
        # different days the later one counts, because only then is it sure that the old document no longer applies.
        known = days[*pair, draft]
        yield known[max(known)] if known else link
