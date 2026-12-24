"""The only place that calls a paid model. Money is set aside in the database before every call.

Order of work: set aside the most the call could cost, make one call with no automatic retry, then record the
real cost. If anything is unclear, for example a timeout, the full amount stays counted.
"""

import json
import logging
from functools import lru_cache
from typing import NamedTuple, Protocol

import anthropic
from psycopg import Connection
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)
# Millionths of a dollar for one million tokens: input, output. Checked on 22 December 2026.
# Prompts above 100,000 tokens cost more, and MAX_PROMPT_BYTES keeps every prompt far below that.
PRICES = {"claude-haiku-5-5": (100_000, 500_000), "claude-sonnet-5-6": (2_000_000, 10_000_000)}
MAX_PROMPT_BYTES = 60_000
# In the first paid runs 6 of 182 answers were cut off at 2,000, because the model thinks in the same room
MAX_OUTPUT_TOKENS = 4_000
# The API adds the schema of the reply to the prompt, and some words around it that it does not publish. This is for
# those words. The schema itself is counted byte by byte. The free token count says that schema and words together take
# 669 tokens at most, for every shape and both models (23 December 2026).
FORMAT_TOKENS = 2_000


class Reply[T: BaseModel](NamedTuple):
    draft: T | None
    # Why there is no draft: "limit", "unavailable" or "unusable"
    problem: str | None = None
    # What the call cost, or the most that it could have cost when that is not known
    micros: int = 0


class Bounds(NamedTuple):
    """The room for one call: tokens of output, thinking included, seconds, and money to leave for later calls."""

    tokens: int = MAX_OUTPUT_TOKENS
    seconds: float = 30.0
    leave: int = 0


FULL = Bounds()


class Writer(Protocol):
    name: str

    def write[T: BaseModel](
        self, question_id: int, instructions: str, prompt: str, shape: type[T], bounds: Bounds = FULL
    ) -> Reply[T]: ...


def cost(model: str, tokens_in: int, tokens_out: int) -> int:
    """Rounded up, so many small calls are never counted as free."""
    price_in, price_out = PRICES[model]
    return -(-(tokens_in * price_in + tokens_out * price_out) // 1_000_000)


@lru_cache
def sent_schema(shape: type[BaseModel]) -> dict:
    return anthropic.transform_schema(shape)


def _size(instructions: str, prompt: str, shape: type[BaseModel]) -> int:
    return len(f"{instructions}{prompt}{json.dumps(sent_schema(shape))}".encode())


def most(
    model: str, instructions: str, prompt: str, shape: type[BaseModel], tokens: int = MAX_OUTPUT_TOKENS
) -> int:
    """One token is at least one byte, so the number of bytes is always enough."""
    return cost(model, _size(instructions, prompt, shape) + FORMAT_TOKENS, tokens)


class Claude:
    def __init__(
        self, client: anthropic.Anthropic, pool: ConnectionPool[Connection], model: str = "claude-haiku-5-5"
    ) -> None:
        # A retry inside the client would be a second call that nobody set money aside for
        self._client = client.with_options(max_retries=0)
        self._pool, self.name = pool, model
        self._stopped = False

    def write[T: BaseModel](
        self, question_id: int, instructions: str, prompt: str, shape: type[T], bounds: Bounds = FULL
    ) -> Reply[T]:
        if _size(instructions, prompt, shape) > MAX_PROMPT_BYTES:
            return Reply(None, "unusable")
        if self._stopped:
            return Reply(None, "limit")
        aside = most(self.name, instructions, prompt, shape, bounds.tokens)
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT stet.reserve_money(%s, %s, %s, %s)", (question_id, aside, self.name, bounds.leave)
            ).fetchone()
        if not (row and row[0]):
            return Reply(None, "limit")
        call: int = row[0]

        def settle(tokens_in: int | None, tokens_out: int | None, micros: int | None) -> int:
            with self._pool.connection() as conn:
                conn.execute("SELECT stet.settle_call(%s, %s, %s, %s)", (call, tokens_in, tokens_out, micros))
            return aside if micros is None else micros

        try:
            message = self._client.messages.create(
                model=self.name,
                max_tokens=bounds.tokens,
                system=instructions,
                messages=[{"role": "user", "content": prompt}],
                # The prices above are for this one. The default of a workspace can cost a tenth more.
                inference_geo="global",
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": sent_schema(shape)},
                },
                timeout=bounds.seconds,
            )
        except anthropic.APIStatusError as error:
            log.warning("model call failed: status %s, request %s", error.status_code, error.request_id)
            # A refused request is not charged, and 529 means refused because the service is too busy. After any other
            # server error the work may have started, so the full amount stays counted.
            refused = error.status_code < 500 or error.status_code == 529
            return Reply(None, "unavailable", settle(None, None, 0 if refused else None))
        except anthropic.APIError as error:
            log.warning("model call failed: %s", type(error).__name__)
            return Reply(None, "unavailable", settle(None, None, None))
        usage = message.usage
        tokens_in = (
            usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0)
        )
        text = next((b.text for b in reversed(message.content) if b.type == "text"), "")
        try:
            draft = shape.model_validate_json(text) if message.stop_reason == "end_turn" else None
        except ValidationError:
            draft = None
        if draft is None:
            log.warning("model reply not usable: %s, request %s", message.stop_reason, message._request_id)
        micros = settle(tokens_in, usage.output_tokens, cost(self.name, tokens_in, usage.output_tokens))
        if micros > aside:
            # Then the sum above is wrong, and the next call could pass a limit. Nothing is spent until a person looks. The
            # database refuses every other server and program as well.
            self._stopped = True
            log.error("a call cost %s, more than was set aside (%s). No more calls are made.", micros, aside)
        return Reply(draft, None if draft else "unusable", micros)


def finish(pool: ConnectionPool[Connection], question_id: int, outcome: str, milliseconds: int) -> None:
    """Closes a question, so nothing more can be spent on it. Only the first call for a question counts."""
    with pool.connection() as conn:
        conn.execute("SELECT stet.finish_question(%s, %s, %s)", (question_id, outcome, milliseconds))
