"""Holds a measurement to the amount that the person who started it allowed. The database has its own limits as well."""

import anthropic
from psycopg import Connection
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from stet.answer.gateway import FULL, Bounds, Claude, Reply, Writer, cost, most
from stet.settings import settings

MICROS = 1_000_000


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


def service(dollars: float | None) -> anthropic.Anthropic:
    """Refuses to start without both the key and an amount, so nothing is spent by accident."""
    key = settings().anthropic_key
    if not (dollars and dollars > 0):
        raise SystemExit("This costs money. Give the most it may spend in dollars, for example --spend 0.20.")
    if not (key and key.get_secret_value()):
        raise SystemExit("There is no key for the paid model, so nothing was started.")
    # Both values are given, so the client never looks for another sign-in on this computer
    return anthropic.Anthropic(api_key=key.get_secret_value(), auth_token=None)


def paid(pool: ConnectionPool[Connection], dollars: float | None) -> Purse:
    client = service(dollars)
    return Purse(Claude(client, pool), dollars or 0)
