"""The six things an investigation can look at. None of them can change anything.

Each call opens a session of its own for the person who asked, so the database decides what exists. The model never
gives a name or a number of its own to the database: it names a document by a label that an earlier result gave it.
A label that was never given, a document that is hidden by now, and an empty result all give the same reply.
"""

import json
import re
from collections.abc import Callable
from datetime import date
from typing import Any, NamedTuple

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel

from stet.agent.step import Action, Step
from stet.answer.applies import standing, why
from stet.answer.claims import has_strange_letters, verdicts
from stet.answer.evidence import Disagreement, Quote, Session, differences
from stet.answer.sentences import in_full
from stet.search.find import Hit, Search, details

MAX_RESULT = 5_000
MAX_TEXT = 700
OPEN_SQL = """
SELECT p.id FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id
WHERE d.key = %(key)s AND v.label = %(label)s AND p.ordinal >= %(place)s ORDER BY p.ordinal LIMIT 12
"""
# The first passage stands for its version
VERSIONS_SQL = """
SELECT (SELECT p.id FROM stet.passages p WHERE p.version_id = v.id ORDER BY p.ordinal LIMIT 1)
FROM stet.document_versions v JOIN stet.documents d ON d.id = v.document_id
WHERE d.key = %(key)s ORDER BY v.valid_from DESC NULLS LAST, v.id DESC LIMIT 12
"""
LINKS_SQL = """
SELECT k.kind, k.from_document = d.id AS outward, k.passage_id, k.starts_at, k.ends_at,
  (SELECT p.id FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id WHERE v.document_id = o.id
   ORDER BY v.valid_from DESC NULLS LAST, v.id DESC, p.ordinal LIMIT 1) AS other
FROM stet.documents d JOIN stet.links k ON d.id IN (k.from_document, k.to_document)
JOIN stet.documents o ON o.id = CASE WHEN k.from_document = d.id THEN k.to_document ELSE k.from_document END
WHERE d.key = %(key)s ORDER BY k.kind <> 'replaces', k.id LIMIT 10
"""
FINDINGS_SQL = """
SELECT f.one_passage, f.other_passage FROM stet.findings f WHERE f.label <> 'same meaning' AND EXISTS (
  SELECT 1 FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id
  WHERE p.id IN (f.one_passage, f.other_passage) AND d.key = %(key)s AND v.label = %(label)s)
ORDER BY f.label <> 'real conflict', f.id LIMIT 6
"""
FACTS_SQL = """
SELECT f.kind, f.amounts, f.passage_id, f.starts_at, f.ends_at FROM stet.facts f JOIN stet.passages p ON p.id = f.passage_id
JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id
WHERE d.key = %(key)s AND v.label = %(label)s ORDER BY p.ordinal, f.starts_at, f.id LIMIT 20
"""
# From the document's side of a link, and from the other side
KINDS = {
    "replaces": ("replaces", "is replaced by"),
    "refers to": ("refers to", "is referred to by"),
    "applies to": ("applies to", "is covered by"),
    "repeats": ("repeats", "is repeated by"),
}
LINK = re.compile(r"://|www\.|@|\.\w{2,}/", re.I)


class Done(BaseModel):
    """One step of an investigation, as the reader sees it."""

    did: str
    asked: str
    found: str


class Version(NamedTuple):
    key: str
    label: str
    title: str


class Result(NamedTuple):
    # What the model reads next, never much longer than MAX_RESULT, and the same in a few words for the record
    reply: str
    found: str


EMPTY = Result("Nothing was found.", "nothing")
AGAIN = Result(
    "You already asked this. Choose another step, or finish.", "nothing new, because this was already asked"
)
DID: dict[Action, str] = {
    "search": "Searched for",
    "open": "Read",
    "versions": "Looked for the versions of",
    "links": "Looked for documents linked to",
    "disagreements": "Looked for known disagreements with",
    "facts": "Looked for amounts, dates and duties in",
}


def count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def shown_words(text: str) -> str:
    """The search words come from a model that has read the documents, so the reader sees them only when they are plain
    words. They never look like a message, a link or a verdict."""
    plain = " ".join(text.split())
    if len(plain) > 80 or has_strange_letters(plain) or LINK.search(plain) or verdicts(plain):
        return "words that are not shown here"
    return f"“{plain}”"


class Tools:
    def __init__(self, session: Session, search: Search, on: date, today: date) -> None:
        self._session, self._search, self.on, self.today = session, search, on, today
        self.passages: dict[int, Hit] = {}
        self.versions: dict[str, Version] = {}
        # Every passage that any step has read, also those that did not fit in its reply
        self._read: dict[int, Hit] = {}
        self._steps: list[Done] = []

    def number(self, hit: Hit) -> int:
        """The number of a passage, the same one each time it is found."""
        known = next((n for n, h in self.passages.items() if h.passage_id == hit.passage_id), None)
        if known is None:
            known = len(self.passages) + 1
            self.passages[known] = hit
        return known

    def label(self, hit: Hit) -> str:
        version = Version(hit.document, hit.version, hit.title)
        known = next((k for k, v in self.versions.items() if v == version), None)
        if known is None:
            known = f"D{len(self.versions) + 1}"
            self.versions[known] = version
        return known

    def about(self, hit: Hit) -> dict:
        return {
            "document": self.label(hit),
            "title": hit.title,
            "version": hit.version,
            "status": standing(hit, self.on, self.today),
            "why": why(hit, self.on, self.today),
        }

    def passage(self, hit: Hit) -> dict:
        text = hit.body if len(hit.body) <= MAX_TEXT else f"{hit.body[:MAX_TEXT]} […]"
        return {
            "passage": self.number(hit),
            **self.about(hit),
            "place": hit.ordinal,
            "heading": hit.heading[:200],
            "text": text,
        }

    def run(self, step: Step, repeated: bool = False) -> Result:
        """Runs one step and records it. The same step a second time is recorded and not run."""
        version = None if step.action == "search" else self.versions.get(step.document.upper())
        if step.action == "search":
            asked = shown_words(step.text)
        else:
            asked = f"{version.title}, {version.label}" if version else "a document that was not found"
        if repeated:
            result = AGAIN
        elif step.action == "search":
            result = self._find(step.text)
        else:
            result = self._look(step, version) if version else EMPTY
        self._steps.append(Done(did=DID[step.action], asked=asked, found=result.found))
        return result

    def trail(self, conn: Connection) -> list[Done]:
        """The steps, or none of them when something that they read is hidden or different by now. A step can give away
        a document that it does not name, by a number or by words that the model read there."""
        same = details(conn, list(self._read)) == list(self._read.values())
        return list(self._steps) if same else []

    def _details(self, conn: Connection, ids: list[int]) -> list[Hit]:
        return self._remember(details(conn, ids))

    def _remember(self, hits: list[Hit]) -> list[Hit]:
        for hit in hits:
            self._read.setdefault(hit.passage_id, hit)
        return hits

    def _find(self, text: str) -> Result:
        if not text.strip():
            return EMPTY
        return self.list_passages(self._search(self._session(), text, keep=5).kept)

    def list_passages(self, hits: list[Hit]) -> Result:
        return self._list(self._remember(hits), self.passage, "passage")

    def _look(self, step: Step, version: Version) -> Result:
        look: Callable[[Connection, dict], Result] = {
            "open": self._open,
            "versions": self._versions,
            "links": self._links,
            "disagreements": self._disagreements,
            "facts": self._facts,
        }[step.action]
        with self._session() as conn:
            return look(conn, {"key": version.key, "label": version.label, "place": step.place})

    def _list(self, items: list, make: Callable[[Any], dict], one: str) -> Result:
        """As many items as fit. The model is told how many did not."""
        if not items:
            return EMPTY
        reply, size = [], 0
        for item in items:
            made = make(item)
            size += len(json.dumps(made, ensure_ascii=False))
            if reply and size > MAX_RESULT - 100:
                break
            reply.append(made)
        left = len(items) - len(reply)
        return Result(
            json.dumps({"found": reply, "not shown": left}, ensure_ascii=False), count(len(items), one)
        )

    def _open(self, conn: Connection, where: dict) -> Result:
        hits = self._details(conn, [row[0] for row in conn.execute(OPEN_SQL, where)])
        return self.list_passages(hits)

    def _versions(self, conn: Connection, where: dict) -> Result:
        hits = self._details(conn, [row[0] for row in conn.execute(VERSIONS_SQL, where)])
        return self._list(hits, self.about, "version")

    def _links(self, conn: Connection, where: dict) -> Result:
        with conn.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(LINKS_SQL, where).fetchall()
        ids = [row[k] for row in rows for k in ("passage_id", "other") if row[k]]
        hits = {h.passage_id: h for h in self._details(conn, ids)}
        rows = [row for row in rows if row["passage_id"] in hits and row["other"] in hits]

        def link(row: dict) -> dict:
            proof = hits[row["passage_id"]]
            return {
                "this document": KINDS[row["kind"]][0 if row["outward"] else 1],
                **self.about(hits[row["other"]]),
                "passage": self.number(proof),
                "proof": in_full(proof.body, row["starts_at"], row["ends_at"])[:MAX_TEXT],
            }

        return self._list(rows, link, "link")

    def _disagreements(self, conn: Connection, where: dict) -> Result:
        ids = [p for row in conn.execute(FINDINGS_SQL, where) for p in row]
        hits = self._details(conn, list(dict.fromkeys(ids)))

        def side(quote: Quote) -> dict:
            hit = hits[quote.source]
            return {
                "passage": self.number(hit),
                "document": self.label(hit),
                "title": hit.title,
                "version": hit.version,
                "text": in_full(hit.body, quote.start, quote.end)[:MAX_TEXT],
            }

        # Both passages of another pair can be here by chance. Only pairs with this document count.
        mine = [
            d
            for d in differences(conn, hits, self.on, self.today)
            if any((hits[q.source].document, hits[q.source].version) == (where["key"], where["label"]) for q in (d.one, d.other))
        ]  # fmt: skip

        def pair(d: Disagreement) -> dict:
            return {"state": d.state, "why": d.reason, "one": side(d.one), "other": side(d.other)}

        return self._list(mine, pair, "disagreement")

    def _facts(self, conn: Connection, where: dict) -> Result:
        with conn.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(FACTS_SQL, where).fetchall()
        hits = {h.passage_id: h for h in self._details(conn, list({row["passage_id"] for row in rows}))}

        def fact(row: dict) -> dict:
            hit = hits[row["passage_id"]]
            return {
                "passage": self.number(hit),
                "kind": row["kind"],
                "amounts": row["amounts"][:8],
                "text": in_full(hit.body, row["starts_at"], row["ends_at"])[:MAX_TEXT],
            }

        return self._list([r for r in rows if r["passage_id"] in hits], fact, "fact")
