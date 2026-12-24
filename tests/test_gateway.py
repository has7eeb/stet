"""Uses the real Anthropic client with a pretend network, so no request leaves this computer and nothing is charged."""

import json

import anthropic
import httpx2
import pytest
from psycopg_pool import ConnectionPool
from pydantic import Field

from stet.answer.draft import Draft
from stet.answer.gateway import FORMAT_TOKENS, MAX_OUTPUT_TOKENS, Bounds, Claude, cost, most, sent_schema

GOOD = {
    "covers": "all",
    "statements": [{"text": "We pay in 60 days.", "quotes": [{"passage": 1, "words": "in 60 days"}]}],
}


def reply(text, stop="end_turn", status=200, tokens_in=3000):
    body = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
        "content": [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": text}],
        "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": tokens_in, "output_tokens": 400},
    }  # fmt: skip
    if status != 200:
        body = {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}
    return httpx2.Response(status, json=body)


@pytest.fixture
def ask(owner, app_url):
    owner.execute("TRUNCATE stet.questions, stet.calls RESTART IDENTITY")
    owner.execute("UPDATE stet.limits SET month_micros = 4000000, day_micros = 300000")
    calls = []

    def run(answer, prompt="{}", *bounds):
        def network(request):
            calls.append(json.loads(request.content) | {"timeout": request.extensions["timeout"]["read"]})
            if isinstance(answer, Exception):
                raise answer
            return answer

        client = anthropic.Anthropic(
            api_key="not-a-key",
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(network)),
        )
        with ConnectionPool(app_url, min_size=1, max_size=1) as pool:
            claude = Claude(client, pool)
            replies = []
            for _ in range(run.times):
                with pool.connection() as conn:
                    question = conn.execute("SELECT stet.start_question('a')").fetchone()[0]
                replies.append(claude.write(question, "Rules", prompt, Draft, *bounds))
            return replies[-1]

    run.calls, run.times = calls, 1
    return run


def recorded(owner):
    return owner.execute(
        "SELECT count(*), sum(input_tokens), sum(output_tokens), sum(coalesce(cost, reserved)) FROM stet.calls"
    ).fetchone()


# "Rules" and "{}" are 7 bytes. The schema that is sent and 2,000 tokens for the words around it come on top.
FULL = cost(
    "claude-haiku-5-5", 7 + len(json.dumps(sent_schema(Draft)).encode()) + FORMAT_TOKENS, MAX_OUTPUT_TOKENS
)


def test_the_price_is_worked_out_by_hand():
    # 3,000 tokens at 10 cents a million is 300 millionths. 400 tokens at 50 cents a million is 200 millionths.
    assert cost("claude-haiku-5-5", 3000, 400) == 500
    assert cost("claude-haiku-5-5", 1, 0) == 1


def test_a_good_reply_is_returned_and_its_real_cost_is_recorded(ask, owner):
    assert ask(reply(json.dumps(GOOD))).draft.statements[0].text == "We pay in 60 days."
    assert recorded(owner) == (1, 3000, 400, 500)
    [sent] = ask.calls
    assert (sent["model"], sent["max_tokens"]) == ("claude-haiku-5-5", MAX_OUTPUT_TOKENS)
    assert "tools" not in sent
    # A workspace can have a default place that costs a tenth more
    assert sent["inference_geo"] == "global"


@pytest.mark.parametrize("limit", ["month_micros", "day_micros"])
def test_over_the_limit_the_model_is_not_called(ask, owner, limit):
    owner.execute(f"UPDATE stet.limits SET {limit} = 100")
    assert ask(reply(json.dumps(GOOD))).problem == "limit"
    assert ask.calls == []


def test_a_prompt_that_is_too_long_is_not_sent(ask):
    assert ask(reply(json.dumps(GOOD)), prompt="x" * 60_000).problem == "unusable"
    assert ask.calls == []


def test_a_busy_service_is_tried_once_and_costs_nothing(ask, owner):
    assert ask(reply("", status=529)).problem == "unavailable"
    assert len(ask.calls) == 1
    assert recorded(owner)[3] == 0


def test_after_a_timeout_the_full_amount_stays_counted(ask, owner):
    assert ask(httpx2.ReadTimeout("slow")).problem == "unavailable"
    assert len(ask.calls) == 1
    assert recorded(owner)[3] == FULL


@pytest.mark.parametrize(
    ("text", "stop"),
    [(json.dumps(GOOD), "refusal"), ('{"covers": "all", "stat', "max_tokens"), (json.dumps(GOOD), "schema_enforcement_failed"),
     ("not json", "end_turn"), ('{"covers": "sure", "statements": []}', "end_turn")],
)  # fmt: skip
def test_a_reply_that_is_cut_off_refused_or_badly_formed_is_not_used_but_is_paid_for(ask, owner, text, stop):
    assert ask(reply(text, stop)).problem == "unusable"
    assert recorded(owner)[3] == 500


def test_the_most_that_a_call_can_cost_counts_every_byte_that_is_sent(ask):
    """A token is at least one byte. A longer schema must raise the amount too, not only a longer prompt."""

    class Long(Draft):
        more: str = Field(description="x" * 3000)

    ask(reply(json.dumps(GOOD)))
    [sent] = ask.calls
    parts = (
        sent["system"],
        sent["messages"][0]["content"],
        json.dumps(sent["output_config"]["format"]["schema"]),
    )
    size = sum(len(part.encode()) for part in parts)
    assert most("claude-haiku-5-5", "Rules", "{}", Draft) == cost(
        "claude-haiku-5-5", size + FORMAT_TOKENS, MAX_OUTPUT_TOKENS
    )
    assert (
        most("claude-haiku-5-5", "Rules", "{}", Long) >= most("claude-haiku-5-5", "Rules", "{}", Draft) + 300
    )


def test_a_cost_above_the_amount_set_aside_is_recorded_in_full_and_reported(ask, owner, caplog):
    ask(reply(json.dumps(GOOD), tokens_in=50_000))
    assert recorded(owner)[3] == 5200
    assert "more than was set aside" in caplog.text


def test_after_such_a_cost_no_more_calls_are_made(ask):
    ask.times = 3
    assert ask(reply(json.dumps(GOOD), tokens_in=50_000)).problem == "limit"
    assert len(ask.calls) == 1


def test_one_call_can_be_given_less_room_and_less_time(ask, owner):
    given = ask(reply(json.dumps(GOOD)), "{}", Bounds(tokens=300, seconds=4))
    assert given.micros == 500
    [sent] = ask.calls
    assert (sent["max_tokens"], sent["timeout"]) == (300, 4)


def test_money_for_a_later_call_is_kept_back(ask, owner):
    owner.execute("UPDATE stet.limits SET question_micros = 12000")
    assert ask(reply(json.dumps(GOOD)), "{}", Bounds(leave=12_000 - FULL + 1)).problem == "limit"
    assert ask.calls == []
    assert ask(reply(json.dumps(GOOD)), "{}", Bounds(leave=12_000 - FULL)).draft


def test_after_an_unclear_end_the_reply_names_the_full_amount(ask):
    """A program that counts for itself must count what the database counts."""
    assert ask(httpx2.ReadTimeout("slow")).micros == FULL
    assert ask(reply("", status=529)).micros == 0


@pytest.mark.parametrize("status", [500, 504])
def test_an_error_after_the_work_may_have_started_keeps_the_full_amount(ask, owner, status):
    assert ask(reply("", status=status)).problem == "unavailable"
    assert recorded(owner)[3] == FULL


def test_a_reply_that_the_database_cannot_store_is_not_used(ask):
    bad = {**GOOD, "statements": [{**GOOD["statements"][0], "text": "We pay in 60\x00 days."}]}
    assert ask(reply(json.dumps(bad))).problem == "unusable"
