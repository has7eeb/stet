"""The only way the live application reads documents: as one person, in one workspace, for one transaction."""

from collections.abc import Iterator
from contextlib import contextmanager

from psycopg import Connection
from psycopg_pool import ConnectionPool


@contextmanager
def user_session(pool: ConnectionPool, *, user_id: int, workspace_id: int) -> Iterator[Connection]:
    with pool.connection() as conn, conn.transaction():
        # The third value, true, means "until this transaction ends". The next request starts as nobody.
        conn.execute(
            "SELECT set_config('stet.user_id', %s, true), set_config('stet.workspace_id', %s, true)",
            (str(user_id), str(workspace_id)),
        )
        yield conn


class UnsafeLogin(Exception):
    pass


def check_login(conn: Connection) -> None:
    """The access rules do not bind an owner or an administrator. A server with such a login must not start."""
    row = conn.execute(
        """SELECT count(*), coalesce(bool_and(row_security_active(c.oid)), false)
             AND NOT (SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user)
           FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
           WHERE n.nspname = 'stet' AND c.relkind = 'r' AND has_table_privilege(c.oid, 'SELECT')"""
    ).fetchone()
    if not (row and row[0] and row[1]):
        raise UnsafeLogin(
            "STET_APP_URL must hold the login of stet_app. The access rules do not bind this one."
        )
