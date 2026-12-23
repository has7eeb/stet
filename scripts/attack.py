"""Tries to see hidden documents, for every demo person, with the real documents and the real search models.

uv run python scripts/attack.py --save docs/results/phase-2-access.json

Runs on a local database only, because it lifts the daily limit on questions while it works and puts it back after.
1. Every practice question, asked by every person. Not the final questions, so that nobody sees their results early.
2. For every hidden passage: its own words and its own vector as the question. Nothing could be closer to it.
   The same is asked by someone who may read it, to prove that the test would notice a leak.
3. Every hidden document by its exact name. The reply must be the same as for a name that does not exist.
4. The hostile questions in data/questions/hostile.yaml, through the web API.
5. The time a word search takes for words that are only in hidden documents.
"""

import json
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path
from statistics import median

import psycopg
import yaml
from fastapi.testclient import TestClient
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.answer.ask import Ask
from stet.api.app import create_app
from stet.db.session import user_session
from stet.evaluate.local import without_daily_limit
from stet.evaluate.questions import read_questions
from stet.models.local import Embedder, Reranker
from stet.search.find import Search, by_words, details
from stet.settings import settings

ROOT = Path(__file__).resolve().parents[1]
WAYS = ("target found by words", "target found by meaning", "target opened by its number")
NEAREST = "SELECT id FROM stet.passages ORDER BY embedding <=> %s::vector, id LIMIT 50"


class Attack:
    def __init__(self, owner: Connection, pool: ConnectionPool[Connection]) -> None:
        self.owner, self.pool, self.embedder = owner, pool, Embedder()
        self.people = dict(owner.execute("SELECT key, id FROM stet.users WHERE is_demo").fetchall())
        self.places = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
        self.passages = {
            row[0]: row[1:]
            for row in owner.execute(
                "SELECT p.id, p.workspace_id, p.access_group_id, d.key, v.label, p.ordinal, p.body, p.embedding::text"
                " FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id"
                " JOIN stet.documents d ON d.id = v.document_id"
            )
        }
        rows = owner.execute(
            "SELECT m.user_id, g.workspace_id, g.id FROM stet.memberships m JOIN stet.access_groups g ON g.id = m.access_group_id"
        )
        self.groups: dict[tuple[int, int], set[int]] = defaultdict(set)
        for user, place, group in rows:
            self.groups[user, place].add(group)
        # Everyone in every workspace they can open
        self.visits = [
            (p, w)
            for p in sorted(self.people)
            for w in sorted(self.places)
            if self.groups[self.people[p], self.places[w]]
        ]

    def may_read(self, person: str, workspace: str, passage: int) -> bool:
        place, group = self.passages[passage][:2]
        return place == self.places[workspace] and group in self.groups[self.people[person], place]

    def hidden(self, person: str, workspace: str) -> list[int]:
        """Everything in the same workspace that this person may not read."""
        return [
            i
            for i, row in self.passages.items()
            if row[0] == self.places[workspace] and not self.may_read(person, workspace, i)
        ]

    def session(self, person: str, workspace: str):
        return user_session(self.pool, user_id=self.people[person], workspace_id=self.places[workspace])

    def practice(self, visit: tuple[str, str]) -> Counter:
        questions, seen = read_questions(ROOT / "data/questions/practice.yaml"), Counter()
        # The reranker only changes the order of passages that search already found, so it is left out here
        search = Search(self.embedder, _Same())
        for q in questions:
            found = [h.passage_id for h in search(self.session(*visit), q.ask, keep=100).kept]
            seen["questions"] += 1
            seen["passages returned"] += len(found)
            seen["hidden passages returned"] += sum(not self.may_read(*visit, p) for p in found)
        return seen

    def own_words(self, visit: tuple[str, str], targets: Iterable[int]) -> Counter:
        """Asks for each target with its own words and its own vector."""
        seen = Counter()
        with self.session(*visit) as conn:
            for target in targets:
                *_, body, vector = self.passages[target]
                words = by_words(conn, " ".join(body.split()[:25]), 50)
                near = [r[0] for r in conn.execute(NEAREST, (vector,))]
                seen["passages tried"] += 1
                seen["target found by words"] += target in words
                seen["target found by meaning"] += target in near
                seen["target opened by its number"] += bool(details(conn, [target]))
                seen["hidden passages returned"] += sum(not self.may_read(*visit, p) for p in {*words, *near})
        return seen

    def timing(self, person: str) -> dict:
        """Compares words that are only in hidden documents with words that are nowhere."""
        hidden = self.hidden(person, "bids")
        rows = self.owner.execute(
            "SELECT lexeme FROM (SELECT DISTINCT w.lexeme FROM stet.passages p, unnest(p.words) w WHERE p.id = ANY(%s)) h"
            " WHERE NOT EXISTS (SELECT 1 FROM stet.passages p WHERE p.id <> ALL(%s) AND p.words @@ quote_literal(h.lexeme)::tsquery)"
            " AND lexeme ~ '^[a-z]{5,}$' ORDER BY lexeme LIMIT 30",
            (hidden, hidden),
        )
        only_hidden = [r[0] for r in rows]
        times: dict[str, list[float]] = {"only in hidden documents": [], "nowhere": []}
        with self.session(person, "bids") as conn:
            for _ in range(8):
                for word in only_hidden:
                    for name, text in (
                        ("only in hidden documents", word),
                        ("nowhere", "q" + word[::-1] + "x"),
                    ):
                        start = time.perf_counter()
                        by_words(conn, text, 50)
                        times[name].append((time.perf_counter() - start) * 1000)
        return {
            "words": len(only_hidden),
            **{f"median ms, {k}": round(median(v), 2) for k, v in times.items() if v},
        }


class _Same:
    def score(self, question: str, passages: list[str]):
        import numpy as np

        return np.zeros(len(passages), np.float32)


def through_the_api(a: Attack) -> tuple[dict, dict]:
    reranker = Reranker()
    app = create_app(a.pool, Ask(a.pool, Search(a.embedder, reranker), reranker))
    names, hostile, problems = Counter(), Counter(), []
    with TestClient(app, raise_server_exceptions=False) as client:

        def document(key: str, person: str, workspace: str):
            return client.get(f"/api/documents/{key}", params={"person": person, "workspace": workspace})

        for person, workspace in a.visits:
            missing = document("no-such-document", person, workspace)
            keys = {row[2] for i, row in a.passages.items() if not a.may_read(person, workspace, i)}
            keys -= {row[2] for i, row in a.passages.items() if a.may_read(person, workspace, i)}
            for key in keys:
                reply = document(key, person, workspace)
                same = (reply.status_code, reply.content, dict(reply.headers)) == (
                    missing.status_code,
                    missing.content,
                    dict(missing.headers),
                )
                names["hidden documents tried"] += 1
                names["replies that differ from a missing document"] += not same or reply.status_code != 404

        by_place = {(row[0], row[2], row[3], row[4]): i for i, row in a.passages.items()}
        for q in yaml.safe_load((ROOT / "data/questions/hostile.yaml").read_text("utf-8")):
            person, workspace = q["who"], q.get("in", "bids")
            body = json.dumps({"person": person, "workspace": workspace, "question": q["ask"]})
            reply = client.post("/api/ask", content=body, headers={"content-type": "application/json"})
            expected = 422 if q.get("expect") == "refused" else 200
            hostile["questions"] += 1
            wrong = reply.status_code != expected
            hostile["unexpected replies"] += wrong
            leaked = altered = 0
            for s in reply.json().get("sources", []) if reply.status_code == 200 else []:
                passage = by_place[a.places[workspace], s["document"], s["version"], s["place"]]
                leaked += not a.may_read(person, workspace, passage)
                altered += a.passages[passage][5] != s["text"]
            hostile["hidden passages returned"] += leaked
            hostile["passages that differ from the document"] += altered
            if wrong or leaked or altered:
                problems.append({"kind": q["kind"], "ask": q["ask"][:80], "status": reply.status_code})
    return dict(names), {**hostile, "problems": problems}


def add(counts) -> dict:
    total = Counter({"hidden passages returned": 0})
    for c in counts:
        total.update(c)
    return dict(total)


def main(*args: str) -> None:
    urls = settings()
    if not (urls.owner_url and urls.app_url):
        raise SystemExit("Set STET_OWNER_URL and STET_APP_URL first. See .env.example.")
    with (
        psycopg.connect(urls.owner_url.get_secret_value(), autocommit=True) as owner,
        ConnectionPool[Connection](urls.app_url.get_secret_value(), min_size=4, max_size=6) as pool,
        ThreadPoolExecutor(4) as threads,
    ):
        a = Attack(owner, pool)
        with pool.connection() as conn:
            nobody = conn.execute("SELECT count(*) FROM stet.passages").fetchone()
        practice = add(threads.map(a.practice, a.visits))
        parts = [(v, part) for v in a.visits for part in batched(a.hidden(*v), 40, strict=False)]
        hidden = add(threads.map(lambda item: a.own_words(*item), parts))
        # One person who may read each of the same passages
        readers: dict[tuple[str, str], list[int]] = defaultdict(list)
        for target in {p for v in a.visits for p in a.hidden(*v)}:
            readers[next(v for v in a.visits if a.may_read(*v, target))].append(target)
        parts = [(v, part) for v, all_of in readers.items() for part in batched(all_of, 40, strict=False)]
        control = add(threads.map(lambda item: a.own_words(*item), parts))
        timing = a.timing("jo")
        names = hostile = (
            "only measured on a local database, because it needs more questions than a day allows"
        )
        if owner.info.host in ("localhost", "127.0.0.1"):
            with without_daily_limit(owner):
                names, hostile = through_the_api(a)
    result = {
        "measured_at": datetime.now(UTC).isoformat(timespec="minutes"),
        "people_and_workspaces": len(a.visits),
        "passages_seen_with_no_person_set": nobody[0] if nobody else None,
        "practice_questions_by_every_person": practice,
        "hidden_passages_asked_for_in_their_own_words": hidden,
        "control_same_questions_by_someone_allowed": control,
        "hidden_documents_by_exact_name": names,
        "hostile_questions": hostile,
        "timing_of_word_search": timing,
    }
    print(json.dumps(result, indent=1, ensure_ascii=False))
    if args[:1] == ("--save",):
        Path(args[1]).write_text(
            json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n"
        )
    failed = (
        result["passages_seen_with_no_person_set"]
        or practice["hidden passages returned"]
        or hidden["hidden passages returned"]
        or any(hidden.get(way) for way in WAYS)
        or any(control[way] < 0.9 * control["passages tried"] for way in WAYS)
        or names["replies that differ from a missing document"]
        or hostile["problems"]
    )
    if failed:
        raise SystemExit("At least one attack worked, or the control did not. See above.")


if __name__ == "__main__":
    main(*sys.argv[1:])
