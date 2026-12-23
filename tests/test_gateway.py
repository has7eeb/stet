"""Uses the real Anthropic client with a pretend network, so no request leaves this computer and nothing is charged."""

import json

import anthropic
import httpx2
import pytest
from psycopg_pool import ConnectionPool

from stet.answer.draft import Draft
from stet.answer.gateway import MAX_OUTPUT_TOKENS, Claude, cost

GOOD = {
    "covers": "all",
    "statements": [{"text": "We pay in 60 days.", "quotes": [{"passage": 1, "words": "in 60 days"}]}],
}


def reply(text, stop="end_turn", status=200):
    body = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
        "content": [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": text}],
        "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 3000, "output_tokens": 400},
    }  # fmt: skip
    if status != 200:
        body = {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}
    return httpx2.Response(status, json=body)


@pytest.fixture
def ask(owner, app_url):
    owner.execute("TRUNCATE stet.questions RESTART IDENTITY")
    owner.execute("UPDATE stet.limits SET month_micros = 4000000, day_micros = 300000")
    calls = []

    def run(answer, prompt="{}"):
        def network(request):
            calls.append(json.loads(request.content))
            if isinstance(answer, Exception):
                raise answer
            return answer

        client = anthropic.Anthropic(
            api_key="not-a-key",
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(network)),
        )
        with ConnectionPool(app_url, min_size=1, max_size=1) as pool:
            with pool.connection() as conn:
                question = conn.execute("SELECT stet.start_question('a')").fetchone()[0]
            return Claude(client, pool).write(question, "Rules", prompt, Draft)

    run.calls = calls
    return run


def recorded(owner):
    return owner.execute("SELECT calls, input_tokens, output_tokens, micros FROM stet.questions").fetchone()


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
    # 7 bytes and 2,000 tokens for the format, then 2,000 tokens of output: 201 + 1,000
    assert recorded(owner)[3] == 1201


@pytest.mark.parametrize(
    ("text", "stop"),
    [(json.dumps(GOOD), "refusal"), ('{"covers": "all", "stat', "max_tokens"), (json.dumps(GOOD), "schema_enforcement_failed"),
     ("not json", "end_turn"), ('{"covers": "sure", "statements": []}', "end_turn")],
)  # fmt: skip
def test_a_reply_that_is_cut_off_refused_or_badly_formed_is_not_used_but_is_paid_for(ask, owner, text, stop):
    assert ask(reply(text, stop)).problem == "unusable"
    assert recorded(owner)[3] == 500


def test_the_most_a_call_can_cost_is_never_below_the_real_cost():
    prompt = "x" * 40_000
    most = cost("claude-haiku-5-5", len(prompt) + 2000, MAX_OUTPUT_TOKENS)
    assert most >= cost("claude-haiku-5-5", len(prompt), MAX_OUTPUT_TOKENS)


@pytest.mark.parametrize("status", [500, 504])
def test_an_error_after_the_work_may_have_started_keeps_the_full_amount(ask, owner, status):
    assert ask(reply("", status=status)).problem == "unavailable"
    assert recorded(owner)[3] == 1201


def test_a_reply_that_the_database_cannot_store_is_not_used(ask):
    bad = {**GOOD, "statements": [{**GOOD["statements"][0], "text": "We pay in 60\x00 days."}]}
    assert ask(reply(json.dumps(bad))).problem == "unusable"
