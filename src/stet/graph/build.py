"""Builds the knowledge graph of a workspace after its documents were loaded: facts, links and findings.

    python -m stet.graph.build <workspace> ...

It runs as the owner, because it must compare every document. What a person may see of it is decided later, by the
database, for each row.
"""

import sys
import time
from datetime import UTC, date, datetime
from typing import NamedTuple

import psycopg
from psycopg import Connection, sql

from stet.graph.compare import MEASURES, Finding, Statement, compare, without_numbers
from stet.graph.facts import facts
from stet.graph.links import Link, Text, links
from stet.ingest.__main__ import CachedEmbedder
from stet.settings import settings

READ = """
SELECT p.id, d.id, d.title, v.label, p.heading, p.body, v.valid_from, v.valid_to, v.published_on, v.publisher_status,
       s.authority, p.access_group_id
FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id
JOIN stet.sources s ON s.id = d.source_id WHERE p.workspace_id = %s ORDER BY p.id
"""


class Built(NamedTuple):
    facts: int
    links: int
    findings: int


def _copy(conn: Connection, table: str, columns: str, rows: list[tuple]) -> None:
    with conn.cursor().copy(
        sql.SQL("COPY stet.{} ({}) FROM STDIN").format(
            sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns.split()))
        )
    ) as copy:
        for row in rows:
            copy.write_row(row)


def build(conn: Connection, workspace: str, embed: CachedEmbedder, today: date) -> Built:
    row = conn.execute("SELECT id FROM stet.workspaces WHERE key = %s", (workspace,)).fetchone()
    if not row:
        raise SystemExit(f"There is no workspace called {workspace}")
    workspace_id: int = row[0]
    passages = conn.execute(READ, (workspace_id,)).fetchall()
    found = [(p, f) for p in passages for f in facts(p[5])]
    statements = [
        Statement(p[0], p[1], p[2], p[3], p[4], p[5][f.start : f.end], f, *p[6:11])
        for p, f in found
        if f.kind in MEASURES
    ]
    vectors = embed([without_numbers(s) for s in statements])
    pairs = compare(statements, vectors, today, [p[5] for p in passages])
    made = list(links([Text(p[0], p[1], p[2], p[5]) for p in passages]))
    made += _repeats(statements, pairs, {(k.from_document, k.to_document) for k in made})
    with conn.transaction():
        for table in ("facts", "links", "findings"):
            conn.execute(
                sql.SQL("DELETE FROM stet.{} WHERE workspace_id = %s").format(sql.Identifier(table)),
                (workspace_id,),
            )
        _copy(
            conn,
            "facts",
            "passage_id workspace_id access_group_id kind amounts starts_at ends_at",
            [(p[0], workspace_id, p[11], f.kind, list(f.amounts), f.start, f.end) for p, f in found],
        )
        _copy(
            conn,
            "links",
            "workspace_id kind from_document to_document passage_id starts_at ends_at from_day",
            [(workspace_id, *k) for k in made],
        )
        _copy(
            conn,
            "findings",
            "workspace_id label kind reason decided_by one_passage one_starts one_ends other_passage other_starts"
            " other_ends",
            [
                (
                    workspace_id,
                    f.label,
                    statements[f.one].fact.kind,
                    f.reason,
                    "rules",
                    *_place(statements[f.one]),
                    *_place(statements[f.other]),
                )
                for f in pairs
            ],
        )
    return Built(len(found), len(made), len(pairs))


def _place(s: Statement) -> tuple[int, int, int]:
    return s.passage_id, s.fact.start, s.fact.end


def _repeats(statements: list[Statement], pairs: list[Finding], linked: set[tuple[int, int]]) -> list[Link]:
    """Two documents that give the same figure in nearly the same words."""
    made: dict[tuple[int, int], Link] = {}
    for f in pairs:
        a, b = statements[f.one], statements[f.other]
        ids = a.document_id, b.document_id
        if f.label == "same meaning" and ids[0] != ids[1] and ids not in linked and ids[::-1] not in linked:
            made.setdefault(ids, Link("repeats", *ids, a.passage_id, a.fact.start, a.fact.end))
    return list(made.values())


def main(*workspaces: str) -> None:
    if not (secret := settings().owner_url):
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    embed, today = CachedEmbedder(), datetime.now(UTC).date()
    with psycopg.connect(secret.get_secret_value(), autocommit=True) as conn:
        for workspace in workspaces:
            started = time.monotonic()
            print(workspace, build(conn, workspace, embed, today), f"{time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    main(*sys.argv[1:])
