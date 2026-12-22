"""Asks every question through the real search and writes the results to a file.

python -m stet.evaluate.run practice
python -m stet.evaluate.run final --save docs/results/phase-2-search.json
"""

import json
import subprocess
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.db.session import user_session
from stet.evaluate.questions import Question, QuestionError, read_questions, resolve
from stet.evaluate.scores import first_right, share, spread
from stet.models.local import Embedder, Reranker
from stet.search.find import Search, by_meaning, by_words
from stet.search.merge import merge
from stet.settings import settings

ROOT = Path(__file__).resolve().parents[3]
METHODS = ("words only", "meaning only", "both merged", "both merged, then reranked")


def answer_key(owner: psycopg.Connection, questions: list[Question]) -> dict[str, list[set[int]]]:
    """The right passages for each question. A question whose asker cannot read the answer is a mistake in the file."""
    key = {}
    for q in questions:
        key[q.id] = [resolve(owner, q.workspace, r) for r in q.right]
        groups = readable(owner, q.who)
        for passages in key[q.id]:
            found = owner.execute(
                "SELECT DISTINCT access_group_id FROM stet.passages WHERE id = ANY(%s)", (list(passages),)
            )
            if not {g for (g,) in found} <= groups:
                raise QuestionError(f"{q.id}: {q.who} is not allowed to read the right passage")
    return key


def readable(owner: psycopg.Connection, person: str) -> set[int]:
    rows = owner.execute(
        "SELECT m.access_group_id FROM stet.memberships m JOIN stet.users u ON u.id = m.user_id WHERE u.key = %s",
        (person,),
    )
    return {g for (g,) in rows}


def measure(name: str) -> dict:
    urls = settings()
    if not (urls.owner_url and urls.app_url):
        raise SystemExit("Set STET_OWNER_URL and STET_APP_URL first. See .env.example.")
    questions = read_questions(ROOT / f"data/questions/{name}.yaml")
    embedder, reranker = Embedder(), Reranker()
    search = Search(embedder, reranker)
    with (
        psycopg.connect(urls.owner_url.get_secret_value()) as owner,
        ConnectionPool[Connection](urls.app_url.get_secret_value(), min_size=1, max_size=2) as pool,
    ):
        people = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        workspaces = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
        group_of = dict(owner.execute("SELECT id, access_group_id FROM stet.passages").fetchall())
        key = answer_key(owner, questions)
        places, everything, versions, times, rows, leaks = defaultdict(list), [], [], [], [], 0
        for q in questions:
            with user_session(pool, user_id=people[q.who], workspace_id=workspaces[q.workspace]) as conn:
                words, meaning = by_words(conn, q.ask, 50), by_meaning(conn, embedder.question(q.ask), 50)
                found = search(conn, q.ask, keep=50)
            order = [h.passage_id for h in found.kept]
            times.append(sum(found.milliseconds.values()))
            leaks += len({group_of[p] for p in {*words, *meaning, *order}} - readable(owner, q.who))
            if not q.right:
                continue
            right = set().union(*key[q.id])
            for method, result in zip(METHODS, (words, meaning, merge([words, meaning]), order), strict=True):
                places[method].append(first_right(result, right))
            place = places[METHODS[-1]][-1]
            everything.append(all(first_right(order[:10], part) for part in key[q.id]))
            if q.kind == "version":
                documents = {h.document for h in found.kept if h.passage_id in right}
                first = next((h for h in found.kept if h.document in documents), None)
                versions.append(bool(first and first.passage_id in right))
            rows.append({"id": q.id, "kind": q.kind, "place": place})
    total = len(rows)
    in_ten = sum(p is not None and p <= 10 for p in places[METHODS[-1]])
    return {
        "questions": name,
        "answerable": total,
        "without_evidence": len(questions) - total,
        "right_passage_within": {
            m: {str(n): round(share(places[m], n), 3) for n in (1, 3, 5, 8, 10, 50)} for m in METHODS
        },
        "within_10_range": [round(x, 3) for x in spread(in_ten, total)],
        "all_evidence_within_10": round(sum(everything) / total, 3),
        "right_version_first": f"{sum(versions)} of {len(versions)}",
        "hidden_passages_seen": leaks,
        "passages_searched": len(group_of),
        "milliseconds": {"median": median(times), "slowest": max(times)},
        "models": [embedder.name, reranker.name],
        "missed_in_10": [r for r in rows if r["place"] is None or r["place"] > 10],
        "places": rows,
    }


def main(name: str, *rest: str) -> None:
    result = measure(name)
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT, check=False
    )
    result = {
        "measured_at": datetime.now(UTC).isoformat(timespec="minutes"),
        "commit": commit.stdout.strip(),
        **result,
    }
    if rest[:1] == ("--save",):
        Path(rest[1]).parent.mkdir(parents=True, exist_ok=True)
        Path(rest[1]).write_text(json.dumps(result, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k != "places"}, indent=1))


if __name__ == "__main__":
    main(*(sys.argv[1:] or ["practice"]))
