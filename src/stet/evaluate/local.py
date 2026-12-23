"""For measurements on a local database: what may still be spent, and more questions than one visitor has in a day."""

from collections.abc import Iterator
from contextlib import contextmanager

from psycopg import Connection


@contextmanager
def without_daily_limit(owner: Connection) -> Iterator[None]:
    if owner.info.host not in ("localhost", "127.0.0.1"):
        raise SystemExit("This changes the daily limit while it works, so it only runs on a local database.")
    limits = owner.execute("SELECT visitor_questions, day_questions FROM stet.limits").fetchone()
    last = owner.execute("SELECT coalesce(max(id), 0) FROM stet.questions").fetchone()
    # shortcut: if this program is killed, the higher number of questions a day stays, use a separate database then
    try:
        # The limits on money stay as they are
        owner.execute("UPDATE stet.limits SET visitor_questions = 100000, day_questions = 100000")
        yield
    finally:
        owner.execute("UPDATE stet.limits SET visitor_questions = %s, day_questions = %s", limits)
        # A question that cost money keeps its record, even one that somebody asked while this was running
        owner.execute(
            "DELETE FROM stet.questions q WHERE id > %s AND NOT EXISTS"
            " (SELECT 1 FROM stet.calls WHERE question_id = q.id)",
            last,
        )


def limits(owner: Connection) -> tuple[int, int]:
    """The most that one question can cost, and what the day and the month still allow."""
    row = owner.execute(
        "SELECT question_micros, least("
        " CASE WHEN now() < raised_until THEN raised_day_micros ELSE day_micros END - (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('day', now(), 'UTC')),"
        " month_micros - (SELECT coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls WHERE reserved_at >= date_trunc('month', now(), 'UTC')))"
        " FROM stet.limits"
    ).fetchone()
    if not row:
        raise SystemExit("The database holds no limits.")
    return int(row[0]), int(row[1])
