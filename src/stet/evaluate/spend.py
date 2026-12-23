"""Holds a measurement to the amount that the person who started it allowed. The database has its own limits as well."""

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


def room(owner_url: str) -> int:
    """What may still be spent today. Every database has its own limits, and the evaluation uses more than one, so this
    adds up the calls of all databases on the server."""
    ever = today = 0
    with psycopg.connect(owner_url) as conn:
        # Calls in the databases of the tests are pretend
        names = conn.execute(
            "SELECT datname FROM pg_database WHERE datallowconn AND datname NOT LIKE 'stet\\_test\\_%'"
        ).fetchall()
        [day] = conn.execute("SELECT day_micros FROM stet.limits").fetchone() or (0,)
    for (name,) in names:
        with psycopg.connect(make_conninfo(owner_url, dbname=name)) as conn:
            if conn.execute("SELECT to_regclass('stet.calls')").fetchone() == (None,):
                continue
            row = conn.execute(
                "SELECT coalesce(sum(spent), 0), coalesce(sum(spent) FILTER (WHERE at >= date_trunc('day', now(), 'UTC')), 0)"
                " FROM (SELECT coalesce(cost, reserved) AS spent, reserved_at AS at FROM stet.calls) c"
            ).fetchone()
            if row:
                ever, today = ever + int(row[0]), today + int(row[1])
    return min(WHOLE - ever, day - today)


def service(dollars: float | None) -> anthropic.Anthropic:
    """Refuses to start without both the key and an amount, so nothing is spent by accident."""
    key = settings().anthropic_key
    if not (dollars and dollars > 0):
        raise SystemExit("This costs money. Give the most it may spend in dollars, for example --spend 0.20.")
    if not (key and key.get_secret_value()):
        raise SystemExit("There is no key for the paid model, so nothing was started.")
    if not (owner_url := settings().owner_url):
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    if dollars * MICROS > (left := room(owner_url.get_secret_value())):
        raise SystemExit(f"Give at most ${max(left, 0) // 10_000 / 100:.2f}. The limit of today or of the whole evaluation ends there.")  # fmt: skip
    # Both values are given, so the client never looks for another sign-in on this computer
    return anthropic.Anthropic(api_key=key.get_secret_value(), auth_token=None)


def paid(pool: ConnectionPool[Connection], dollars: float | None) -> Purse:
    client = service(dollars)
    return Purse(Claude(client, pool), dollars or 0)
