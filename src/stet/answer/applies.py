"""Works out which version of a document applies on the day that the question is about, and why another one does not.

All of it is plain code and dates. It runs inside `user_session`, so a version, a link or a finding that this person
may not read does not exist here.
"""

import re
from calendar import monthrange
from datetime import date, timedelta

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel

from stet.dates import Status, status
from stet.graph.compare import editions, on_the_day
from stet.graph.facts import DATE, MONTHS, dates
from stet.search.find import Hit, details

# For a passage, the closest one in each version that could apply instead: the other versions of its document, then the
# documents that replaced it, one after the other, or for an earlier day the ones that it replaced. UNION drops what it
# has seen before, so links that go round in a circle end.
INSTEAD_SQL = """
WITH RECURSIVE here AS (
  SELECT p.embedding, v.id AS version, v.document_id AS document
  FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id WHERE p.id = %(passage)s
), family (id) AS (
  SELECT document FROM here
  UNION
  SELECT CASE WHEN %(state)s = 'replaced' THEN r.from_document ELSE r.to_document END
  FROM family f JOIN stet.replacements r ON r.confirmed AND %(state)s <> 'draft'
    AND f.id = CASE WHEN %(state)s = 'replaced' THEN r.to_document ELSE r.from_document END
)
SELECT near.id FROM here, family f JOIN stet.document_versions v ON v.document_id = f.id, LATERAL (
  SELECT p.id, p.embedding <=> here.embedding AS distance FROM stet.passages p
  WHERE p.version_id = v.id ORDER BY 2, p.id LIMIT 1
) near
WHERE v.id <> here.version
ORDER BY f.id <> here.document, near.distance, near.id
"""
FINDINGS_SQL = """
SELECT label, kind, reason, decided_by, from_day, one_passage, one_starts, one_ends, other_passage, other_starts, other_ends
FROM stet.findings WHERE one_passage = ANY(%(ids)s) AND other_passage = ANY(%(ids)s)
ORDER BY id
"""
# Only a real conflict is worth a passage that the search did not find
CONFLICTS_SQL = """
SELECT DISTINCT CASE WHEN one_passage = ANY(%(shown)s) THEN other_passage ELSE one_passage END
FROM stet.findings WHERE label = 'real conflict'
AND (one_passage = ANY(%(shown)s) AND other_passage <> ALL(%(known)s)
  OR other_passage = ANY(%(shown)s) AND one_passage <> ALL(%(known)s))
"""
# What the rules leave open is kept for a judge and not shown, because a warning must be right
NO_WARNING = ("same meaning", "unclear")
DOES_NOT_APPLY = ("replaced", "not yet in force", "draft")
MONTH = "|".join(MONTHS)
# "In the year to March 2025" names a period that a figure is about, not a day on which a rule applied
YEAR_TO = re.compile(
    rf"\b(?:year|quarter|half|months?) (?:to|up to|end(?:ing|ed)(?: on| in)?) (?:the )?(?:end of )?(?:{DATE.pattern})",
    re.I | re.A,
)
# So do "between July and December 2025" and "since March 2025"
PERIOD = re.compile(
    rf"\b(?:{MONTH})(?: to | and | ?[-–] ?)(?:{MONTH}) \d{{4}}\b|\bsince (?:{DATE.pattern})", re.I | re.A
)
# "In June last year". "The last year" is a period, and "higher than last year" compares.
LAST = re.compile(
    rf"\b(?:(the|this time|than|since|from|to|with|and|or|as|until) )?(?:({MONTH}) )?last (month|year)\b",
    re.I,
)
# "At the end of March 2025" is one day. The first months of a year are not.
EDGE = re.compile(
    rf"\b(end of|late(?: in)?|start of|beginning of|early(?: in)?) (?:in )?(?:({MONTH}) )?((?:19|20)\d\d)\b",
    re.I | re.A,
)


class Pair(BaseModel):
    """Two sentences that are about the same thing and differ, and why."""

    label: str
    reason: str
    decided_by: str
    one_passage: int
    one_starts: int
    one_ends: int
    other_passage: int
    other_starts: int
    other_ends: int


def question_date(question: str, today: date) -> date | None:
    """The one day, month or past year that a question names. Several dates, or none, give no answer."""

    def counted_back(m: re.Match[str]) -> str:
        if m[1]:
            return m[0]
        if m[3].lower() == "month":
            return f"{today.replace(day=1) - timedelta(days=1):%B %Y}"
        return f"{m[2] or 'in'} {today.year - 1}"

    def edge(m: re.Match[str]) -> str:
        last, year = m[1].lower().startswith(("end", "late")), int(m[3])
        if not m[2]:
            # Nobody can say which day is "early in 2025", and the end of a later year is often a goal
            return (
                f"{year}-{'12-31' if last else '01-01'}"
                if m[1].lower().endswith("of") and year <= today.year
                else " "
            )
        month = MONTHS[m[2].lower()]
        return f"{year}-{month:02}-{monthrange(year, month)[1] if last else 1:02}"

    named = set(dates(EDGE.sub(edge, PERIOD.sub(" ", YEAR_TO.sub(" ", LAST.sub(counted_back, question))))))
    if len(named) != 1:
        return None
    # shortcut: a month counts as its 15th day and a year as 1 July, so a change inside it is only seen in the dates of
    # the sources. Show both versions when the day of a question can be a period.
    parts = [int(p) for p in named.pop().split("-")]
    if len(parts) == 3:
        return date(*parts)
    if len(parts) == 2:
        return date(parts[0], parts[1], 15)
    return date(parts[0], 7, 1) if parts[0] < today.year else None


def _start(hit: Hit) -> date | None:
    return hit.valid_from or hit.replaces_from


def _looks_back(hit: Hit, on: date) -> bool:
    """A record that was published after this day and is about a time that was over by then, such as "Site report,
    October 2026". It is no rule, so it does not start on the day of its publication. When something else came before
    it, that applied instead."""
    published = hit.published_on
    if not published or published <= on or _start(hit) or hit.follows:
        return False
    # "Statement 2026, year to March 2026" is the yearly edition of a paper, and the one before it applied until then
    named = [d.split("-") for d in dates(YEAR_TO.sub(" ", f"{hit.title}, {hit.version}")) if len(d) > 4]
    # The day itself can be the one on which it was published: "Reported 14 July 2026"
    return any(
        date(y, m, *day) < published if day else date(y, m, monthrange(y, m)[1]) <= published
        for y, m, *day in ([int(part) for part in d] for d in named)
    )


def standing(hit: Hit, on: date, today: date) -> Status:
    published_later = hit.published_on if hit.published_on and hit.published_on > on else None
    if _looks_back(hit, on):
        published_later = None
    return status(
        on=on,
        today=today,
        valid_from=_start(hit) or published_later,
        valid_to=hit.valid_to,
        replaced_from=hit.replaced_from,
        # Like the label of a publisher, this is known for today only
        publisher_status="out of date"
        if hit.replaced_already and hit.publisher_status != "draft"
        else hit.publisher_status,
    )


def _long(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def _last_day(hit: Hit) -> date | None:
    replaced = hit.replaced_from and hit.replaced_from > date.min and hit.replaced_from - timedelta(days=1)
    if replaced and (not hit.valid_to or replaced <= hit.valid_to):
        return replaced
    return hit.valid_to


def why(hit: Hit, on: date, today: date) -> str:
    """One plain sentence about the standing of a source, made from its dates and links only."""
    claim = hit.replaced_claim
    return _why(hit, on, today) + (
        f" {claim} says that it replaces this, but that is not confirmed." if claim else ""
    )


def _why(hit: Hit, on: date, today: date) -> str:
    state, day = standing(hit, on, today), "today" if on == today else f"on {_long(on)}"
    happened = not hit.replaced_from or hit.replaced_from <= on
    by = f" by {hit.replaced_by}" if hit.replaced_by and happened else ""
    start, end = _start(hit), _last_day(hit)
    if state == "draft":
        return "This is a draft. Nobody has approved it."
    if _looks_back(hit, on):
        return "This is a record of an earlier time."
    if state == "not yet in force":
        if start:
            return f"This starts on {_long(start)}, so it does not apply {day}."
        return f"This was published on {_long(hit.published_on)}, so it does not apply {day}." if hit.published_on else ""  # fmt: skip
    if state == "replaced":
        if end and end < on:
            return f"This ended on {_long(end)}{' and was replaced' + by if by else ''}, so it does not apply {day}."
        if hit.publisher_status == "out of date":
            return f"The publisher marks this as out of date{'. It was replaced' + by if by else ''}."
        return f"This was replaced{by}."
    if state == "current":
        if start:
            return f"This applies from {_long(start)}{f' to {_long(end)}' if end else ''}."
        if hit.publisher_status == "current":
            return f"The publisher lists this as current{f' until {_long(end)}' if end else ''}."
        return f"This applied until {_long(end)}." if end else ""
    if hit.publisher_status == "out of date":
        return "The publisher marks this as out of date now, and does not say when it ended."
    return "The document does not say when it applies" + (
        f". Another document says it was replaced{by}." if by else "."
    )


def bring_applicable(conn: Connection, hits: list[Hit], on: date, today: date) -> list[Hit]:
    """Puts the version that applies on the day in front of the ones that do not, also when the search missed it."""
    out: list[Hit] = []
    known = {h.passage_id for h in hits}
    for hit in hits:
        if (state := standing(hit, on, today)) in DOES_NOT_APPLY:
            rows = conn.execute(INSTEAD_SQL, {"passage": hit.passage_id, "state": state}).fetchall()
            instead = details(conn, [p for (p,) in rows])
            found = next((h for h in instead if standing(h, on, today) == "current"), None)
            if found and found.passage_id not in known:
                known.add(found.passage_id)
                out.append(found)
        out.append(hit)
    # What applies comes first. Inside each group the order of the search stays.
    return sorted(out, key=lambda h: standing(h, on, today) in DOES_NOT_APPLY)


def conflicts(conn: Connection, shown: list[int], known: list[int]) -> list[int]:
    """The passages outside `known` that contradict one that is shown."""
    return [row[0] for row in conn.execute(CONFLICTS_SQL, {"shown": shown, "known": known})]


def _followed(hit: Hit, on: date) -> bool:
    """Whether what came after it had started by this day."""
    return hit.replaced_already or bool(hit.replaced_from and hit.replaced_from <= on)


def _own_time(kind: str, texts: tuple[str, str], on: date) -> bool:
    """The sentences only differ in days that have come: "for bids from 1 October 2025", "for bids from 1 April
    2024". A day that is still to come is a promise or a last day, and a change of that has to be known."""
    one, other = (set(dates(text)) for text in texts)
    return kind == "date" and bool(one and other) and one != other and max(one | other) <= on.isoformat()


def needed(
    label: str, kind: str, one: Hit, other: Hit, texts: tuple[str, str], on: date, today: date
) -> bool:
    """Whether a reader has to know about this difference on that day. The rest stays in the database, because another
    day can need it. Two sentences that both apply and contradict each other are always shown."""
    if label in NO_WARNING:
        return False
    if label == "real conflict":
        return True
    states = [standing(h, on, today) for h in (one, other)]
    if label == "different scope":
        # Two papers of one collection are two months or two customers. An exception for one customer stands in
        # another collection than the general rule.
        # shortcut: a collection that holds rules and their exceptions hides them, tell papers apart by subject then
        return one.source != other.source and not {*states} & {*DOES_NOT_APPLY}
    if label == "replaced" and one.document != other.document and _own_time(kind, texts, on):
        return False
    # An ended version against a draft, or against another old one, leaves out the rule that applies
    ended = [h for h, state in zip((one, other), states, strict=True) if state == "replaced"]
    neither = all(state in DOES_NOT_APPLY for state in states)
    return not (neither and ended and all(_followed(h, on) for h in ended))


def disagreements(conn: Connection, hits: list[Hit], on: date, today: date) -> list[Pair]:
    """Which of the sources differ, and how on that day. Pairs that both apply and contradict each other come first.
    Only what a reader needs is given, and so the writing model gets no list of customers and months either."""
    by_id = {h.passage_id: h for h in hits}
    with conn.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(FINDINGS_SQL, {"ids": list(by_id)}).fetchall()
    for row in rows:
        one, other = by_id[row["one_passage"]], by_id[row["other_passage"]]
        since = row.pop("from_day")
        row["label"], row["reason"] = on_the_day(
            row["label"],
            row["reason"],
            standing(one, on, today),
            standing(other, on, today),
            one_line=editions(one.title, other.title),
            started=not since or since <= on,
        )
    shown = []
    for row in rows:
        pair, kind = Pair(**row), row["kind"]
        one, other = by_id[pair.one_passage], by_id[pair.other_passage]
        texts = one.body[pair.one_starts : pair.one_ends], other.body[pair.other_starts : pair.other_ends]
        if needed(pair.label, kind, one, other, texts, on, today):
            shown.append(pair)
    # Two sentences can differ in two kinds of amount, and that is one warning
    once = {
        (p.one_passage, p.one_starts, p.other_passage, p.other_starts): p
        for p in sorted(shown, key=lambda p: p.label == "real conflict")
    }
    return sorted(once.values(), key=lambda p: p.label != "real conflict")
