"""Finds the passages that best answer a question, among those the person may read.

Every query here runs inside `user_session`, so the database removes hidden passages before any ranking happens.
"""

import re
import time
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

import numpy as np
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
    # The first day of what replaced this version, and its name: a later version, or a document with a confirmed link
    replaced_from: date | None = None
    replaced_by: str | None = None
    # A document with a confirmed link replaced it, does not say when, and is in use today
    replaced_already: bool = False
    # The day from which this version says that it replaces another document
    replaces_from: date | None = None
    # A document that says it replaces this one, when that is not confirmed. It changes no date.
    replaced_claim: str | None = None
    # An earlier version, or a document with a confirmed link, applied before this one
    follows: bool = False


@dataclass
class Found:
    kept: list[Hit]
    milliseconds: dict[str, int] = field(default_factory=dict)


# BM25, the usual formula for ranking by words, with its usual settings: k1 = 1.2 and b = 0.75.
# A rare word counts for more than a common one, a repeated word counts a little more each time, and a long passage
# gets no advantage from its length. Length here is the number of different words. PostgreSQL's own ranking has no idea which words are rare, and in our tests it
# found the right passage half as often (docs/evaluation.md). Rarity is counted among the passages this person can
# read, so the order of the results says nothing about hidden ones. docs/bm25.md explains it with an example.
WORDS_SQL = """
WITH asked AS (
  SELECT array_agg(lexeme) AS words, string_agg(quote_literal(lexeme), ' | ')::tsquery AS any_word
  FROM unnest(to_tsvector('english', %(question)s))
), found AS (
  SELECT p.id, length(p.words) AS size, w.lexeme, cardinality(w.positions) AS times
  FROM asked JOIN stet.passages p ON p.words @@ any_word, unnest(p.words) w
  WHERE w.lexeme = ANY (asked.words)
), readable AS (
  SELECT count(*)::float8 AS passages, avg(length(words))::float8 AS size FROM stet.passages
), rarity AS (
  SELECT lexeme, ln(1 + (max(passages) - count(*) + 0.5) / (count(*) + 0.5)) AS weight FROM found, readable GROUP BY lexeme
)
SELECT found.id FROM found JOIN rarity USING (lexeme), readable
GROUP BY found.id
ORDER BY sum(weight * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * found.size / readable.size))) DESC, found.id
LIMIT %(limit)s
"""
# Compares the question with every readable passage. At this size that takes a few milliseconds and misses nothing.
# shortcut: no vector index, add one above about 50,000 passages (docs/decisions/0004-exact-vector-search.md)
MEANING_SQL = "SELECT id FROM stet.passages ORDER BY embedding <=> %s::vector, id LIMIT %s"
CLOSE_SQL = "SELECT id, 1 - (embedding <=> %s::vector) FROM stet.passages WHERE id = ANY(%s) AND embedding IS NOT NULL"
# How much closeness in meaning adds to the score of the second sort. For a question in everyday words the second model
# gives nearly every passage the same low score, and closeness then decides. Any weight from 5 to 12 does about as well
# (docs/search-phase-3.md).
CLOSENESS = 10
DETAILS_SQL = """
SELECT p.id AS passage_id, d.key AS document, d.title, v.label AS version, p.heading, p.page, p.ordinal, p.body, p.context,
       s.key AS source, s.name AS source_name, s.authority, d.owner, d.url, d.licence, d.synthetic,
       v.published_on, v.file_changed_on, v.valid_from, v.valid_to, v.publisher_status, v.publisher_note,
       r.from_day AS replaced_from, r.title AS replaced_by, b.from_day AS replaces_from, c.title AS replaced_claim,
       EXISTS (SELECT 1 FROM stet.replacements k WHERE k.from_document = d.id AND k.confirmed)
       OR EXISTS (SELECT 1 FROM stet.document_versions e WHERE e.document_id = d.id
                  AND e.publisher_status IS DISTINCT FROM 'draft'
                  AND coalesce(e.valid_from, e.published_on) < coalesce(v.valid_from, v.published_on)) AS follows,
       -- The version that says it must be in use. When the old document says it, any version of the newer one will do.
       EXISTS (SELECT 1 FROM stet.replacements k JOIN stet.document_versions n ON n.document_id = k.from_document
               JOIN stet.document_versions said ON said.id = k.said_by AND said.document_id IN (d.id, n.document_id)
               WHERE k.to_document = d.id AND k.confirmed AND k.from_day IS NULL
                 AND (said.id = n.id OR said.document_id = d.id)
                 AND n.publisher_status IN ('current', 'out of date')) AS replaced_already
FROM stet.passages p
JOIN stet.document_versions v ON v.id = p.version_id
JOIN stet.documents d ON d.id = v.document_id
JOIN stet.sources s ON s.id = d.source_id
LEFT JOIN LATERAL (
  SELECT k.from_day, k.title FROM stet.replacements k WHERE k.to_document = d.id AND k.confirmed
  UNION ALL
  SELECT coalesce(n.valid_from, n.published_on), n.label FROM stet.document_versions n
  WHERE n.document_id = d.id AND n.publisher_status IS DISTINCT FROM 'draft'
    AND coalesce(n.valid_from, n.published_on) > coalesce(v.valid_from, v.published_on)
  ORDER BY 1 NULLS LAST, 2 LIMIT 1
) r ON true
LEFT JOIN LATERAL (
  SELECT min(k.from_day) AS from_day FROM stet.replacements k
  WHERE k.from_document = d.id AND k.said_by = v.id AND k.confirmed
) b ON true
LEFT JOIN LATERAL (
  SELECT k.title FROM stet.replacements k WHERE k.to_document = d.id AND NOT k.confirmed ORDER BY k.id LIMIT 1
) c ON true
WHERE p.id = ANY(%s)
"""


def by_words(conn: Connection, question: str, limit: int) -> list[int]:
    return [row[0] for row in conn.execute(WORDS_SQL, {"question": question, "limit": limit})]


def as_text(vector: Floats) -> str:
    """The form that pgvector reads."""
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"


def by_meaning(conn: Connection, vector: Floats, limit: int) -> list[int]:
    return [row[0] for row in conn.execute(MEANING_SQL, (as_text(vector), limit))]


def closeness(conn: Connection, vector: Floats, passages: list[int]) -> dict[int, float]:
    return dict(conn.execute(CLOSE_SQL, (as_text(vector), passages)).fetchall())


def details(conn: Connection, passages: list[int]) -> list[Hit]:
    """The passages with everything a citation needs, in the order given."""
    with conn.cursor(row_factory=class_row(Hit)) as cursor:
        rows = {hit.passage_id: hit for hit in cursor.execute(DETAILS_SQL, (passages,))}
    return [rows[p] for p in passages if p in rows]


class WrongModel(Exception):
    pass


def check_model(conn: Connection, name: str) -> None:
    """Without this, a search by meaning would quietly return nonsense after a change of model."""
    row = conn.execute("SELECT stet.embedding_models()").fetchone()
    if row and set(row[0]) - {name}:
        raise WrongModel(
            f"The database holds vectors from {', '.join(row[0])}. This server uses {name}. Load again."
        )


# A number, or words in quotation marks. "The drivers' and passengers' rules" has none.
EXACT = re.compile(r"""\d|["“‘][^"“”‘’]*\w[^"“”‘’]*["”’]|(?<!\w)'[^']*\w[^']*'(?!\w)""")


class Search:
    """The search by meaning, then a slower and more careful sort of the best ones. A code such as "ABC 05/11" says
    little about a meaning, and a quotation asks for its very words. So a question with a number or a quotation is
    searched by its words as well."""

    def __init__(self, embedder: QuestionEmbedder, reranker: PassageScorer, pool: int = 40) -> None:
        self._embedder, self._reranker, self._pool = embedder, reranker, pool

    def __call__(self, session: AbstractContextManager[Connection], question: str, keep: int = 8) -> Found:
        """Both models work outside the session, so a waiting question does not hold a database connection."""
        clock, times = time.perf_counter, {}
        start = clock()
        vector = self._embedder.question(question)
        embedding, start = clock() - start, clock()
        with session as conn:
            words = by_words(conn, question, self._pool) if EXACT.search(question) else []
            times["words"], start = round((clock() - start) * 1000), clock()
            meaning = by_meaning(conn, vector, self._pool)
            hits = details(conn, merge([words, meaning])[: self._pool])
            close = closeness(conn, vector, [h.passage_id for h in hits])
        times["meaning"], start = round((clock() - start + embedding) * 1000), clock()
        if hits:
            scores = self._reranker.score(question, [f"{h.context}\n{h.body}" for h in hits])
            scores = scores + CLOSENESS * np.array([close.get(h.passage_id, 0) for h in hits])
            hits = [hits[i] for i in (-scores).argsort(kind="stable")]
        times["reranking"] = round((clock() - start) * 1000)
        return Found(hits[:keep], times)
