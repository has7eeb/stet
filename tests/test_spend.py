from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from stet.answer.draft import Draft
from stet.answer.gateway import Bounds, Reply, most
from stet.evaluate import spend
from stet.evaluate.spend import DryRun, Purse, paid

NAME = "claude-haiku-5-5"
ONE = most(NAME, "i", "p", Draft, 100)


class Costly:
    name = NAME

    def __init__(self, micros):
        self.micros, self.calls = micros, 0

    def write(self, *_args):
        self.calls += 1
        return Reply(Draft(covers="none", statements=[]), None, self.micros)


def ask(purse, times):
    return [purse.write(1, "i", "p", Draft, Bounds(tokens=100)).problem for _ in range(times)]


def test_it_stops_before_the_call_that_could_go_over_the_amount():
    model = Costly(ONE)
    purse = Purse(model, 2.5 * ONE / 1_000_000)
    assert ask(purse, 4) == [None, None, "limit", "limit"]
    assert (model.calls, purse.spent) == (2, 2 * ONE)


def test_a_call_that_cost_more_than_expected_stops_the_next_one():
    model = Costly(10 * ONE)
    assert ask(Purse(model, 3 * ONE / 1_000_000), 3) == [None, "limit", "limit"]


@pytest.mark.parametrize("dollars", [None, 0, -1])
def test_it_refuses_to_start_without_an_amount(monkeypatch, dollars):
    monkeypatch.setattr(spend, "settings", lambda: SimpleNamespace(anthropic_key=SecretStr("pretend")))
    with pytest.raises(SystemExit, match="costs money"):
        paid(None, dollars)


@pytest.mark.parametrize("key", [None, SecretStr("")])
def test_it_refuses_to_start_without_a_key(monkeypatch, key):
    monkeypatch.setattr(spend, "settings", lambda: SimpleNamespace(anthropic_key=key))
    with pytest.raises(SystemExit, match="no key"):
        paid(None, 1.0)


def test_a_dry_run_counts_and_sends_nothing():
    dry = DryRun()
    assert ask(dry, 3) == ["unavailable"] * 3
    assert dry.report()["paid calls"] == 3
    assert dry.most == 3 * ONE
