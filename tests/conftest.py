"""A fresh database for each test run, with two workspaces and a few people."""

import os

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from stet.db.migrate import migrate

SERVER = os.environ.get("STET_TEST_SERVER", "postgresql://stet_owner:local-owner-only@127.0.0.1:54329")
# Each run (and each parallel run) gets its own database, so runs never see each other's rows.
NAME = f"stet_test_{os.getpid()}"
APP_PASSWORD = "local-app-only"


def _admin(sql: str) -> None:
    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as conn:
        conn.execute(sql)


@pytest.fixture(scope="session")
def owner_url():
    _admin(f'CREATE DATABASE "{NAME}"')
    url = f"{SERVER}/{NAME}"
    try:
        # Logins belong to the whole server and not to one database, so two runs at once must take turns here
        with psycopg.connect(f"{SERVER}/postgres") as turn:
            turn.execute("SELECT pg_advisory_xact_lock(hashtext('stet-test-logins'))")
            migrate(url, app_password=APP_PASSWORD)
        yield url
    finally:
        _admin(f'DROP DATABASE "{NAME}" WITH (FORCE)')


@pytest.fixture(scope="session")
def app_url(owner_url):
    host = owner_url.split("@", 1)[1]
    return f"postgresql://stet_app:{APP_PASSWORD}@{host}"


@pytest.fixture(scope="session")
def pool(app_url):
    # One connection only: if a person's identity leaked between requests, this would show it.
    with ConnectionPool(app_url, min_size=1, max_size=1, open=True) as p:
        yield p


@pytest.fixture
def owner(owner_url):
    with psycopg.connect(owner_url, autocommit=True) as conn:
        yield conn


@pytest.fixture
def world(owner):
    """Two workspaces. In 'bids', Priya reads the open and bid groups, Marcus also reads board papers."""
    owner.execute("TRUNCATE stet.workspaces, stet.users RESTART IDENTITY CASCADE")
    owner.execute(
        """
        INSERT INTO stet.workspaces (key, name) VALUES ('bids', 'Bids'), ('hr', 'HR');
        INSERT INTO stet.access_groups (workspace_id, key, name) VALUES
          (1, 'everyone', 'Everyone'), (1, 'bid-team', 'Bid team'), (1, 'board', 'Board papers'), (2, 'hr-staff', 'HR');
        INSERT INTO stet.users (key, display_name, role_label) VALUES
          ('priya', 'Priya', 'Bid team'), ('marcus', 'Marcus', 'Finance'), ('admin', 'Alex', 'Administrator');
        INSERT INTO stet.memberships (user_id, access_group_id) VALUES (1, 1), (1, 2), (2, 1), (2, 2), (2, 3), (2, 4);
        INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES
          (1, 'files', 'Files', 'files', 3), (2, 'files', 'Files', 'files', 3);
        """
    )
    for doc, (workspace, group, words) in enumerate(
        [(1, 1, "open words"), (1, 2, "bid words"), (1, 3, "board secret"), (2, 4, "hr words")], start=1
    ):
        owner.execute(
            "INSERT INTO stet.documents (workspace_id, source_id, access_group_id, key, title) VALUES (%s, %s, %s, %s, %s)",
            (workspace, workspace, group, f"doc-{doc}", f"Title {doc}"),
        )
        owner.execute(
            "INSERT INTO stet.document_versions (document_id, workspace_id, access_group_id, label)"
            " VALUES (%s, %s, %s, 'v1')",
            (doc, workspace, group),
        )
        owner.execute(
            "INSERT INTO stet.passages (version_id, workspace_id, access_group_id, ordinal, heading, body)"
            " VALUES (%s, %s, %s, 0, '', %s)",
            (doc, workspace, group, words),
        )
    return owner
