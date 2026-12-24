"""Holds a measurement to the amount that the person who started it allowed. The database has its own limits as well."""

from atexit import register

import anthropic
import psycopg
from psycopg import Connection
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from stet.answer.gateway import FULL, Bounds, Claude, Reply, Writer, cost, most
from stet.settings import settings

MICROS = 1_000_000
# The whole paid evaluation, first call to last, in every database together. It stays below the 4 dollars of one month.
WHOLE = 3_750_000
# The part of it that only the sealed questions and their marks may use
KEPT = 1_400_000
# The owner allowed a higher limit of a day for the evaluation only. The database uses it while the program that asked for
# it holds the lock, and for three hours at most.
DAY = 1_000_000
LOCK = 7382
# Held open until the program ends, because the lock ends with its connection
_locks: list[Connection] = []


class Purse:
    """Passes a call on only when the most that it can cost still fits in the amount that is left."""

    def __init__(self, writer: Writer, dollars: float) -> None:
        self._writer, self.name, self.spent, self.calls = writer, writer.name, 0, 0
        self.limit = int(dollars * MICROS)

    def write[T: BaseModel](
        self, question_id: int, instructions: str, prompt: str, shape: type[T], bounds: Bounds = FULL
    ) -> Reply[T]:
        if self.spent + most(self.name, instructions, prompt, shape, bounds.tokens) > self.limit:
            return Reply(None, "limit")
        check_lock()
        reply = self._writer.write(question_id, instructions, prompt, shape, bounds)
        self.calls += 1
        self.spent += reply.micros
        return reply


class DryRun:
    """Counts what would be sent, and sends nothing."""

    def __init__(self, model: str = "claude-haiku-5-5") -> None:
        # Another name than the model, so that nothing from here is ever saved as an answer of the model
        self.name, self.model = f"dry run of {model}", model
        self.calls = self.most = self.guess = 0

    def write[T: BaseModel](
        self, question_id: int, instructions: str, prompt: str, shape: type[T], bounds: Bounds = FULL
    ) -> Reply[T]:
        self.calls += 1
        self.most += most(self.model, instructions, prompt, shape, bounds.tokens)
        # A guess: four letters for each token, 500 tokens for the shape, and half of the room for the reply used
        self.guess += cost(self.model, len(instructions + prompt) // 4 + 500, bounds.tokens // 2)
        return Reply(None, "unavailable")

    def report(self) -> dict:
        return {
            "paid calls": self.calls,
            "highest possible cost in dollars": round(self.most / MICROS, 4),
            "guess of the cost in dollars, not measured": round(self.guess / MICROS, 4),
        }


def room(owner_url: str, sealed: bool = False) -> int:
    """What may still be spent today. Every database has its own limits, and the evaluation uses more than one, so this
    adds up the calls of all databases on the server."""
    ever = today = 0
    with psycopg.connect(owner_url) as conn:
        # Calls in the databases of the tests are pretend
        names = conn.execute(
            "SELECT datname FROM pg_database WHERE datname <> 'template0' AND datname NOT LIKE 'stet\\_test\\_%'"
        ).fetchall()
    for (name,) in names:
        with psycopg.connect(make_conninfo(owner_url, dbname=name)) as conn:
            if conn.execute("SELECT to_regclass('stet.calls')").fetchone() == (None,):
                continue
            if conn.execute("SELECT 1 FROM stet.calls WHERE cost > reserved LIMIT 1").fetchone():
                raise SystemExit(f"A call in {name} cost more than was set aside for it. Find out why first.")
            row = conn.execute(
                "SELECT coalesce(sum(spent), 0), coalesce(sum(spent) FILTER (WHERE at >= date_trunc('day', now(), 'UTC')), 0)"
                " FROM (SELECT coalesce(cost, reserved) AS spent, reserved_at AS at FROM stet.calls) c"
            ).fetchone()
            if row:
                ever, today = ever + int(row[0]), today + int(row[1])
    return min(WHOLE - (0 if sealed else KEPT) - ever, DAY - today)


def only_local(conn: Connection) -> None:
    if conn.info.host not in ("localhost", "127.0.0.1"):
        raise SystemExit("This changes the limits while it works, so it only runs on a local database.")


def higher_day(owner_url: str) -> None:
    def limit(micros: int | None = None) -> None:
        with psycopg.connect(owner_url) as conn:
            only_local(conn)
            conn.execute(
                "UPDATE stet.limits SET raised_day_micros = %s,"
                " raised_until = CASE WHEN %s::bigint IS NOT NULL THEN now() + interval '3 hours' END",
                (micros, micros),
            )

    limit(DAY)
    register(limit)


def alone(owner_url: str, pool: ConnectionPool[Connection]) -> None:
    """Two programs could both see the same money as free, also when each works in a database of its own."""
    if _locks:
        return
    conn = psycopg.connect(make_conninfo(owner_url, dbname="postgres"), autocommit=True)
    if conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone() != (True,):
        conn.close()
        raise SystemExit("Another paid measurement is running. Wait until it ends.")
    _locks.append(conn)
    # The one address counts the money and the other one spends it
    with psycopg.connect(owner_url) as owner, pool.connection() as app:
        name = owner.execute("SELECT current_database()").fetchone()
        seen = (
            "SELECT current_database() FROM pg_locks WHERE locktype = 'advisory' AND objid = %s AND pid = %s"
        )
        if app.execute(seen, (LOCK, conn.info.backend_pid)).fetchone() != name:
            raise SystemExit("STET_OWNER_URL and STET_APP_URL must lead to the same database.")


def check_lock() -> None:
    """Fails when the connection is gone, because the lock went with it and another program may be spending by now."""
    for conn in _locks:
        conn.execute("SELECT 1")


def with_key() -> anthropic.Anthropic:
    key = settings().anthropic_key
    if not (key and key.get_secret_value()):
        raise SystemExit("There is no key for the paid model, so nothing was started.")
    # Both values are given, so the client never looks for another sign-in on this computer
    return anthropic.Anthropic(api_key=key.get_secret_value(), auth_token=None)


def service(
    pool: ConnectionPool[Connection], dollars: float | None, sealed: bool = False
) -> anthropic.Anthropic:
    """Refuses to start without both the key and an amount, so nothing is spent by accident."""
    if not (dollars and dollars > 0):
        raise SystemExit("This costs money. Give the most it may spend in dollars, for example --spend 0.20.")
    client = with_key()
    if not (owner_url := settings().owner_url):
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    alone(owner_url.get_secret_value(), pool)
    if dollars * MICROS > (left := room(owner_url.get_secret_value(), sealed)):
        raise SystemExit(f"Give at most ${max(left, 0) // 10_000 / 100:.2f}. The limit of today or of the evaluation ends there.")  # fmt: skip
    higher_day(owner_url.get_secret_value())
    return client


def paid(pool: ConnectionPool[Connection], dollars: float | None, sealed: bool = False) -> Purse:
    client = service(pool, dollars, sealed)
    return Purse(Claude(client, pool), dollars or 0)
