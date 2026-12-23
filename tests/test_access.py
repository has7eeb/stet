"""The most important tests in the project: the database itself must refuse hidden rows."""

import psycopg
import pytest

from stet.db.session import UnsafeLogin, check_login, user_session

CONTENT = ("documents", "document_versions", "passages")


def bodies(pool, user_id, workspace_id=1):
    with user_session(pool, user_id=user_id, workspace_id=workspace_id) as conn:
        return {r[0] for r in conn.execute("SELECT body FROM stet.passages")}


def test_each_person_sees_only_their_groups(pool, world):
    assert bodies(pool, 1) == {"open words", "bid words"}
    assert bodies(pool, 2) == {"open words", "bid words", "board secret"}


def test_a_person_with_no_groups_sees_nothing(pool, world):
    assert bodies(pool, 3) == set()


def test_an_unknown_person_sees_nothing(pool, world):
    assert bodies(pool, 999) == set()


@pytest.mark.parametrize("table", CONTENT)
def test_no_identity_means_no_rows(pool, world, table):
    with pool.connection() as conn:
        assert conn.execute(f"SELECT count(*) FROM stet.{table}").fetchone()[0] == 0


def test_the_workspace_limits_what_a_member_of_both_can_see(pool, world):
    assert bodies(pool, 2, workspace_id=2) == {"hr words"}


def test_identity_does_not_pass_to_the_next_request_on_the_same_connection(pool, world):
    assert "board secret" in bodies(pool, 2)
    with pool.connection() as conn:
        assert conn.execute("SELECT count(*) FROM stet.passages").fetchone()[0] == 0


def test_a_source_with_nothing_to_open_is_not_listed(pool, world):
    with user_session(pool, user_id=3, workspace_id=1) as conn:
        assert conn.execute("SELECT count(*) FROM stet.sources").fetchone()[0] == 0
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        assert conn.execute("SELECT count(*) FROM stet.sources").fetchone()[0] == 1


def test_removing_a_membership_works_at_once(pool, world):
    world.execute("DELETE FROM stet.memberships WHERE user_id = 2 AND access_group_id = 3")
    assert "board secret" not in bodies(pool, 2)


def test_changing_a_documents_group_changes_its_passages(pool, world):
    world.execute("UPDATE stet.documents SET access_group_id = 3 WHERE key = 'doc-2'")
    assert bodies(pool, 1) == {"open words"}


def test_a_passage_cannot_be_given_a_wider_group_than_its_document(world):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        world.execute("UPDATE stet.passages SET access_group_id = 1 WHERE body = 'board secret'")


def test_a_document_without_a_group_is_refused(world):
    with pytest.raises(psycopg.errors.NotNullViolation):
        world.execute(
            "INSERT INTO stet.documents (workspace_id, source_id, key, title) VALUES (1, 1, 'x', 'x')"
        )


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO stet.memberships (user_id, access_group_id) VALUES (1, 3)",
        "UPDATE stet.documents SET access_group_id = 1",
        "DELETE FROM stet.passages",
        "ALTER TABLE stet.passages DISABLE ROW LEVEL SECURITY",
        "SET ROLE stet_owner",
    ],
)
def test_the_app_login_cannot_change_access(pool, world, sql):
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        user_session(pool, user_id=1, workspace_id=1) as conn,
    ):
        conn.execute(sql)


def test_the_app_login_cannot_skip_row_rules(owner):
    row = owner.execute(
        "SELECT rolsuper, rolbypassrls, rolcreaterole FROM pg_roles WHERE rolname = 'stet_app'"
    ).fetchone()
    assert row == (False, False, False)


def test_every_table_the_app_can_read_has_forced_row_rules(owner):
    """Found by review: names of people and workspaces were readable by anyone. Covers tables added later too.
    A view cannot have row rules. It must run with the rights of the reader, so the rules of its tables decide."""
    rows = owner.execute(
        """SELECT c.relname, CASE WHEN c.relkind = 'v' THEN 'security_invoker=true' = ANY (c.reloptions)
                             ELSE c.relrowsecurity AND c.relforcerowsecurity END
           FROM pg_class c
           WHERE c.relnamespace = 'stet'::regnamespace AND c.relkind IN ('r', 'v', 'm', 'p')
             AND has_table_privilege('stet_app', c.oid, 'SELECT')"""
    ).fetchall()
    assert len(rows) >= 7
    assert [name for name, forced in rows if not forced] == []


def test_people_are_hidden_except_yourself_and_demo_accounts(pool, world):
    world.execute("UPDATE stet.users SET is_demo = (key = 'marcus')")
    with pool.connection() as conn:
        assert {r[0] for r in conn.execute("SELECT key FROM stet.users")} == {"marcus"}
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        assert {r[0] for r in conn.execute("SELECT key FROM stet.users")} == {"priya", "marcus"}


def test_a_workspace_is_hidden_from_people_outside_it(pool, world):
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        assert {r[0] for r in conn.execute("SELECT key FROM stet.workspaces")} == {"bids"}
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        assert {r[0] for r in conn.execute("SELECT key FROM stet.workspaces")} == {"bids", "hr"}


def test_every_table_with_an_access_group_has_forced_row_rules(owner):
    rows = owner.execute(
        """SELECT c.relname, c.relrowsecurity AND c.relforcerowsecurity
           FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid
           WHERE c.relnamespace = 'stet'::regnamespace AND c.relkind = 'r' AND a.attname = 'access_group_id'"""
    ).fetchall()
    assert {name for name, _ in rows} >= {*CONTENT, "memberships"}
    assert [name for name, forced in rows if not forced] == []


def test_this_test_would_notice_a_missing_rule(pool, world):
    """Switch the rule off and check that the hidden words appear. If they did not, the tests above prove nothing."""
    world.execute("ALTER TABLE stet.passages DISABLE ROW LEVEL SECURITY")
    try:
        assert "board secret" in bodies(pool, 1)
    finally:
        world.execute("ALTER TABLE stet.passages ENABLE ROW LEVEL SECURITY")
    assert "board secret" not in bodies(pool, 1)


def test_the_server_refuses_a_login_that_the_access_rules_do_not_bind(owner_url, app_url):
    """With the owner's login by mistake, every search would show every document."""
    with psycopg.connect(app_url) as conn:
        check_login(conn)
    with psycopg.connect(owner_url) as conn, pytest.raises(UnsafeLogin):
        check_login(conn)


def test_a_person_sees_only_their_own_memberships(pool, world):
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        assert conn.execute("SELECT DISTINCT user_id FROM stet.memberships").fetchall() == [(1,)]
