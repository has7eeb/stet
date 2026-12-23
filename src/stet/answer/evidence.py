"""What an answer may be built from: the passages of this person, whether each one applies on the day of the question
and why, and what is already known about sentences in them that do not agree. All of it comes from code and dates.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from typing import Literal

from psycopg import Connection
from pydantic import BaseModel

from stet.answer.applies import Pair, bring_applicable, disagreements, standing, why
from stet.answer.sentences import lead_in
from stet.dates import Status
from stet.search.find import Hit

# Opens a new session for the person who asked. Every look at the documents goes through one.
Session = Callable[[], AbstractContextManager[Connection]]
MAX_PASSAGES = 10
MAX_BYTES = 12_000


class Quote(BaseModel):
    source: int
    start: int
    end: int
    # The line above a list, such as "You must not:", when the quote is an item of that list
    lead: str = ""


class Source(BaseModel):
    document: str
    title: str
    version: str
    heading: str
    page: int | None
    place: int
    text: str
    source_name: str
    authority: int
    owner: str | None
    url: str | None
    licence: str | None
    synthetic: bool
    published_on: date | None
    file_changed_on: date | None
    valid_from: date | None
    valid_to: date | None
    # Whether it applies on the day of the question, and one sentence that says why
    status: Status
    reason: str
    publisher_note: str | None


Difference = Literal["conflicting", "outdated", "not in force yet", "different scope", "unclear"]
# The label of a finding, how the page calls it, and a sentence for a finding that a model decided. The words of a
# model are never shown.
DIFFERENCES: dict[str, tuple[Difference, str]] = {
    "real conflict": ("conflicting", "These two sentences do not agree, and no date or scope explains it."),
    "replaced": ("outdated", "One of these was replaced by the other."),
    "not in force yet": ("not in force yet", "One of these does not apply yet."),
    "different scope": ("different scope", "These two are about different cases, so both can be right."),
}
UNCLEAR: tuple[Difference, str] = (
    "unclear",
    "These two sentences differ. The documents do not show which one applies.",
)


class Disagreement(BaseModel):
    state: Difference
    reason: str
    one: Quote
    other: Quote


def show(hit: Hit, on: date, today: date) -> Source:
    made = ("text", "place", "status", "reason")
    return Source(
        text=hit.body,
        place=hit.ordinal,
        status=standing(hit, on, today),
        reason=why(hit, on, today),
        **{k: getattr(hit, k) for k in Source.model_fields if k not in made},
    )


def full_title(source: Source) -> str:
    """What the reader sees above a passage. A name or a number from here does not need to stand in the quote too."""
    return f"{source.title} {source.version} {source.heading}"


def known_pairs(conn: Connection, hits: list[Hit], on: date, today: date) -> list[Pair]:
    # The one place that calls `disagreements`. With its new form this line becomes (conn, hits, on, today).
    return disagreements(conn, hits)


def quote(sources: list[Source], n: int, start: int, end: int) -> Quote:
    return Quote(source=n, start=start, end=end, lead=lead_in(sources[n].text, start))


def differences(conn: Connection, hits: list[Hit], on: date, today: date) -> list[Disagreement]:
    sources, place = [show(h, on, today) for h in hits], {h.passage_id: n for n, h in enumerate(hits)}
    found = []
    for pair in known_pairs(conn, hits, on, today):
        sides = (
            (pair.one_passage, pair.one_starts, pair.one_ends),
            (pair.other_passage, pair.other_starts, pair.other_ends),
        )
        if any(not 0 <= a < b <= len(sources[place[p]].text) for p, a, b in sides):
            continue
        state, fixed = DIFFERENCES.get(pair.label, UNCLEAR)
        one, other = (quote(sources, place[p], a, b) for p, a, b in sides)
        reason = pair.reason if pair.decided_by == "rules" else fixed
        found.append(Disagreement(state=state, reason=reason, one=one, other=other))
    return found


class Evidence(BaseModel):
    passages: list[int]
    sources: list[Source]
    disagreements: list[Disagreement]


def gather(session: Session, hits: list[Hit], on: date, today: date) -> Evidence:
    """Adds the version that applies on the day, puts it first, and keeps what fits in one prompt."""
    with session() as conn:
        kept, size = [], 0
        for hit in bring_applicable(conn, hits, on, today)[:MAX_PASSAGES]:
            size += len(hit.body.encode())
            if kept and size > MAX_BYTES:
                break
            kept.append(hit)
        return Evidence(
            passages=[h.passage_id for h in kept],
            sources=[show(h, on, today) for h in kept],
            disagreements=differences(conn, kept, on, today),
        )
