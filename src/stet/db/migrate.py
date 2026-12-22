"""Applies the SQL files in `migrations/` in order, each one once."""

from pathlib import Path

import psycopg
from psycopg import sql

MIGRATIONS = Path(__file__).resolve().parents[3] / "migrations"


def migrate(owner_url: str, app_password: str | None = None) -> list[str]:
    """Bring the database up to date. Returns the names of the files that were applied."""
    applied = []
    with psycopg.connect(owner_url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('stet-migrate'))")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS public.stet_migrations (name text PRIMARY KEY, at timestamptz DEFAULT now())"
        )
        done = {row[0] for row in conn.execute("SELECT name FROM public.stet_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.name not in done:
                conn.execute(path.read_bytes())
                conn.execute("INSERT INTO public.stet_migrations (name) VALUES (%s)", (path.name,))
                applied.append(path.name)
        if app_password:
            # Sent as plain text on purpose: the hosted database refuses a password that is already hashed.
            # Connect over TLS. See docs/hosting.md for clearing the statement history afterwards.
            conn.execute(sql.SQL("ALTER ROLE stet_app LOGIN PASSWORD {}").format(sql.Literal(app_password)))
    return applied
