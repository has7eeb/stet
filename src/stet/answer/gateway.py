"""The only place that calls a paid model. Money is set aside in the database before every call.

Order of work: set aside the most the call could cost, make one call with no automatic retry, then record the
real cost. If anything is unclear, for example a timeout, the full amount stays counted.
"""

import logging
import time
from typing import NamedTuple, Protocol

import anthropic
from psycopg import Connection
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from stet.answer.draft import Draft

log = logging.getLogger(__name__)
# Millionths of a dollar for one million tokens: input, output. Checked on 22 December 2026.
# Prompts above 100,000 tokens cost more, and MAX_PROMPT_BYTES keeps every prompt far below that.
PRICES = {"claude-haiku-5-5": (100_000, 500_000)}
MAX_PROMPT_BYTES = 60_000
MAX_OUTPUT_TOKENS = 2_000
# The reply format is added to the prompt by the API and is charged as input
FORMAT_TOKENS = 2_000


class Reply(NamedTuple):
    draft: Draft | None
    # Why there is no draft: "limit", "unavailable" or "unusable"
    problem: str | None = None


class Writer(Protocol):
    name: str

    def write(self, question_id: int, instructions: str, prompt: str) -> Reply: ...


def cost(model: str, tokens_in: int, tokens_out: int) -> int:
    """Rounded up, so many small calls are never counted as free."""
    price_in, price_out = PRICES[model]
    return -(-(tokens_in * price_in + tokens_out * price_out) // 1_000_000)


class Claude:
    def __init__(
        self, client: anthropic.Anthropic, pool: ConnectionPool[Connection], model: str = "claude-haiku-5-5"
    ) -> None:
        # A retry inside the client would be a second call that nobody set money aside for
        self._client = client.with_options(max_retries=0, timeout=30.0)
        self._pool, self.name = pool, model

    def write(self, question_id: int, instructions: str, prompt: str) -> Reply:
        size = len(instructions.encode()) + len(prompt.encode())
        if size > MAX_PROMPT_BYTES:
            return Reply(None, "unusable")
        # One token is at least one byte, so the number of bytes is always enough
        most = cost(self.name, size + FORMAT_TOKENS, MAX_OUTPUT_TOKENS)
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT stet.reserve_money(%s, %s, %s)", (question_id, most, self.name)
            ).fetchone()
        if not (row and row[0]):
            return Reply(None, "limit")
        started = time.monotonic()

        def done(outcome: str, tokens_in: int | None, tokens_out: int | None, micros: int | None) -> None:
            finish(self._pool, question_id, outcome, tokens_in, tokens_out, micros, started)

        try:
            message = self._client.messages.create(
                model=self.name,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(Draft)},
                },
            )
        except anthropic.APIStatusError as error:
            log.warning("model call failed: status %s, request %s", error.status_code, error.request_id)
            # A refused request is not charged, and 529 means refused because the service is too busy. After any other
            # server error the work may have started, so the full amount stays counted.
            refused = error.status_code < 500 or error.status_code == 529
            done("unavailable", None, None, 0 if refused else None)
            return Reply(None, "unavailable")
        except anthropic.APIError as error:
            log.warning("model call failed: %s", type(error).__name__)
            done("unavailable", None, None, None)
            return Reply(None, "unavailable")
        usage = message.usage
        tokens_in = (
            usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0)
        )
        text = next((b.text for b in reversed(message.content) if b.type == "text"), "")
        try:
            draft = Draft.model_validate_json(text) if message.stop_reason == "end_turn" else None
        except ValidationError:
            draft = None
        if draft is None:
            log.warning("model reply not usable: %s, request %s", message.stop_reason, message._request_id)
        real = cost(self.name, tokens_in, usage.output_tokens)
        done("written" if draft else "unusable", tokens_in, usage.output_tokens, real)
        return Reply(draft, None if draft else "unusable")


def finish(
    pool: ConnectionPool[Connection],
    question_id: int,
    outcome: str,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
    micros: int | None = 0,
    started: float | None = None,
) -> None:
    """Closes a question. Only the first call for a question counts."""
    took = round((time.monotonic() - started) * 1000) if started else None
    with pool.connection() as conn:
        conn.execute(
            "SELECT stet.finish_question(%s, %s, %s, %s, %s, %s)",
            (question_id, outcome, tokens_in, tokens_out, micros, took),
        )
