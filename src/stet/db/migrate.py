"""Applies the SQL files in `migrations/` in order, each one once."""

import hashlib
from pathlib import Path

import psycopg
from psycopg import sql

MIGRATIONS = Path(__file__).resolve().parents[3] / "migrations"


def check_owner(conn: psycopg.Connection) -> None:
    """Without this right the access rules hide rows from the owner too, and the work goes on with half the data."""
    free = conn.execute(
        "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"
    ).fetchone()
    if not (free and free[0]):
        raise RuntimeError(
            "The owner's login needs BYPASSRLS. Without it the access rules also stop the loader."
        )


def migrate(owner_url: str, app_password: str | None = None) -> list[str]:
    """Bring the database up to date. Returns the names of the files that were applied."""
    applied = []
    with psycopg.connect(owner_url) as conn:
        check_owner(conn)
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('stet-migrate'))")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS public.stet_migrations"
            " (name text PRIMARY KEY, sha256 text NOT NULL, at timestamptz NOT NULL DEFAULT now())"
        )
        done = dict(conn.execute("SELECT name, sha256 FROM public.stet_migrations").fetchall())
        for path in sorted(MIGRATIONS.glob("*.sql")):
            code = path.read_bytes().replace(b"\r\n", b"\n")
            digest = hashlib.sha256(code).hexdigest()
            if path.name in done:
                if done[path.name] != digest:
                    raise RuntimeError(
                        f"{path.name} was changed after it was applied. Add a new migration instead."
                    )
                continue
            conn.execute(code)
            conn.execute(
                "INSERT INTO public.stet_migrations (name, sha256) VALUES (%s, %s)", (path.name, digest)
            )
            applied.append(path.name)
        if app_password:
            # Sent as plain text on purpose: the hosted database refuses a password that is already hashed.
            # Connect over TLS. See docs/hosting.md for clearing the statement history afterwards.
            conn.execute(sql.SQL("ALTER ROLE stet_app LOGIN PASSWORD {}").format(sql.Literal(app_password)))
    return applied
