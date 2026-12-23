"""Lets a second model mark the sentences of saved answers: does their source fully support them?

uv run python scripts/judge_answers.py docs/results/ANSWERS.json --dry-run
uv run python scripts/judge_answers.py docs/results/ANSWERS.json --spend 0.30 [--save docs/results/MARKS.json]

The file comes from scripts/measure_answers.py. The judge is Sonnet 5.6, a model from another size class than the
writer. It reads the whole passage, so it can also see a limit that stands in another line than the quote. The sentences
go out in batches at half the price, which can take hours. Each batch fits in --spend and in what the database still
allows today. Marks are kept in cache/judged, so a sentence is paid for once, and the same command goes on after a stop.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import anthropic
import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.answer.second import Claim
from stet.evaluate.judge import INSTRUCTIONS, MODEL, aside, fetch, groups, send
from stet.evaluate.local import limits, without_daily_limit
from stet.evaluate.results import ROOT, destination, write
from stet.evaluate.spend import MICROS, service
from stet.settings import settings

FOLDER = ROOT / "cache/judged"
SUPPORT = ("full", "partly", "none")


def name(claim: Claim) -> str:
    """Another sentence, passage, judge or instruction makes another name, and then the sentence is asked again."""
    return hashlib.sha256(json.dumps([MODEL, INSTRUCTIONS, claim[:2]]).encode()).hexdigest()


def saved() -> dict[str, dict]:
    file = FOLDER / "marks.json"
    return json.loads(file.read_text("utf-8")) if file.exists() else {}


def sentences(file: Path) -> dict[str, list[Claim]]:
    out: dict[str, list[Claim]] = {}
    for row in json.loads(file.read_text("utf-8"))["answers"]:
        out.setdefault(row["path"], []).extend(
            Claim(c["sentence"], tuple((title, text) for title, text in c["sources"])) for c in row["claims"]
        )
    return out


def cost(claims: list[Claim]) -> int:
    return sum(aside([claims[n] for n in group]) for group in groups(claims))


def collect(client: anthropic.Anthropic, pool: ConnectionPool[Connection], marks: dict[str, dict]) -> int:
    """Waits for the batch that was sent, and keeps its marks. A sentence without a usable mark is kept as that."""
    batch, sent = FOLDER / "batch.json", FOLDER / "batch-sentences.json"
    given, spent = fetch(client, pool, batch)
    for n, key in enumerate(json.loads(sent.read_text("utf-8"))):
        mark = given.get((0, n))
        marks[key] = {"support": mark and mark.support, "why": mark.why if mark else "no usable mark"}
    (FOLDER / "marks.json").write_text(json.dumps(marks, indent=1, ensure_ascii=False), "utf-8")
    batch.unlink()
    sent.unlink()
    return spent


def mark(
    client: anthropic.Anthropic, pool: ConnectionPool[Connection], owner: Connection, claims: list[Claim],
    dollars: float, marks: dict[str, dict],
) -> tuple[dict[str, dict], str]:  # fmt: skip
    """The marks, and why it stopped before the end, if it did."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    left = int(dollars * MICROS)
    if (FOLDER / "batch.json").exists():
        left -= collect(client, pool, marks)
    while todo := [c for c in dict.fromkeys(claims) if name(c) not in marks]:
        room = limits(owner)[1]
        fit = len(todo)
        while fit and cost(todo[:fit]) > min(left, room):
            fit -= 1
        if not fit:
            return marks, f"There is no room for more {'today' if room < left else 'in the amount'}."
        names = json.dumps([name(c) for c in todo[:fit]])
        (FOLDER / "batch-sentences.json").write_text(names, "utf-8")
        send(client, pool, [todo[:fit]], left / MICROS, FOLDER / "batch.json")
        left -= collect(client, pool, marks)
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
    of, marks = sentences(args.file), saved()
    todo = [c for c in dict.fromkeys(c for claims in of.values() for c in claims) if name(c) not in marks]
    if args.dry_run:
        most = {"sentences to mark": len(todo), "requests": len(groups(todo)), "highest cost in dollars": round(cost(todo) / MICROS, 4)}  # fmt: skip
        print(json.dumps({"nothing was sent": True} | most, indent=1))
        return
    client = service(args.spend, args.sealed)
    to = destination(("--save", args.save) if args.save else ())
    if not ((owner_url := settings().owner_url) and (app_url := settings().app_url)):
        raise SystemExit("Set STET_OWNER_URL and STET_APP_URL first. See .env.example.")
    with (
        psycopg.connect(owner_url.get_secret_value(), autocommit=True) as owner,
        ConnectionPool[Connection](app_url.get_secret_value(), min_size=0, max_size=2, open=True) as pool,
        without_daily_limit(owner),
    ):
        marks, why = mark(client, pool, owner, todo, args.spend or 0, marks)
    each = {path: [{"sentence": c.sentence, **marks.get(name(c), {})} for c in claims] for path, claims in of.items()}  # fmt: skip
    found = {"judge": MODEL, "paths": report(of, marks)} | ({"stopped early": why} if why else {})
    write(to, found | {"each sentence": each})


if __name__ == "__main__":
    main()
