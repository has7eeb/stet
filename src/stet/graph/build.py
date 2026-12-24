"""Builds the knowledge graph of a workspace after its documents were loaded: facts, links and findings.

    python -m stet.graph.build <workspace> ...

It runs as the owner, because it must compare every document. What a person may see of it is decided later, by the
database, for each row. A row that needs two access groups is worked out from the documents of these two groups only,
so what a person sees never depends on a document that this person may not open.
"""

import sys
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import psycopg
from psycopg import Connection, sql

from stet.db.migrate import check_owner
from stet.graph.compare import MEASURES, MODEL, Finding, Judge, Statement, compare, without_numbers
from stet.graph.facts import facts
from stet.graph.links import Text, links
from stet.ingest.__main__ import CachedEmbedder
from stet.models.local import Floats
from stet.settings import settings

READ = """
SELECT p.id, d.id, p.access_group_id, d.title, v.label, p.heading, p.body, coalesce(v.valid_from, v.published_on),
       v.publisher_status IS NOT DISTINCT FROM 'draft',
       CASE WHEN s.kind IN ('web', 'api') THEN s.id END -- the outside publisher, if there is one
FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id
JOIN stet.sources s ON s.id = d.source_id WHERE p.workspace_id = %s ORDER BY p.id
"""
# The same rule that decides which version a person is shown
REPLACED = """
SELECT r.to_document, r.from_document, r.from_day FROM stet.replacements r JOIN stet.documents d ON d.id = r.to_document
WHERE r.confirmed AND d.workspace_id = %s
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


def build(
    conn: Connection, workspace: str, embed: Callable[[list[str]], Floats], judge: Judge | None = None
) -> Built:
    check_owner(conn)
    with conn.transaction():
        # The same lock as a load, from the first look at the documents to the end. Else a document that is made private in
        # between would still shape what is written.
        row = conn.execute(
            "SELECT id FROM stet.workspaces WHERE key = %s FOR UPDATE", (workspace,)
        ).fetchone()
        if not row:
            raise SystemExit(f"There is no workspace called {workspace}")
        workspace_id: int = row[0]
        passages = conn.execute(READ, (workspace_id,)).fetchall()
        found = [(p, f) for p in passages for f in facts(p[6])]
        statements = [
            Statement(
                passage, document, group, title, version, heading, body[f.start : f.end], f, start, draft, out
            )
            for (passage, document, group, title, version, heading, body, start, draft, out), f in found
            if f.kind in MEASURES
        ]
        vectors = embed([without_numbers(s) for s in statements])
        texts = defaultdict(list)
        for p in passages:
            texts[p[2]].append(f"{p[3]}\n{p[5]}\n{p[6]}")
        made = list(links([Text(p[0], p[1], p[3], p[6], p[2], p[8], p[9] is not None) for p in passages]))
        for table in ("facts", "links", "findings"):
            conn.execute(
                sql.SQL("DELETE FROM stet.{} WHERE workspace_id = %s").format(sql.Identifier(table)),
                (workspace_id,),
            )
        _copy(
            conn,
            "facts",
            "passage_id workspace_id access_group_id kind amounts starts_at ends_at",
            [(p[0], workspace_id, p[2], f.kind, list(f.amounts), f.start, f.end) for p, f in found],
        )
        columns = "workspace_id kind from_document to_document passage_id starts_at ends_at from_day"
        _copy(conn, "links", columns, [(workspace_id, *k) for k in made])
        replaced = {(old, new): day for old, new, day in conn.execute(REPLACED, (workspace_id,)).fetchall()}
        pairs = compare(statements, vectors, texts, replaced, judge)
        repeats = _repeats(statements, pairs, {frozenset((k.from_document, k.to_document)) for k in made})
        _copy(conn, "links", f"{columns} other_passage", [(workspace_id, *k) for k in repeats])
        _copy(
            conn,
            "findings",
            "workspace_id label kind reason decided_by from_day one_passage one_starts one_ends other_passage other_starts"
            " other_ends",
            [
                (
                    workspace_id,
                    f.label,
                    statements[f.one].fact.kind,
                    f.reason,
                    f.decided_by,
                    f.from_day,
                    *_place(statements[f.one]),
                    *_place(statements[f.other]),
                )
                for f in pairs
            ],
        )
        return Built(len(found), len(made) + len(repeats), len(pairs))


def _place(s: Statement) -> tuple[int, int, int]:
    return s.passage_id, s.fact.start, s.fact.end


def _repeats(statements: list[Statement], pairs: list[Finding], linked: set[frozenset[int]]) -> list[tuple]:
    """Two documents that give the same figure in nearly the same words. Both sentences are the proof."""
    made = {}
    for f in pairs:
        a, b = statements[f.one], statements[f.other]
        both = frozenset((a.document_id, b.document_id))
        if f.label == "same meaning" and len(both) == 2 and both not in linked:
            made.setdefault(both, ("repeats", a.document_id, b.document_id, *_place(a), None, b.passage_id))
    return list(made.values())


def main(*workspaces: str) -> None:
    if not (secret := settings().owner_url):
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    embed = CachedEmbedder(MODEL, Path("cache/statements"))
    with psycopg.connect(secret.get_secret_value(), autocommit=True) as conn:
        for workspace in workspaces:
            started = time.monotonic()
            print(workspace, build(conn, workspace, embed), f"{time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    main(*sys.argv[1:])
