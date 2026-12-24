"""A measurement must leave the records of the database as it found them."""

from stet.evaluate.local import without_daily_limit


def test_a_question_that_cost_money_during_a_measurement_keeps_its_record(owner):
    owner.execute("TRUNCATE stet.questions, stet.calls")
    before = owner.execute("SELECT * FROM stet.limits").fetchone()
    with without_daily_limit(owner):
        owner.execute("SELECT stet.start_question('free')")
        paid = owner.execute("SELECT stet.start_question('paid')").fetchone()[0]
        owner.execute("SELECT stet.reserve_money(%s, 100, 'm')", (paid,))
    assert owner.execute("SELECT visitor FROM stet.questions").fetchall() == [("paid",)]
    assert owner.execute("SELECT reserved FROM stet.calls").fetchall() == [(100,)]
    assert owner.execute("SELECT * FROM stet.limits").fetchone() == before
