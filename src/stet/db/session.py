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
