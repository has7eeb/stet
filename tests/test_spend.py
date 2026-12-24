import os
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from stet.answer.draft import Draft
from stet.answer.gateway import Bounds, Reply, most
from stet.db.migrate import migrate
from stet.evaluate import spend
from stet.evaluate.spend import KEPT, WHOLE, DryRun, Purse, higher_day, paid, room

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


@pytest.fixture
def other(owner_url):
    """A second database on the same server, like the one of the sealed documents."""
    name = f"stet_second_{os.getpid()}"
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
        try:
            migrate(url := make_conninfo(owner_url, dbname=name))
            yield url
        finally:
            conn.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture(autouse=True)
def end_of_program():
    """A real program ends here, and its lock ends with it."""
    yield
    while spend._locks:
        spend._locks.pop().close()


def call(url, micros, ago="0 days", cost=None):
    with psycopg.connect(url) as conn:
        [q] = conn.execute("SELECT stet.start_question('measurement')").fetchone()
        conn.execute(
            "INSERT INTO stet.calls (question_id, model, reserved_at, reserved, cost)"
            " VALUES (%s, 'pretend', now() - %s::interval, %s, %s)",
            (q, ago, micros, cost),
        )


def test_money_spent_in_another_database_counts_as_well(owner_url, other):
    before = room(owner_url)
    call(other, 2_000)
    call(other, 9_000, cost=1_000)
    assert room(owner_url) == before - 3_000


def test_a_new_month_brings_no_new_money_for_the_evaluation(owner_url, other):
    call(other, WHOLE - 500, ago="40 days")
    assert room(owner_url, sealed=True) <= 500


def test_it_refuses_more_than_what_is_left(monkeypatch, owner_url, other, pool):
    # The other databases on this server can hold real calls of today, also more than one normal day allows
    monkeypatch.setattr(spend, "DAY", WHOLE)
    call(other, room(owner_url) - 19_000)
    login = SimpleNamespace(anthropic_key=SecretStr("pretend"), owner_url=SecretStr(owner_url))
    monkeypatch.setattr(spend, "settings", lambda: login)
    with pytest.raises(SystemExit, match=r"at most \$0\.01\."):
        paid(pool, 0.02)


def test_the_money_for_the_sealed_questions_is_kept_until_they_are_asked(monkeypatch, owner_url, other):
    monkeypatch.setattr(spend, "DAY", WHOLE)
    call(other, WHOLE - KEPT - 500, ago="2 days")
    assert room(owner_url) <= 500 < room(owner_url, sealed=True)


def test_the_higher_limit_of_a_day_ends_with_the_program(monkeypatch, owner_url, owner):
    def day():
        row = (
            "SELECT day_micros, raised_day_micros, raised_until > now() + interval '1 hour' FROM stet.limits"
        )
        return owner.execute(row).fetchone()

    before, at_the_end = day(), []
    monkeypatch.setattr(spend, "register", at_the_end.append)
    higher_day(owner_url)
    assert day() == (before[0], 1_000_000, True)
    [end] = at_the_end
    end()
    assert day() == before == (before[0], None, None)


def test_the_limit_of_a_day_is_never_raised_on_a_server_far_away():
    class Far:
        info = SimpleNamespace(host="db.example.com")

    with pytest.raises(SystemExit, match="local database"):
        spend.only_local(Far())


def test_two_paid_measurements_never_run_at_once(monkeypatch, owner_url, pool):
    login = SimpleNamespace(anthropic_key=SecretStr("pretend"), owner_url=SecretStr(owner_url))
    monkeypatch.setattr(spend, "settings", lambda: login)
    with psycopg.connect(make_conninfo(owner_url, dbname="postgres")) as other:
        other.execute("SELECT pg_advisory_lock(%s)", (spend.LOCK,))
        with pytest.raises(SystemExit, match="Another paid measurement"):
            paid(pool, 0.01)


def test_nothing_is_paid_after_a_call_that_cost_more_than_was_set_aside(owner_url, other):
    call(other, 1_000, cost=1_001)
    with pytest.raises(SystemExit, match="cost more than"):
        room(owner_url)


def test_the_higher_limit_of_a_day_needs_a_program_that_still_runs(owner_url, owner, pool):
    """Found by review: after a program was killed, anybody could use the higher limit for up to three hours."""
    before = owner.execute("SELECT day_micros, month_micros FROM stet.limits").fetchone()
    owner.execute("UPDATE stet.limits SET day_micros = 1000, month_micros = 4000000, raised_day_micros = 5000,"
                  " raised_until = now() + interval '1 hour'")  # fmt: skip

    def reserved():
        with pool.connection() as conn:
            [q] = conn.execute("SELECT stet.start_question('higher')").fetchone()
            [call] = conn.execute("SELECT stet.reserve_money(%s, 2000, 'm')", (q,)).fetchone()
            conn.rollback()
        return call is not None

    owner.execute("TRUNCATE stet.questions CASCADE")
    try:
        assert not reserved()
        spend.alone(owner_url, pool)
        assert reserved()
        spend._locks.pop().close()
        assert not reserved()
    finally:
        sql = "UPDATE stet.limits SET day_micros = %s, month_micros = %s, raised_day_micros = NULL, raised_until = NULL"
        owner.execute(sql, before)


def test_nothing_is_paid_after_the_lock_was_lost(owner_url, pool):
    spend.alone(owner_url, pool)
    model = Costly(1)
    purse = Purse(model, 1.0)
    assert ask(purse, 1) == [None]
    spend._locks[0].close()
    with pytest.raises(psycopg.OperationalError):
        ask(purse, 1)
    assert model.calls == 1


def test_the_money_is_counted_in_the_database_that_spends_it(other, pool):
    """Found by review: the two addresses in the settings could point to different databases."""
    with pytest.raises(SystemExit, match="same database"):
        spend.alone(other, pool)


def test_a_database_that_cannot_be_read_stops_everything(owner_url, other, owner):
    name = psycopg.conninfo.conninfo_to_dict(other)["dbname"]
    owner.execute(f'ALTER DATABASE "{name}" ALLOW_CONNECTIONS false')
    with pytest.raises(psycopg.OperationalError):
        room(owner_url)
