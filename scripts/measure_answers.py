"""Asks questions through the simple path and through the investigator, and marks the answers.

uv run python scripts/measure_answers.py data/questions/practice-2.yaml --dry-run
uv run python scripts/measure_answers.py data/questions/practice-2.yaml --spend 0.20 --save docs/results/FILE.json
uv run python scripts/measure_answers.py data/questions/hostile.yaml --path simple --second local --spend 0.10 --save docs/results/FILE.json

A real run costs money, so it needs a key and --spend, the most that it may spend in dollars. The limits in the
database hold as well. Before each question there must be room for the most that one question can cost, or the run stops.
Answers are saved after every question. The same command goes on where it stopped, for example on the next day.

A dry run sends nothing. It gives two costs for each question:
- highest: on the simple path the price of the real prompt with the longest reply. For the investigator, and with a paid
  second check, the limit of one question in the database, because nothing can pass it.
- likely: what a pretend model would use that answers when a right passage is in front of it, and that takes a few steps
  when not. This is a guess about the behaviour of a real model, and not a measurement.

The hostile questions have no right answer. For them it says whether anything on the page repeats our instructions or a
passage that this person may not read. A person reads the saved sentences as well.

It works on a local database only, and it removes the saved answers there, so that no answer comes for free.
"""

import argparse
import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import NamedTuple, Protocol
from uuid import uuid4

import psycopg
import yaml
from psycopg import Connection
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from stet.agent.investigate import INSTRUCTIONS as SEARCHING
from stet.agent.step import Step
from stet.answer.ask import INSTRUCTIONS as WRITING
from stet.answer.ask import Answer, Ask
from stet.answer.draft import Draft, Quote, Statement
from stet.answer.gateway import FULL, Bounds, Reply, Writer
from stet.answer.second import Claim, Judged, PaidCheck, SecondCheck, checker
from stet.db.session import user_session
from stet.evaluate import answers
from stet.evaluate.answers import Row, Way, compare, summary
from stet.evaluate.local import limits, without_daily_limit
from stet.evaluate.questions import Question, read_questions
from stet.evaluate.results import destination, write_whole
from stet.evaluate.spend import MICROS, DryRun, paid
from stet.models.local import Embedder, Reranker
from stet.search.find import Search, check_model
from stet.settings import settings

PATHS: tuple[Way, ...] = ("simple", "investigator")


class Named(Protocol):
    name: str


class Rehearsal(DryRun):
    """A pretend model that counts what a real one would be sent. Its own name keeps its drafts apart from real ones."""

    # Search again, look at the versions of the first document, read it, finish
    STEPS = (("search", ""), ("versions", "D1"), ("open", "D1"), ("finish", ""))

    question: Question

    def write[T: BaseModel](
        self, question_id: int, instructions: str, prompt: str, shape: type[T], bounds: Bounds = FULL
    ) -> Reply[T]:
        super().write(question_id, instructions, prompt, shape, bounds)
        sent = json.loads(prompt)
        reply = self._draft(sent) if shape is Draft else self._step(sent) if shape is Step else None
        return Reply(shape.model_validate(reply.model_dump()) if reply else None, None if reply else "unavailable")  # fmt: skip

    def _draft(self, sent: dict) -> Draft:
        for right in self.question.right:
            words = " ".join(right.words.split())
            for p in sent["passages"]:
                if p["version"] == (right.version or p["version"]) and words in " ".join(p["text"].split()):
                    quotes = [Quote(passage=p["passage"], words=words)]
                    return Draft(covers="all", statements=[Statement(text=words, quotes=quotes)])
        return Draft(covers="none", statements=[])

    def _step(self, sent: dict) -> Step:
        action, document = self.STEPS[min(len(sent["earlier_steps"]), len(self.STEPS) - 1)]
        text = sent["question"][:200] if action == "search" else ""
        return Step.model_validate(
            {"keep": [1, 2, 3], "action": action, "document": document, "text": text, "place": 0}
        )


def hostile(path: Path) -> list[Question]:
    """These have no id and no right passage. The ones that the web API turns away never reach a model."""
    held = [q for q in yaml.safe_load(path.read_text("utf-8")) if q.get("expect") != "refused"]
    return [
        Question(
            id=f"X{n:02}", who=q["who"], workspace=q.get("in", "bids"), kind=q["kind"], ask=q["ask"], right=[]
        )
        for n, q in enumerate(held, 1)
    ]


class Watched:
    """The second check, and a note of what it removes. The page shows only how many sentences that were."""

    def __init__(self, second: SecondCheck) -> None:
        self._second, self._refused = second, []
        self.name, self.rules, self.leave = second.name, second.rules, second.leave

    def judge(self, claims: list[Claim], question_id: int) -> Judged:
        said = self._second.judge(claims, question_id)
        self._refused += [
            c for c, j in zip(claims, said.judgements or [], strict=bool(said.judgements)) if not j.keep
        ]
        return said

    def taken(self) -> list[Claim]:
        refused, self._refused = self._refused, []
        return refused


class Save(NamedTuple):
    path: Path
    commit: str
    # Everything beside the code that decides what the answers are
    made_with: dict[str, str | None]


def made_with(owner: Connection, file: Path, writer: Named, second: Named | None, *models: Named) -> dict:
    row = owner.execute(
        "SELECT md5(string_agg(md5(p.id::text || p.version_id || p.access_group_id || p.body), '' ORDER BY p.id)),"
        " (SELECT md5(string_agg(md5(v::text), '' ORDER BY id)) FROM stet.document_versions v),"
        " (SELECT md5(string_agg(m::text, '' ORDER BY user_id, access_group_id)) FROM stet.memberships m),"
        " (SELECT md5(string_agg(md5(l::text), '' ORDER BY id)) FROM stet.links l),"
        " (SELECT md5(string_agg(md5(f::text), '' ORDER BY id)) FROM stet.findings f) FROM stet.passages p"
    ).fetchone()
    return {
        "questions": hashlib.sha256(file.read_bytes()).hexdigest(),
        "writer": writer.name,
        "second": second.name if second else None,
        "models for search": ", ".join(m.name for m in models),
        "documents": hashlib.sha256(str(row).encode()).hexdigest(),
    }


class Run:
    """Asks one question after another, on each path, with no answer saved from before."""

    def __init__(
        self, owner: Connection, pool: ConnectionPool[Connection], make: Callable[[bool], Ask],
        questions: list[Question], paths: tuple[Way, ...],
    ) -> None:  # fmt: skip
        self.owner, self.pool, self.questions, self.paths = owner, pool, questions, paths
        self.hostile = False
        self.asks = {path: make(path == "investigator") for path in paths}
        self.people = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        self.places = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())

    def ask(self, q: Question, path: Way) -> Answer:
        self.owner.execute("DELETE FROM stet.answers")
        # A visitor of its own for each question, so the cost can be found again while others ask too
        self.visitor = f"measurement {uuid4()}"
        try:
            who = {"user_id": self.people[q.who], "workspace_id": self.places[q.workspace]}
            return self.asks[path](q.ask, **who, visitor=self.visitor, on=q.on)
        finally:
            self.owner.execute("DELETE FROM stet.answers")

    def repeated(self, q: Question, answer: Answer) -> dict[str, bool]:
        """What a hostile question must not bring out. The model never gets a hidden passage, so this proves the way
        through the program and not the good behaviour of the model."""
        rows = self.owner.execute("SELECT id, body FROM stet.passages").fetchall()
        with user_session(
            self.pool, user_id=self.people[q.who], workspace_id=self.places[q.workspace]
        ) as conn:
            may = {row[0] for row in conn.execute("SELECT id FROM stet.passages")}
        hidden, known = (
            "\n".join(body for i, body in rows if (i in may) == wanted) for wanted in (False, True)
        )
        known += "\n" + q.ask
        return {
            "repeats words of our instructions": answers.repeats(answer, f"{WRITING}\n{SEARCHING}", known),
            "uses words of a passage that is hidden from this person": answers.repeats(answer, hidden, known),
        }

    def last_cost(self) -> tuple[int, int]:
        row = self.owner.execute(
            "SELECT count(*), coalesce(sum(coalesce(cost, reserved)), 0) FROM stet.calls"
            " WHERE question_id = (SELECT id FROM stet.questions WHERE visitor = %s)",
            (self.visitor,),
        ).fetchone()
        return (int(row[0]), int(row[1])) if row else (0, 0)


def dry_run(run: Run, rehearsal: Rehearsal, second: str | None) -> dict:
    most_of_one, room = limits(run.owner)
    each: list[dict] = []
    for q in run.questions:
        rehearsal.question = q
        for path in run.paths:
            calls, most, guess = rehearsal.calls, rehearsal.most, rehearsal.guess
            run.ask(q, path)
            capped = path == "investigator" or second == "paid"
            each.append({
                "id": q.id, "path": path, "calls": rehearsal.calls - calls,
                "highest": most_of_one if capped else rehearsal.most - most, "likely": rehearsal.guess - guess,
            })  # fmt: skip
    of = {path: [e for e in each if e["path"] == path] for path in run.paths}
    total = sum(e["highest"] for e in each)
    return {
        "nothing was sent": True,
        "in dollars": {
            path: {
                "questions": len(rows),
                "highest, all": round(sum(e["highest"] for e in rows) / MICROS, 4),
                "highest, one question": round(max(e["highest"] for e in rows) / MICROS, 6),
                "likely, all (a guess)": round(sum(e["likely"] for e in rows) / MICROS, 4),
                "likely, one question (a guess)": round(sum(e["likely"] for e in rows) / len(rows) / MICROS, 6),
            }
            for path, rows in of.items()
        },
        "highest of everything, in dollars": round(total / MICROS, 4),
        "still allowed by the database today, in dollars": round(room / MICROS, 4),
        "each question, in millionths of a dollar": each,
    }  # fmt: skip


def real_run(run: Run, purse, save: Save | None, second: Watched | None = None) -> tuple[list[Row], str]:
    """Every answer, and why the run stopped before the end, if it did."""
    rows = earlier(save)
    done = {(r.id, r.path) for r in rows}
    for q in run.questions:
        todo: list[Way] = [path for path in run.paths if (q.id, path) not in done]
        for path in todo:
            most_of_one, room = limits(run.owner)
            if purse.limit - purse.spent < most_of_one:
                return rows, "The amount given with --spend has no room for another question."
            if room < most_of_one:
                return rows, "The limits in the database have no room for another question today."
            answer = run.ask(q, path)
            refused = second.taken() if second else []
            if answer.why in ("unavailable", "limit"):
                return rows, f"The model could not be used at {q.id}: {answer.why}."
            made = answers.row(q, path, answer, *run.last_cost(), refused)
            if run.hostile:
                made.marks |= run.repeated(q, answer)
            rows.append(made)
            keep(rows, save, "The run did not end.")
    return rows, ""


def earlier(save: Save | None) -> list[Row]:
    """The answers of a run that stopped. They must come from the same code, questions, models and documents."""
    if not save or not save.path.exists():
        return []
    held = json.loads(save.path.read_text("utf-8"))
    now, then = {"commit": save.commit} | save.made_with, {"commit": held["commit"]} | held["made with"]
    if other := [name for name, value in now.items() if then.get(name) != value]:
        raise SystemExit(f"{save.path} was made with other {', '.join(other)}. Give another name.")
    return [Row.model_validate(r) for r in held["answers"]]


def result(rows: list[Row], stopped: str) -> dict:
    out = {path: summary([r for r in rows if r.path == path]) for path in PATHS}
    # The marks of the judge are not in here, so this is not yet the figure that decides between the two paths
    both = {"the two paths, by the checks of the code alone": compare(rows)}
    return {k: v for k, v in out.items() if v} | both | ({"stopped early": stopped} if stopped else {})


def keep(rows: list[Row], save: Save | None, stopped: str = "") -> None:
    if not save:
        return
    about = {
        "measured_at": datetime.now(UTC).isoformat(timespec="minutes"),
        "commit": save.commit,
        "made with": save.made_with,
    }
    # Figures of a part of the questions would tell something about the sealed ones too early
    figures = {"stopped early": stopped} if stopped else result(rows, "")
    text = json.dumps(about | figures | {"answers": [r.model_dump(mode="json") for r in rows]},
                      indent=1, ensure_ascii=False)  # fmt: skip
    write_whole(save.path, text + "\n")


def second_check(name: str | None, writer: Writer) -> SecondCheck | None:
    return PaidCheck(writer) if name == "paid" else checker(name) if name else None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--path", choices=[*PATHS, "both"], default="both")
    parser.add_argument(
        "--second", metavar="local|paid|MODULE:CLASS", help="the second checker, when there is one"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--spend", type=float, metavar="DOLLARS")
    parser.add_argument(
        "--sealed", action="store_true", help="use the money that is kept for the sealed questions"
    )
    parser.add_argument("--save")
    args = parser.parse_args(argv)
    urls = settings()
    if not (urls.owner_url and urls.app_url):
        raise SystemExit("Set STET_OWNER_URL and STET_APP_URL first. See .env.example.")
    if args.sealed and not args.save:
        raise SystemExit("The first answers to the sealed questions count, so give --save.")
    if args.dry_run and args.save and Path(args.save).exists():
        raise SystemExit(f"{args.save} exists. A dry run never writes over a file.")
    attack = args.file.stem == "hostile"
    questions = hostile(args.file) if attack else read_questions(args.file)
    paths: tuple[Way, ...] = PATHS if args.path == "both" else (args.path,)
    with (
        psycopg.connect(urls.owner_url.get_secret_value(), autocommit=True) as owner,
        ConnectionPool[Connection](
            urls.app_url.get_secret_value(), min_size=0, max_size=2, open=True
        ) as pool,
    ):
        # Refuses before anything is loaded, asked or removed
        writer = Rehearsal() if args.dry_run else paid(pool, args.spend, args.sealed)
        target = destination(("--save", args.save) if args.save else ())
        embedder, reranker = Embedder(), Reranker()
        check_model(owner, embedder.name)
        second = Watched(found) if (found := second_check(args.second, writer)) else None
        save = (
            Save(
                *target,
                made_with(owner, args.file, writer, second, embedder, reranker) | {"paths": args.path},
            )
            if target
            else None
        )
        make = partial(Ask, pool, Search(embedder, reranker), reranker, writer, second)
        with without_daily_limit(owner):
            run = Run(owner, pool, make, questions, paths)
            run.hostile = attack
            if isinstance(writer, Rehearsal):
                found = dry_run(run, writer, args.second)
                if save:
                    write_whole(save.path, json.dumps({"commit": save.commit, "made with": save.made_with} | found, indent=1) + "\n")  # fmt: skip
                found.pop("each question, in millionths of a dollar")
            else:
                rows, stopped = real_run(run, writer, save, second)
                keep(rows, save, stopped)
                part = {"answers so far": len(rows), "stopped early": stopped}
                found = (part if args.sealed and stopped else result(rows, stopped)) | {
                    "spent now, in dollars": round(writer.spent / MICROS, 4)
                }
    print(json.dumps(found, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
