"""A changed migration must stop the program. Otherwise a security fix could be skipped without anyone noticing."""

import os

import psycopg
import pytest

from stet.db import migrate as module
from stet.ingest.__main__ import password_in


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
    weak = f"stet_weak_{os.getpid()}"
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute(f"CREATE ROLE {weak} LOGIN PASSWORD 'local-weak-only'")
        try:
            with pytest.raises(RuntimeError, match="BYPASSRLS"):
                module.migrate(owner_url.replace("stet_owner:local-owner-only", f"{weak}:local-weak-only"))
        finally:
            conn.execute(f"DROP ROLE {weak}")


def test_a_password_with_special_characters_is_read_as_the_database_reads_it():
    assert password_in("postgresql://stet_app:a%40b%2Fc@db.test/stet") == "a@b/c"
