"""Lets a second model mark the sentences of saved answers: does their source fully support them?

uv run python scripts/judge_answers.py docs/results/ANSWERS.json --dry-run
uv run python scripts/judge_answers.py docs/results/ANSWERS.json --spend 0.30 [--save docs/results/MARKS.json]

The file comes from scripts/measure_answers.py. With data/questions/written.json the judge marks the sentences that two
readers have marked, and the result says how often they agree. The judge is Sonnet 5.6, a model from another size class than the
writer. It reads the whole passage, so it can also see a limit that stands in another line than the quote. The sentences
go out in batches at half the price, which can take hours. Each batch fits in --spend and in what the database still
allows today. Marks are kept in cache/judged, so a sentence is paid for once, and the same command goes on after a stop.
"""

import argparse
import hashlib
import json
from collections import Counter
from functools import partial
from pathlib import Path

import anthropic
import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.answer.second import Claim
from stet.evaluate.answers import Row
from stet.evaluate.judge import INSTRUCTIONS, MODEL, aside, fetch, groups, send
from stet.evaluate.local import limits, without_daily_limit
from stet.evaluate.results import ROOT, destination, write, write_whole
from stet.evaluate.spend import MICROS, alone, check_lock, service, with_key
from stet.settings import settings

FOLDER = ROOT / "cache/judged"
SUPPORT = ("full", "partly", "none")
# With one of these marks the question file knows the answer. Without one, a true sentence can still answer another question.
KEY = {"holds every fact", "says that there is no answer", "shows both sides"}


def name(claim: Claim) -> str:
    """Another sentence, passage, judge or instruction makes another name, and then the sentence is asked again."""
    return hashlib.sha256(json.dumps([MODEL, INSTRUCTIONS, claim[:2]]).encode()).hexdigest()


def saved() -> dict[str, dict]:
    file = FOLDER / "marks.json"
    return json.loads(file.read_text("utf-8")) if file.exists() else {}


def read(file: Path) -> list[Row]:
    held = json.loads(file.read_text("utf-8"))
    if why := held.get("stopped early"):
        raise SystemExit(f"The run in {file.name} did not end: {why} Marks for a part of it would mislead.")
    return [Row.model_validate(r) for r in held["answers"]]


def read_marked(file: Path) -> tuple[list[Claim], dict[str, list[str]]]:
    """Sentences with the marks of two readers, in the same order."""
    held = json.loads(file.read_text("utf-8"))
    other = json.loads((file.parent / "marks-second-reader.json").read_text("utf-8"))["written"]
    second = {c["sentence"]: c["mark"] for c in other}
    if len(second) != len(other):
        raise SystemExit(
            "The second reader marked the same sentence twice, so a mark could belong to either."
        )
    claims = [
        Claim(c["sentence"], tuple(dict.fromkeys(tuple(held["sources"][key]) for key, _ in c["quotes"])))
        for c in held["claims"]
    ]
    return claims, {
        "first reader": [c["mark"] for c in held["claims"]],
        "second reader": [second[c["sentence"]] for c in held["claims"]],
    }


def agreement(claims: list[Claim], readers: dict[str, list[str]], marks: dict[str, dict]) -> dict:
    said = [marks.get(name(c), {}).get("support") or "no mark" for c in claims]
    return {
        reader: {
            "the same": f"{sum(a == b for a, b in zip(given, said, strict=True))} of {len(said)}",
            **{f"{a}, judge {b}": n for (a, b), n in sorted(Counter(zip(given, said, strict=True)).items())},
        }
        for reader, given in readers.items()
    }


def sentences(rows: list[Row]) -> dict[str, list[Claim]]:
    """The sentences that each path shows, and the ones that the second check removed."""
    out = {}
    for of, more in (("claims", ""), ("refused", ", removed by the second check")):
        for row in rows:
            if claims := getattr(row, of):
                out.setdefault(row.path + more, []).extend(claims)
    return out


def right(rows: list[Row], marks: dict[str, dict]) -> dict:
    """An answer is right when the question file finds nothing wrong and the judge supports every sentence. Questions
    without an answer in the file are not counted."""
    good: dict[str, set[str]] = {r.path: set() for r in rows}
    known = [r for r in rows if KEY & r.marks.keys()]
    all_of = Counter(r.path for r in known)
    for r in known:
        supported = all(marks.get(name(c), {}).get("support") == "full" for c in r.claims)
        good[r.path].update([r.id] if r.good and supported else [])
    of: dict = {path: f"{len(right)} of {all_of[path]}" for path, right in good.items()}
    if len(good) == 2:
        for path, other in (("simple", "investigator"), ("investigator", "simple")):
            of[f"only {path}"] = sorted(good[path] - good[other])
    return of


def batch_of(owner: Connection) -> Path:
    """Where the batch is kept that was sent and not fetched yet. The numbers of its calls belong to one database."""
    return FOLDER / f"batch-{owner.info.port}-{owner.info.dbname}.json"


def cost(claims: list[Claim]) -> int:
    return sum(aside([claims[n] for n in group]) for group in groups(claims))


def keep(marks: dict[str, dict]) -> None:
    write_whole(FOLDER / "marks.json", json.dumps(marks, indent=1, ensure_ascii=False))


def collect(
    client: anthropic.Anthropic, pool: ConnectionPool[Connection], batch: Path, marks: dict[str, dict]
) -> int:
    """Waits for the batch that was sent, and keeps its marks. A sentence without a usable mark is kept as that."""
    sent = batch.with_suffix(".sentences")
    given, spent = fetch(client, pool, batch)
    for n, key in enumerate(json.loads(sent.read_text("utf-8"))):
        mark = given.get((0, n))
        marks[key] = {"support": mark and mark.support, "why": mark.why if mark else "no usable mark"}
    keep(marks)
    batch.unlink()
    sent.unlink()
    return spent


def mark(
    client: anthropic.Anthropic, pool: ConnectionPool[Connection], owner: Connection, claims: list[Claim],
    dollars: float, marks: dict[str, dict],
) -> tuple[dict[str, dict], str]:  # fmt: skip
    """The marks, and why it stopped before the end, if it did."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    left, batch = int(dollars * MICROS), batch_of(owner)
    if batch.exists():
        left -= collect(client, pool, batch, marks)
    if long := {
        name(c): {"support": None, "why": "too long for one request"} for c in claims if not groups([c])
    }:
        marks |= long
        keep(marks)
    while todo := [c for c in dict.fromkeys(claims) if name(c) not in marks]:
        room = limits(owner)[1]
        fit = len(todo)
        while fit and cost(todo[:fit]) > min(left, room):
            fit -= 1
        if not fit:
            return marks, f"There is no room for more {'today' if room < left else 'in the amount'}."
        names = json.dumps([name(c) for c in todo[:fit]])
        check_lock()
        write_whole(batch.with_suffix(".sentences"), names)
        send(client, pool, [todo[:fit]], left / MICROS, batch)
        left -= collect(client, pool, batch, marks)
    return marks, ""


def report(of: dict[str, list[Claim]], marks: dict[str, dict]) -> dict:
    out = {}
    for path, claims in of.items():
        count = Counter(marks[name(c)]["support"] if name(c) in marks else "not asked" for c in claims)
        out[path] = {
            "sentences": len(claims),
            **{s: count[s] for s in SUPPORT},
            "no mark": count[None],
            **({"not asked yet": count["not asked"]} if count["not asked"] else {}),
            # A sentence without a mark does not count as supported
            "fully supported": f"{count['full']} of {len(claims)}",
        }
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--spend", type=float, metavar="DOLLARS")
    parser.add_argument(
        "--sealed", action="store_true", help="use the money that is kept for the sealed questions"
    )
    parser.add_argument("--save")
    args = parser.parse_args(argv)
    marks = saved()
    if args.file.name == "written.json":
        claims, readers = read_marked(args.file)
        of, about = {"written": claims}, partial(agreement, claims, readers)
        title = "the judge and the readers"
    else:
        rows = read(args.file)
        of, about = sentences(rows), partial(right, rows)
        title = "right answers with every sentence fully supported"
    todo = [c for c in dict.fromkeys(c for claims in of.values() for c in claims) if name(c) not in marks]
    if args.dry_run:
        most = {"sentences to mark": len(todo), "requests": len(groups(todo)), "highest cost in dollars": round(cost(todo) / MICROS, 4)}  # fmt: skip
        print(json.dumps({"nothing was sent": True} | most, indent=1))
        return
    to = destination(("--save", args.save) if args.save else ())
    if not ((owner_url := settings().owner_url) and (app_url := settings().app_url)):
        raise SystemExit("Set STET_OWNER_URL and STET_APP_URL first. See .env.example.")
    why = ""
    with (
        psycopg.connect(owner_url.get_secret_value(), autocommit=True) as owner,
        ConnectionPool[Connection](app_url.get_secret_value(), min_size=0, max_size=2, open=True) as pool,
    ):
        if todo or batch_of(owner).exists():
            client = with_key()
            alone(owner_url.get_secret_value(), pool)
            # Another program can have changed them before this one was alone
            marks = saved()
            # Marks that are paid for already need no new money
            if batch_of(owner).exists():
                collect(client, pool, batch_of(owner), marks)
        if any(name(c) not in marks for c in todo):
            client = service(pool, args.spend, args.sealed)
            with without_daily_limit(owner):
                marks, why = mark(client, pool, owner, todo, args.spend or 0, marks)
    if why and args.sealed:
        print(json.dumps({"stopped early": why, "the marks so far": "are kept and not shown"}, indent=1))
        return
    each = {path: [{"sentence": c.sentence, **marks.get(name(c), {})} for c in claims] for path, claims in of.items()}  # fmt: skip
    found = {
        "judge": MODEL,
        title: about(marks),
        "paths": report(of, marks),
    } | ({"stopped early": why} if why else {})
    write(found | {"each sentence": each}, to)


if __name__ == "__main__":
    main()
