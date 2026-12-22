"""Finds the passages that best answer a question, among those the person may read.

Every query here runs inside `user_session`, so the database removes hidden passages before any ranking happens.
"""

import time
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from psycopg import Connection
from psycopg.rows import class_row

from stet.models.local import Floats
from stet.search.merge import merge


class QuestionEmbedder(Protocol):
    def question(self, text: str) -> Floats: ...


class PassageScorer(Protocol):
    def score(self, question: str, passages: list[str]) -> Floats: ...


@dataclass(frozen=True)
class Hit:
    passage_id: int
    document: str
    title: str
    version: str
    heading: str
    page: int | None
    ordinal: int
    body: str
    context: str
    source: str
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
    publisher_status: str | None
    publisher_note: str | None


@dataclass
class Found:
    kept: list[Hit]
    considered: int = 0
    milliseconds: dict[str, int] = field(default_factory=dict)


# Any of the words may match, because a person rarely uses exactly the words of the document.
WORDS_SQL = """
WITH asked AS (
  SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS query FROM unnest(to_tsvector('english', %(question)s))
)
SELECT p.id FROM stet.passages p, asked
WHERE p.words @@ asked.query
ORDER BY ts_rank_cd(p.words, asked.query, 1) DESC, p.id LIMIT %(limit)s
"""
# Compares the question with every readable passage. At this size that takes a few milliseconds and misses nothing.
# shortcut: no vector index, add one above about 50,000 passages (docs/decisions/0004-exact-vector-search.md)
MEANING_SQL = "SELECT id FROM stet.passages ORDER BY embedding <=> %s::vector, id LIMIT %s"
DETAILS_SQL = """
SELECT p.id AS passage_id, d.key AS document, d.title, v.label AS version, p.heading, p.page, p.ordinal, p.body, p.context,
       s.key AS source, s.name AS source_name, s.authority, d.owner, d.url, d.licence, d.synthetic,
       v.published_on, v.file_changed_on, v.valid_from, v.valid_to, v.publisher_status, v.publisher_note
FROM stet.passages p
JOIN stet.document_versions v ON v.id = p.version_id
JOIN stet.documents d ON d.id = v.document_id
JOIN stet.sources s ON s.id = d.source_id
WHERE p.id = ANY(%s)
"""


def by_words(conn: Connection, question: str, limit: int) -> list[int]:
    return [row[0] for row in conn.execute(WORDS_SQL, {"question": question, "limit": limit})]


def by_meaning(conn: Connection, vector: Floats, limit: int) -> list[int]:
    text = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
    return [row[0] for row in conn.execute(MEANING_SQL, (text, limit))]


def details(conn: Connection, passages: list[int]) -> list[Hit]:
    """The passages with everything a citation needs, in the order given."""
    with conn.cursor(row_factory=class_row(Hit)) as cursor:
        rows = {hit.passage_id: hit for hit in cursor.execute(DETAILS_SQL, (passages,))}
    return [rows[p] for p in passages if p in rows]


class Search:
    """Two searches, one merged list, then a slower and more careful sort of the best ones."""

    def __init__(self, embedder: QuestionEmbedder, reranker: PassageScorer, pool: int = 50) -> None:
        self._embedder, self._reranker, self._pool = embedder, reranker, pool

    def __call__(self, conn: Connection, question: str, keep: int = 8) -> Found:
        clock, times = time.perf_counter, {}
        start = clock()
        words = by_words(conn, question, self._pool)
        times["words"], start = round((clock() - start) * 1000), clock()
        meaning = by_meaning(conn, self._embedder.question(question), self._pool)
        times["meaning"], start = round((clock() - start) * 1000), clock()
        hits = details(conn, merge([words, meaning])[: self._pool])
        if hits:
            scores = self._reranker.score(question, [f"{h.context}\n{h.body}" for h in hits])
            hits = [hits[i] for i in (-scores).argsort(kind="stable")]
        times["reranking"] = round((clock() - start) * 1000)
        return Found(hits[:keep], len(set(words) | set(meaning)), times)
