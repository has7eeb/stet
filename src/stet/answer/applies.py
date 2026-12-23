"""Works out which version of a document applies on the day that the question is about, and why another one does not.

All of it is plain code and dates. It runs inside `user_session`, so a version, a link or a finding that this person
may not read does not exist here.
"""

from calendar import monthrange
from datetime import date, timedelta

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel

from stet.dates import Status, status
from stet.graph.facts import dates
from stet.search.find import Hit, details

VERSIONS_SQL = """
SELECT v.id, v.valid_from, v.valid_to, v.publisher_status,
       (SELECT min(k.from_day) FROM stet.links k WHERE k.to_document = d.id AND k.kind = 'replaces') AS replaced_from
FROM stet.document_versions v JOIN stet.documents d ON d.id = v.document_id
WHERE d.key = %(key)s
   OR d.id IN (SELECT k.from_document FROM stet.links k JOIN stet.documents o ON o.id = k.to_document
               WHERE o.key = %(key)s AND k.kind = 'replaces')
ORDER BY d.key <> %(key)s, v.valid_from DESC NULLS LAST, v.id DESC
"""
NEAREST_SQL = """
SELECT id FROM stet.passages WHERE version_id = %s
ORDER BY embedding <=> (SELECT embedding FROM stet.passages WHERE id = %s), id LIMIT 1
"""
FINDINGS_SQL = """
SELECT label, reason, decided_by, one_passage, one_starts, one_ends, other_passage, other_starts, other_ends
FROM stet.findings WHERE one_passage = ANY(%(ids)s) AND other_passage = ANY(%(ids)s) AND label <> 'same meaning'
ORDER BY label <> 'real conflict', id
"""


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
    named = set(dates(question))
    if len(named) != 1:
        return None
    parts = [int(p) for p in named.pop().split("-")]
    try:
        if len(parts) == 3:
            return date(*parts)
        if len(parts) == 2:
            return date(parts[0], parts[1], min(15, monthrange(*parts)[1]))
    except ValueError:
        return None
    return date(parts[0], 7, 1) if parts[0] < today.year else None


def standing(hit: Hit, on: date, today: date) -> Status:
    return status(
        on=on,
        today=today,
        valid_from=hit.valid_from or (hit.published_on if on < today else None),
        valid_to=hit.valid_to or (hit.replaced_from - timedelta(days=1) if hit.replaced_from else None),
        publisher_status=hit.publisher_status,
    )


def _long(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def why(hit: Hit, on: date, today: date) -> str:
    """One plain sentence about the standing of a source, made from its dates and links only."""
    state, day = standing(hit, on, today), "today" if on == today else f"on {_long(on)}"
    by = f" by {hit.replaced_by}" if hit.replaced_by else ""
    end = hit.valid_to or (hit.replaced_from - timedelta(days=1) if hit.replaced_from else None)
    if state == "draft":
        return "This is a draft. Nobody has approved it."
    if state == "not yet in force":
        start = hit.valid_from or hit.published_on
        return f"This starts on {_long(start)}, so it does not apply {day}." if start else ""
    if state == "replaced":
        if end:
            return f"This ended on {_long(end)}{' and was replaced' + by if by else ''}, so it does not apply {day}."
        return f"The publisher marks this as out of date{'. It was replaced' + by if by else ''}."
    if state == "current":
        if hit.valid_from:
            return f"This applies from {_long(hit.valid_from)}{f' to {_long(end)}' if end else ''}."
        return f"The publisher lists this as current{f' until {_long(end)}' if end else ''}."
    return "The document does not say when it applies" + (
        f". Another document says it was replaced{by}." if by else "."
    )


def bring_applicable(conn: Connection, hits: list[Hit], on: date, today: date) -> list[Hit]:
    """Puts the version that applies on the day in front of the ones that do not, also when the search missed it."""
    out: list[Hit] = []
    known = {h.passage_id for h in hits}
    for hit in hits:
        if standing(hit, on, today) in ("replaced", "not yet in force"):
            with conn.cursor(row_factory=dict_row) as rows:
                versions = rows.execute(VERSIONS_SQL, {"key": hit.document}).fetchall()
            for v in versions:
                end = v["valid_to"] or (
                    v["replaced_from"] - timedelta(days=1) if v["replaced_from"] else None
                )
                if status(on=on, today=today, valid_from=v["valid_from"], valid_to=end, publisher_status=v["publisher_status"]) != "current":  # fmt: skip
                    continue
                near = conn.execute(NEAREST_SQL, (v["id"], hit.passage_id)).fetchone()
                if near and near[0] not in known:
                    known.add(near[0])
                    out += details(conn, [near[0]])
                break
        out.append(hit)
    # What applies comes first. Inside each group the order of the search stays.
    return sorted(out, key=lambda h: standing(h, on, today) in ("replaced", "not yet in force", "draft"))


def disagreements(conn: Connection, hits: list[Hit]) -> list[Pair]:
    ids = [h.passage_id for h in hits]
    with conn.cursor(row_factory=dict_row) as rows:
        return [Pair(**row) for row in rows.execute(FINDINGS_SQL, {"ids": ids})]
