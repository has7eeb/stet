"""Puts documents into the database.

The list given is the complete content of a workspace. A document that is no longer in the list is removed.
"""

import hashlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from psycopg import Connection

from stet.ingest.model import Document
from stet.ingest.passages import make_passages
from stet.models.local import Floats


class LoadError(Exception):
    pass


@dataclass
class Report:
    added: int = 0
    changed: int = 0
    unchanged: int = 0
    removed: int = 0
    passages: int = 0


def load(
    conn: Connection,
    workspace: str,
    documents: list[Document],
    embed: Callable[[list[str]], Floats],
    model: str,
) -> Report:
    """All or nothing. One bad document stops the load and leaves the database as it was."""
    if twice := [key for key, n in Counter(d.key for d in documents).items() if n > 1]:
        raise LoadError(f"These keys appear twice: {', '.join(twice)}")
    with conn.transaction():
        found = conn.execute(
            "SELECT id FROM stet.workspaces WHERE key = %s FOR UPDATE", (workspace,)
        ).fetchone()
        if not found:
            raise LoadError(f"There is no workspace called {workspace}")
        workspace_id: int = found[0]
        here = (workspace_id,)
        groups = dict(
            conn.execute("SELECT key, id FROM stet.access_groups WHERE workspace_id = %s", here).fetchall()
        )
        sources = dict(
            conn.execute("SELECT key, id FROM stet.sources WHERE workspace_id = %s", here).fetchall()
        )
        for d in documents:
            if d.access_group not in groups:
                raise LoadError(f"{d.key}: this workspace has no access group called {d.access_group}")
            if d.source not in sources:
                raise LoadError(f"{d.key}: this workspace has no source called {d.source}")

        rows = conn.execute(
            "SELECT key, content_sha256 FROM stet.documents WHERE workspace_id = %s", here
        ).fetchall()
        stored, report = dict(rows), Report()
        prints = {
            d.key: hashlib.sha256(f"{model}\n{d.model_dump_json()}".encode()).hexdigest() for d in documents
        }
        changed = [d for d in documents if stored.get(d.key) != prints[d.key]]
        gone = [key for key in stored if key not in prints]
        conn.execute(
            "DELETE FROM stet.documents WHERE workspace_id = %s AND key = ANY(%s)",
            (workspace_id, gone + [d.key for d in changed]),
        )
        report.removed = len(gone)
        report.changed = sum(d.key in stored for d in changed)
        report.added = len(changed) - report.changed
        report.unchanged = len(documents) - len(changed)

        waiting: list[tuple] = []
        for d in changed:
            group = groups[d.access_group]
            document_id = conn.execute(
                "INSERT INTO stet.documents (workspace_id, source_id, access_group_id, key, title, owner, url, licence,"
                " synthetic, content_sha256) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    workspace_id,
                    sources[d.source],
                    group,
                    d.key,
                    d.title,
                    d.owner,
                    d.url,
                    d.licence,
                    d.synthetic,
                    prints[d.key],
                ),
            ).fetchone()[0]  # pyright: ignore[reportOptionalSubscript]
            for v in d.versions:
                version_id = conn.execute(
                    "INSERT INTO stet.document_versions (document_id, workspace_id, access_group_id, label, published_on,"
                    " file_changed_on, valid_from, valid_to, publisher_status, publisher_note)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    (document_id, workspace_id, group, v.label, v.published_on, v.file_changed_on, v.valid_from, v.valid_to,
                     v.publisher_status, v.publisher_note),
                ).fetchone()[0]  # pyright: ignore[reportOptionalSubscript]  # fmt: skip
                for n, p in enumerate(make_passages(v.blocks)):
                    context = f"{d.title} > {p.heading}" if p.heading else d.title
                    waiting.append(
                        (version_id, workspace_id, group, n, p.heading, p.page, context, p.body, model)
                    )
        if waiting:
            vectors = embed([f"{row[6]}\n{row[7]}" for row in waiting])
            with conn.cursor().copy(
                "COPY stet.passages (version_id, workspace_id, access_group_id, ordinal, heading, page, context, body,"
                " embedding_model, embedding) FROM STDIN"
            ) as copy:
                for row, vector in zip(waiting, vectors, strict=True):
                    copy.write_row((*row, as_text(vector)))
        conn.execute("UPDATE stet.sources SET last_checked_at = now() WHERE workspace_id = %s", here)
        report.passages = len(waiting)
    return report


def as_text(vector: Floats) -> str:
    """The form that pgvector reads."""
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"


def setup_workspaces(conn: Connection, config: dict) -> None:
    """Creates workspaces, groups, sources and people from a settings file. The file is the whole truth about access."""
    with conn.transaction():
        groups: dict[str, int] = {}
        for key, w in config["workspaces"].items():
            workspace_id = conn.execute(
                "INSERT INTO stet.workspaces (key, name) VALUES (%s, %s)"
                " ON CONFLICT (key) DO UPDATE SET name = excluded.name RETURNING id",
                (key, w["name"]),
            ).fetchone()[0]  # pyright: ignore[reportOptionalSubscript]
            for g, name in w["groups"].items():
                if g in groups:
                    raise LoadError(
                        f"The access group {g} is used in two workspaces. Give each its own name."
                    )
                groups[g] = conn.execute(
                    "INSERT INTO stet.access_groups (workspace_id, key, name) VALUES (%s, %s, %s)"
                    " ON CONFLICT (workspace_id, key) DO UPDATE SET name = excluded.name RETURNING id",
                    (workspace_id, g, name),
                ).fetchone()[0]  # pyright: ignore[reportOptionalSubscript]
            for s, about in w["sources"].items():
                conn.execute(
                    "INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES (%s, %s, %s, %s, %s)"
                    " ON CONFLICT (workspace_id, key) DO UPDATE"
                    " SET name = excluded.name, kind = excluded.kind, authority = excluded.authority",
                    (workspace_id, s, about["name"], about["kind"], about["authority"]),
                )
        conn.execute("DELETE FROM stet.users WHERE NOT key = ANY(%s)", (list(config["people"]),))
        for key, person in config["people"].items():
            if unknown := [g for g in person["groups"] if g not in groups]:
                raise LoadError(f"{key}: there is no access group called {', '.join(unknown)}")
            user_id = conn.execute(
                "INSERT INTO stet.users (key, display_name, role_label, is_demo) VALUES (%s, %s, %s, %s) ON CONFLICT (key)"
                " DO UPDATE SET display_name = excluded.display_name, role_label = excluded.role_label,"
                " is_demo = excluded.is_demo RETURNING id",
                (key, person["name"], person["role"], person.get("demo", False)),
            ).fetchone()[0]  # pyright: ignore[reportOptionalSubscript]
            conn.execute("DELETE FROM stet.memberships WHERE user_id = %s", (user_id,))
            for g in person["groups"]:
                conn.execute(
                    "INSERT INTO stet.memberships (user_id, access_group_id) VALUES (%s, %s)",
                    (user_id, groups[g]),
                )
