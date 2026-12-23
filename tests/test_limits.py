"""The limits live in the database. These tests run as the live application's login."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest


@pytest.fixture
def limits(owner):
    def set_to(**values):
        for name, value in values.items():
            owner.execute(f"UPDATE stet.limits SET {name} = %s", (value,))

    owner.execute("TRUNCATE stet.questions, stet.answers RESTART IDENTITY")
    set_to(month_micros=4_000_000, day_micros=300_000, visitor_questions=20, day_questions=200)
    set_to(question_micros=300_000, question_calls=12)
    return set_to


@pytest.fixture
def app(app_url, limits):
    with psycopg.connect(app_url, autocommit=True) as conn:
        yield conn


def start(app, visitor="a"):
    return app.execute("SELECT stet.start_question(%s)", (visitor,)).fetchone()[0]


def reserve(app, question, most):
    return app.execute("SELECT stet.reserve_money(%s, %s, 'm')", (question, most)).fetchone()[0]


def finish(app, question, cost):
    app.execute("SELECT stet.settle_call(%s, 10, 5, %s)", (question, cost))
    app.execute("SELECT stet.finish_question(%s, 'answered', 100)", (question,))


def test_one_visitor_is_stopped_and_another_is_not(app, limits):
    limits(visitor_questions=2)
    assert start(app) and start(app)
    assert start(app) is None
    assert start(app, "b")


def test_everyone_together_is_stopped_at_the_daily_number(app, limits):
    limits(day_questions=2)
    assert start(app, "a") and start(app, "b")
    assert start(app, "c") is None


@pytest.mark.parametrize("limit", ["day_micros", "month_micros"])
def test_money_is_refused_before_the_limit_is_passed(app, limits, limit):
    limits(**{limit: 1000})
    assert reserve(app, start(app), 600)
    assert not reserve(app, start(app), 401)
    assert reserve(app, start(app), 400)


def test_the_real_cost_frees_what_was_not_used(app, limits):
    limits(day_micros=1000)
    first = start(app)
    assert reserve(app, first, 900)
    assert not reserve(app, start(app), 200)
    finish(app, first, 100)
    assert reserve(app, start(app), 900)


def test_a_call_that_never_reported_back_keeps_its_full_amount(app, limits):
    limits(day_micros=1000)
    first = start(app)
    reserve(app, first, 900)
    finish(app, first, None)
    assert not reserve(app, start(app), 200)


def test_yesterday_counts_for_the_month_but_not_for_today(app, owner, limits):
    limits(day_micros=1000, month_micros=1500)
    first = start(app)
    reserve(app, first, 1000)
    owner.execute(
        "UPDATE stet.questions SET asked_at = date_trunc('day', now(), 'UTC') - interval '1 second', reserved_at = date_trunc('day', now(), 'UTC') - interval '1 second'"
    )
    same_month = owner.execute(
        "SELECT asked_at >= date_trunc('month', now(), 'UTC') FROM stet.questions"
    ).fetchone()[0]
    assert reserve(app, start(app), 501) is (not same_month)
    assert reserve(app, start(app), 400)


def test_one_question_can_pay_for_one_call_only(app):
    question = start(app)
    assert reserve(app, question, 100)
    assert not reserve(app, question, 100)


def test_two_questions_at_once_cannot_both_use_the_last_of_the_money(app, app_url, limits):
    limits(day_micros=1000)
    questions = [start(app) for _ in range(8)]

    def ask(question):
        with psycopg.connect(app_url, autocommit=True) as conn:
            return reserve(conn, question, 600)

    with ThreadPoolExecutor(8) as threads:
        assert sum(threads.map(ask, questions)) == 1


@pytest.mark.parametrize("amount", [0, -5, None])
def test_an_amount_that_would_add_money_is_refused(app, amount):
    with pytest.raises(psycopg.errors.RaiseException):
        reserve(app, start(app), amount)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE stet.limits SET month_micros = 999999999",
        "SELECT * FROM stet.limits",
        "SELECT * FROM stet.questions",
        "DELETE FROM stet.questions",
        "SELECT * FROM stet.answers",
        "INSERT INTO stet.answers VALUES ('k', '{}')",
    ],
)
def test_the_application_cannot_read_or_change_the_tables(app, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(sql)


def test_the_visitor_code_is_cleared_after_two_days(app, owner):
    start(app)
    owner.execute("UPDATE stet.questions SET asked_at = now() - interval '3 days'")
    start(app, "b")
    assert owner.execute("SELECT visitor FROM stet.questions ORDER BY id").fetchall() == [("",), ("b",)]


def test_a_saved_answer_is_found_only_by_its_exact_key(app):
    app.execute("SELECT stet.save_answer('key-1', '{\"a\": 1}')")
    assert app.execute("SELECT stet.saved_answer('key-1')").fetchone()[0] == {"a": 1}
    assert app.execute("SELECT stet.saved_answer('key-2')").fetchone()[0] is None


def test_money_set_aside_after_midnight_counts_for_the_new_day(app, owner, limits):
    """A question can start just before midnight and call the model just after it."""
    limits(day_micros=1000)
    late = start(app)
    owner.execute("UPDATE stet.questions SET asked_at = now() - interval '1 day'")
    assert reserve(app, late, 900)
    assert not reserve(app, start(app), 200)


@pytest.mark.parametrize("model", [None, ""])
def test_money_is_never_set_aside_without_the_name_of_the_model(app, model):
    question = start(app)
    with pytest.raises(psycopg.errors.RaiseException):
        app.execute("SELECT stet.reserve_money(%s, 100, %s)", (question, model))


def test_a_cost_is_only_accepted_after_money_was_set_aside(app):
    question = start(app)
    with pytest.raises(psycopg.errors.RaiseException):
        finish(app, question, 100)


def test_a_slow_query_of_the_application_is_stopped_by_the_database(app):
    assert app.execute("SHOW statement_timeout").fetchone()[0] == "10s"


@pytest.mark.parametrize("call", ["stet.start_question('b')", "stet.reserve_money(%(q)s, 100, 'm')"])
def test_a_second_question_waits_until_the_first_has_been_counted(app, app_url, call):
    """Without the lock both would read the same total, and both would be allowed."""
    question = start(app)
    with psycopg.connect(app_url) as first, psycopg.connect(app_url) as second:
        first.execute("SELECT stet.start_question('a')")
        second.execute("SET LOCAL lock_timeout = '300ms'")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            second.execute(f"SELECT {call}", {"q": question})


def test_a_finished_question_cannot_pay_again_or_be_rewritten(app, owner):
    question = start(app)
    assert reserve(app, question, 500)
    finish(app, question, 200)
    assert not reserve(app, question, 500)
    finish(app, question, 0)
    assert owner.execute("SELECT micros FROM stet.questions").fetchone()[0] == 200
    unpaid = start(app)
    finish(app, unpaid, 0)
    assert not reserve(app, unpaid, 500)


def test_a_cost_below_zero_is_refused(app):
    question = start(app)
    reserve(app, question, 500)
    with pytest.raises(psycopg.errors.RaiseException):
        finish(app, question, -1)


def test_a_saved_answer_is_forgotten_after_a_day(app, owner):
    """Its key holds the date of the day, so it could never be found later anyway."""
    app.execute("SELECT stet.save_answer('key-1', '{\"a\": 1}')")
    owner.execute("UPDATE stet.answers SET made_at = now() - interval '25 hours'")
    assert app.execute("SELECT stet.saved_answer('key-1')").fetchone()[0] is None
    app.execute("SELECT stet.save_answer('key-2', '{\"a\": 1}')")
    assert owner.execute("SELECT count(*) FROM stet.answers").fetchone()[0] == 1


def test_a_new_database_starts_with_the_agreed_limits():
    code = (Path(__file__).resolve().parents[1] / "migrations/002_limits.sql").read_text("utf-8")
    # 4 dollars a month, 30 cents a day, 20 questions for one visitor, 200 for everyone
    assert "INSERT INTO stet.limits VALUES (true, 4000000, 300000, 20, 200);" in code


def test_the_functions_with_extra_rights_are_closed_to_everyone_else(owner):
    rows = owner.execute(
        "SELECT proname, proconfig, has_function_privilege('public', p.oid, 'EXECUTE') FROM pg_proc p"
        " JOIN pg_namespace n ON n.oid = p.pronamespace WHERE nspname = 'stet' AND prosecdef"
    ).fetchall()
    assert len(rows) >= 5
    # A fixed search path means that nobody can put a table of their own in front of the real one
    assert [r[0] for r in rows if r[1] != ['search_path=""'] or r[2]] == []


def test_the_application_cannot_make_temporary_tables(app):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute("CREATE TEMP TABLE mine (a int)")


def settle(app, question, cost):
    app.execute("SELECT stet.settle_call(%s, 10, 5, %s)", (question, cost))


def test_one_question_cannot_cost_more_than_its_own_limit(app, limits):
    limits(question_micros=1000)
    question = start(app)
    assert reserve(app, question, 600)
    settle(app, question, 500)
    assert not reserve(app, question, 501)
    assert reserve(app, question, 500)


def test_a_question_has_a_highest_number_of_calls(app, limits):
    limits(question_calls=2)
    question = start(app)
    for _ in range(2):
        assert reserve(app, question, 10)
        settle(app, question, 1)
    assert not reserve(app, question, 10)


def test_the_next_call_waits_until_the_last_one_is_settled(app):
    question = start(app)
    assert reserve(app, question, 100)
    assert not reserve(app, question, 100)


def test_a_call_with_an_unknown_cost_stays_counted_in_full_and_the_costs_add_up(app, owner):
    question = start(app)
    for amount, real in ((100, 40), (200, None)):
        assert reserve(app, question, amount)
        settle(app, question, real)
    assert owner.execute("SELECT micros, reserved, calls FROM stet.questions").fetchone() == (240, 0, 2)


def test_a_closed_question_can_spend_nothing_more(app):
    question = start(app)
    finish(app, question, 0)
    assert not reserve(app, question, 10)
