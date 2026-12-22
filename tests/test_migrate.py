"""A changed migration must stop the program. Otherwise a security fix could be skipped without anyone noticing."""

import psycopg
import pytest

from stet.db import migrate as module


def test_running_twice_applies_nothing_new(owner_url):
    assert module.migrate(owner_url) == []


def test_an_applied_file_that_was_edited_later_is_an_error(owner_url):
    with psycopg.connect(owner_url, autocommit=True) as conn:
        before = conn.execute(
            "SELECT sha256 FROM public.stet_migrations WHERE name = '001_core.sql'"
        ).fetchone()[0]
        conn.execute("UPDATE public.stet_migrations SET sha256 = 'different' WHERE name = '001_core.sql'")
        try:
            with pytest.raises(RuntimeError, match=r"001_core\.sql"):
                module.migrate(owner_url)
        finally:
            conn.execute(
                "UPDATE public.stet_migrations SET sha256 = %s WHERE name = '001_core.sql'", (before,)
            )


def test_an_owner_that_the_access_rules_would_stop_is_told_so(owner_url):
    """Such an owner would load documents and then see none of them."""
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute("CREATE ROLE stet_weak LOGIN PASSWORD 'local-weak-only'")
        try:
            with pytest.raises(RuntimeError, match="BYPASSRLS"):
                module.migrate(owner_url.replace("stet_owner:local-owner-only", "stet_weak:local-weak-only"))
        finally:
            conn.execute("DROP ROLE stet_weak")
