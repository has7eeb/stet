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

import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.db.session import user_session
from stet.evaluate.questions import Question, QuestionError, read_questions, resolve
from stet.evaluate.scores import (
    changes,
    first_right,
    mean_reciprocal,
    percentile,
    right_version,
    share,
    spread,
)
from stet.models.local import Embedder, Reranker
from stet.search.find import Search, by_meaning, by_words, check_model, details
from stet.search.merge import merge
from stet.settings import settings

ROOT = Path(__file__).resolve().parents[3]
METHODS = (
    "BM25",
    "semantic",
    "hybrid",
    "BM25, reranked",
    "semantic, reranked",
    "hybrid, reranked",
)
STET = METHODS[-1]
# What each part adds, as a step from one method to the next
STEPS = {
    "add BM25 to semantic": ("semantic", "hybrid"),
    "add semantic to BM25": ("BM25", "hybrid"),
    "add the reranker to hybrid": ("hybrid", STET),
    "add BM25 when the reranker is on": ("semantic, reranked", STET),
    "add semantic when the reranker is on": ("BM25, reranked", STET),
}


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
        check_model(owner, embedder.name)
        people = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        workspaces = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
        rule_of = {
            p: (workspace, group)
            for p, workspace, group in owner.execute(
                "SELECT id, workspace_id, access_group_id FROM stet.passages"
            )
        }
        key = answer_key(owner, questions)
        places, everything, versions, rows, leaks = defaultdict(list), [], [], [], 0
        times: dict[str, list[int]] = defaultdict(list)
        # The first question also loads pages of the database into memory, so it is asked once and not counted
        search(
            user_session(pool, user_id=people[questions[0].who], workspace_id=workspaces["bids"]), "warm up"
        )
        for q in questions:
            here = {"user_id": people[q.who], "workspace_id": workspaces[q.workspace]}
            # The timed search comes first, so no other search has already read the same pages for it
            found = search(user_session(pool, **here), q.ask, keep=50)
            with user_session(pool, **here) as conn:
                words, meaning = by_words(conn, q.ask, 50), by_meaning(conn, embedder.question(q.ask), 50)
                hits = details(conn, list({*words, *meaning}))
            order = [h.passage_id for h in found.kept]
            for part, ms in {**found.milliseconds, "total": sum(found.milliseconds.values())}.items():
                times[part].append(ms)
            scores = reranker.score(q.ask, [f"{h.context}\n{h.body}" for h in hits])
            score = {h.passage_id: float(s) for h, s in zip(hits, scores, strict=True)}
            alone = [sorted(ids, key=lambda p: -score[p]) for ids in (words, meaning)]
            may_read = {(workspaces[q.workspace], group) for group in readable(owner, q.who)}
            leaks += sum(rule_of[p] not in may_read for p in {*words, *meaning, *order})
            if not q.right:
                continue
            right = set().union(*key[q.id])
            for method, result in zip(
                METHODS, (words, meaning, merge([words, meaning]), *alone, order), strict=True
            ):
                places[method].append(first_right(result, right))
            place = places[STET][-1]
            everything.append(all(first_right(order[:10], part) for part in key[q.id]))
            if q.kind == "version":
                wanted = owner.execute(
                    "SELECT DISTINCT d.key, v.label FROM stet.passages p JOIN stet.document_versions v ON v.id ="
                    " p.version_id JOIN stet.documents d ON d.id = v.document_id WHERE p.id = ANY(%s)",
                    (list(right),),
                ).fetchall()
                versions.append(right_version([(h.document, h.version) for h in found.kept], set(wanted)))
            rows.append({"id": q.id, "kind": q.kind, "place": place})
    total = len(rows)
    in_ten = sum(p is not None and p <= 10 for p in places[STET])
    return {
        "questions": name,
        "answerable": total,
        "without_evidence": len(questions) - total,
        "right_passage_within": {
            m: {str(n): round(share(places[m], n), 3) for n in (1, 3, 5, 8, 10, 50)} for m in METHODS
        },
        "mean_reciprocal_rank_at_10": {m: round(mean_reciprocal(places[m]), 3) for m in METHODS},
        "questions_changed_in_10": {s: changes(places[a], places[b]) for s, (a, b) in STEPS.items()},
        "within_10_range": [round(x, 3) for x in spread(in_ten, total)],
        "all_evidence_within_10": round(sum(everything) / total, 3),
        "right_version_first": f"{sum(versions)} of {len(versions)}",
        "hidden_passages_seen": leaks,
        "passages_searched": len(rule_of),
        "milliseconds": {
            part: {"median": percentile(t, 0.5), "95th percentile": percentile(t, 0.95), "slowest": max(t)}
            for part, t in times.items()
        },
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
