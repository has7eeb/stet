"""How often the version that applied on the day of a question comes first.

    uv run python scripts/measure_dates.py [--save docs/results/phase-3-dates.json]

It asks the open questions about versions and dates through the real search, as each asker, and then lets the dates
decide the order. The day is the one that the question names, the one in the question file, or today. The versions of
one line are the versions of a document, its editions, and the documents that it replaced or that replaced it.
"""

import sys
from datetime import UTC, datetime

import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.answer.applies import DOES_NOT_APPLY, bring_applicable, question_date, standing
from stet.db.session import user_session
from stet.evaluate.questions import read_questions
from stet.evaluate.results import ROOT, destination, write
from stet.evaluate.run import answer_key
from stet.graph.compare import editions
from stet.models.local import Embedder, Reranker
from stet.search.find import Search, details
from stet.settings import settings

SETS = ("practice", "final", "everyday", "practice-2")


def lines(owner: Connection) -> dict[str, set[str]]:
    """For each document, the documents of its line."""
    of: dict[str, set[str]] = {key: {key} for (key,) in owner.execute("SELECT key FROM stet.documents")}
    pairs = owner.execute(
        "SELECT a.key, b.key FROM stet.replacements r JOIN stet.documents a ON a.id = r.from_document"
        " JOIN stet.documents b ON b.id = r.to_document WHERE r.confirmed"
    ).fetchall()
    titles = owner.execute("SELECT key, title FROM stet.documents").fetchall()
    pairs += [
        (a, b) for n, (a, one) in enumerate(titles) for b, other in titles[n + 1 :] if editions(one, other)
    ]
    for a, b in pairs:
        joined = of[a] | of[b]
        for key in joined:
            of[key] = joined
    return of


def main(*args: str) -> None:
    to, urls, today = destination(args), settings(), datetime.now(UTC).date()
    assert urls.owner_url and urls.app_url
    search, rows = Search(Embedder(), Reranker()), []
    with (
        psycopg.connect(urls.owner_url.get_secret_value()) as owner,
        ConnectionPool[Connection](urls.app_url.get_secret_value(), min_size=1, max_size=1) as pool,
    ):
        users = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        workspaces = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
        line = lines(owner)
        for s in SETS:
            questions = [
                q
                for q in read_questions(ROOT / f"data/questions/{s}.yaml")
                if q.right and (q.on or q.kind in ("version", "dated"))
            ]
            key = answer_key(owner, questions)
            for q in questions:
                on = q.on or question_date(q.ask, today) or today
                here = {"user_id": users[q.who], "workspace_id": workspaces[q.workspace]}
                hits = search(user_session(pool, **here), q.ask).kept
                right = {(h.document, h.version) for h in details(owner, sorted(set().union(*key[q.id])))}
                with user_session(pool, **here) as conn:
                    hits = bring_applicable(conn, hits, on, today)
                family = set().union(*(line[document] for document, _ in right))
                shown = [h for h in hits if h.document in family]
                place = next((n for n, h in enumerate(shown) if (h.document, h.version) in right), None)
                before = shown[:place]
                rows.append(
                    {
                        "id": f"{s}/{q.id}",
                        "day": str(on),
                        "right_version_first": place == 0,
                        "one_that_did_not_apply_before_it": any(
                            standing(h, on, today) in DOES_NOT_APPLY for h in before
                        ),
                        "another_version_before_it": bool(before),
                        "found": place is not None,
                    }
                )
    count = lambda field: sum(r[field] for r in rows)  # noqa: E731
    write({"questions": len(rows), **{f: count(f) for f in list(rows[0])[2:]}, "rows": rows}, to)


if __name__ == "__main__":
    main(*sys.argv[1:])
