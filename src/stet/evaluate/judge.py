"""A model from another size class marks the answers, so Stet does not mark its own work.

The sentences go out as one batch, which costs half and is ready within a day. Every request has its own row in the
table of calls, so the limits on a question, a day and a month hold here too. Nothing is sent before all of the money
is set aside. The number of the batch is saved, so a program that was stopped can fetch the marks later.
"""

import json
import math
import time
from collections import Counter
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path
from typing import Literal

import anthropic
from psycopg import Connection
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from stet.answer.draft import Part
from stet.answer.gateway import cost, finish, most, sent_schema
from stet.answer.second import Claim, prompt
from stet.evaluate.results import write_whole

MODEL = "claude-sonnet-5-6"
INSTRUCTIONS = files("stet.evaluate").joinpath("judge.txt").read_text("utf-8")
TOKENS = 1_000
# Sentences in one request, and the most that a request may set aside: the limit of one question in the database
TOGETHER, MOST = 3, 12_000


class Mark(Part):
    sentence: int
    support: Literal["full", "partly", "none"]
    why: str


class Marks(Part):
    marks: list[Mark]


def _half(micros: int) -> int:
    return -(-micros // 2)


def aside(claims: list[Claim]) -> int:
    return _half(most(MODEL, INSTRUCTIONS, prompt(claims), Marks, TOKENS))


def groups(claims: list[Claim]) -> list[list[int]]:
    """Puts sentences of one answer together, as many as the limit of one question allows. One that is too long on its
    own is left out, so it has no mark in the end."""
    out: list[list[int]] = []
    for n in (n for n, claim in enumerate(claims) if aside([claim]) <= MOST):
        if out and len(out[-1]) < TOGETHER and aside([claims[m] for m in (*out[-1], n)]) <= MOST:
            out[-1].append(n)
        else:
            out.append([n])
    return out


def _call(conn: Connection, claims: list[Claim]) -> tuple[int, int]:
    [question] = conn.execute("SELECT stet.start_question('measurement')").fetchone() or (None,)
    sql = "SELECT stet.reserve_money(%s, %s, %s)"
    [call] = (question and conn.execute(sql, (question, aside(claims), MODEL)).fetchone()) or (None,)
    if question is None or call is None:
        # The transaction is given up, so nothing that was set aside before stays counted
        raise SystemExit("The limits in the database do not allow this today. Nothing was sent.")
    return question, call


def send(
    client: anthropic.Anthropic, pool: ConnectionPool[Connection], answers: list[list[Claim]], dollars: float, save: Path
) -> str:  # fmt: skip
    """Sends every sentence of every answer. `save` keeps the number of the batch and what belongs to what."""
    if not 0 < dollars < math.inf:
        raise SystemExit("Give the most that may be spent, in dollars. Nothing was sent.")
    asked = [(a, group) for a, claims in enumerate(answers) for group in groups(claims)]
    chosen = [[answers[a][n] for n in group] for a, group in asked]
    if (total := sum(map(aside, chosen))) > dollars * 1_000_000:
        raise SystemExit(
            f"This could cost ${total / 1_000_000:.2f}, more than was allowed. Nothing was sent."
        )
    with pool.connection() as conn:
        calls = [_call(conn, claims) for claims in chosen]
    requests = [
        {
            "custom_id": str(call),
            "params": {
                "model": MODEL,
                "max_tokens": TOKENS,
                "system": INSTRUCTIONS,
                "messages": [{"role": "user", "content": prompt(claims)}],
                "inference_geo": "global",
                "output_config": {
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": sent_schema(Marks)},
                },
            },
        }
        for (_, call), claims in zip(calls, chosen, strict=True)
    ]
    places = {str(c): [q, a, g] for (q, c), (a, g) in zip(calls, asked, strict=True)}
    # Written first, so a program that ends in the middle never sends the same sentences twice
    write_whole(save, json.dumps({"batch": None, "calls": places}))
    # If this fails without an answer, the money stays counted, because the batch may have started
    batch = client.with_options(max_retries=0).messages.batches.create(requests=requests)  # pyright: ignore[reportArgumentType]
    write_whole(save, json.dumps({"batch": batch.id, "calls": places}))
    return batch.id


def fetch(
    client: anthropic.Anthropic,
    pool: ConnectionPool[Connection],
    save: Path,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[dict[tuple[int, int], Mark], int]:
    """The mark of each sentence, by answer and place, and the real cost. A sentence without a usable mark is missing."""
    saved = json.loads(save.read_text("utf-8"))
    if not saved["batch"]:
        raise SystemExit(f"A batch may have been sent, and its number is not known. Look for it in the Console and write it in {save.name}.")  # fmt: skip
    while client.messages.batches.retrieve(saved["batch"]).processing_status != "ended":
        sleep(30)
    results = list(client.messages.batches.results(saved["batch"]))
    if sorted(r.custom_id for r in results) != sorted(saved["calls"]):
        raise SystemExit(
            "The results of the batch are not complete. Start the same command again to fetch them."
        )
    marks, spent = {}, 0
    for result in results:
        question, answer, group = saved["calls"][result.custom_id]
        tokens_in = tokens_out = real = 0
        if result.result.type == "succeeded":
            message = result.result.message
            tokens_in, tokens_out = message.usage.input_tokens, message.usage.output_tokens
            real = _half(cost(MODEL, tokens_in, tokens_out))
            text = next((b.text for b in reversed(message.content) if b.type == "text"), "")
            try:
                given = Marks.model_validate_json(text).marks if message.stop_reason == "end_turn" else []
            except ValidationError:
                given = []
            # Two marks for one sentence are no mark
            times = Counter(mark.sentence for mark in given)
            for mark in given:
                if 1 <= mark.sentence <= len(group) and times[mark.sentence] == 1:
                    marks[answer, group[mark.sentence - 1]] = mark
        # A request that failed, ran out of time or was stopped is not charged
        with pool.connection() as conn:
            conn.execute(
                "SELECT stet.settle_call(%s, %s, %s, %s)",
                (int(result.custom_id), tokens_in, tokens_out, real),
            )
        finish(pool, question, "measured", 0)
        spent += real
    return marks, spent
