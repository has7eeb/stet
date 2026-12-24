"""Measures the checker on pairs of a claim and the words given as its proof.

uv run python scripts/measure_checker.py data/questions/claims-practice.yaml [--list] [--save FILE]
uv run python scripts/measure_checker.py data/questions/claims-own.yaml tuning|aside [--list] [--save FILE]
uv run python scripts/measure_checker.py data/questions/written.json [--list] [--save FILE]
uv run python scripts/measure_checker.py data/questions/limits-tuning.yaml --second local [--list] [--save FILE]

The files claims-own.yaml and claims-own-2.yaml hold their own sources and need no database. Their sources are split
in two by a fingerprint of their text, so nobody can choose which ones are easy: "tuning" was used to improve the
rules and "aside" was not. The sentences in written.json were not made to be right or wrong: a model wrote them as
answers, and another one marked them. There "wrong" means that something is not in the source or a limit is left out.
In the limits files every "wrong" sentence leaves out a limit that the same document gives. They are read from the
database too, because the page shows such a limit beside the sentence. That has its own figures, "limits beside the
sentence": it never counts as removed.

With --second the rules, the second checker and both together are reported on the same claims. "local" is the open
model on this computer, together with the rules that count beside it. "paid" is the paid one and needs a key and --spend DOLLARS. With --dry-run it only prints how many calls it would make and what they could
cost. Any other checker is named as "package.module:Class", and that class has to fit `SecondCheck`.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

import psycopg
import yaml
from psycopg_pool import ConnectionPool

from stet.answer.check import check, clause, leaves_condition_out, locate, needed
from stet.answer.draft import Draft, Quote, Statement
from stet.answer.gateway import finish
from stet.answer.nearby import limits_of
from stet.answer.second import Claim, PaidCheck, SecondCheck, checker
from stet.answer.sentences import in_context, whole_sentence
from stet.evaluate.questions import QuestionError, read_claims, resolve
from stet.evaluate.results import destination, write
from stet.evaluate.spend import DryRun, paid
from stet.search.limits import limits_elsewhere
from stet.settings import settings

IN_ONE_CALL, TRIES = 4, 3


class Case(NamedTuple):
    id: str
    fault: str
    claim: str
    # The words of each quote, with the title and the text of the passage that they come from
    quotes: tuple[tuple[str, tuple[str, str]], ...]


def own(path: Path, part: str) -> list[Case]:
    return [
        Case(
            f"{source['title'].split(' >')[0]} {n}",
            fault,
            claim,
            ((words, (source["title"], source["text"])),),
        )
        for source in yaml.safe_load(path.read_text("utf-8"))
        if part == ("aside" if hashlib.sha256(source["text"].encode()).digest()[0] % 2 else "tuning")
        for n, (fault, words, claim) in enumerate(source["claims"], 1)
    ]


# What the marks say about a sentence. "none" is the name of no fault here, and of no support in the files.
MARKS = {"full": "none", "none": "no support"}


def fault(claim: Claim) -> str:
    if claim.supported:
        return "none"
    return claim.fault if claim.fault != "none" else "not supported"


def written(path: Path) -> list[Case]:
    told = json.loads(path.read_text("utf-8"))
    return [
        Case(
            c["id"],
            MARKS.get(c["mark"], c["mark"]),
            c["sentence"],
            tuple((words, tuple(told["sources"][key])) for key, words in c["quotes"]),
        )
        for c in told["claims"]
    ]


def passages(owner: psycopg.Connection, claims) -> dict[str, tuple[str, str]]:
    """The title and the text of the passage that holds the proof of each claim."""
    found = {}
    for c in claims:
        for workspace in ("bids", "hr"):
            try:
                ids = resolve(owner, workspace, c.proof)
            except QuestionError:
                continue
            title, label, heading, body = owner.execute(
                "SELECT d.title, v.label, p.heading, p.body FROM stet.passages p JOIN stet.document_versions v"
                " ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id WHERE p.id = %s",
                (min(ids),),
            ).fetchone()  # pyright: ignore[reportGeneralTypeIssues]
            found[c.id] = (f"{title} {label} {heading}", body)
            break
    return found


def practice(path: Path) -> list[Case]:
    claims = read_claims(path)
    url = settings().owner_url
    if not url:
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    with psycopg.connect(url.get_secret_value()) as owner:
        sources = passages(owner, claims)
    return [Case(c.id, fault(c), c.claim, ((c.proof.words, sources[c.id]),)) for c in claims]


def left_out(path: Path) -> tuple[list[Case], list[dict]]:
    told = yaml.safe_load(path.read_text("utf-8"))
    cases = [
        Case(
            c["id"],
            MARKS.get(c["mark"], c["mark"]),
            c["sentence"],
            ((c["quote"], (f"{c['title']} {c['version']} {c['heading']}", c["passage"])),),
        )
        for c in told
    ]
    return cases, told


def beside_sentence(told: list[dict], removed: list[str]) -> dict:
    """Whether the reader gets the missing limit when the sentence stays, and how many other lines come along."""
    url = settings().owner_url
    if not url:
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    with psycopg.connect(url.get_secret_value()) as owner:
        ids = {}
        for c in told:
            row = owner.execute(
                "SELECT p.id FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id"
                " JOIN stet.documents d ON d.id = v.document_id"
                " WHERE d.key = %s AND v.label = %s AND p.heading = %s AND p.body = %s",
                (c["document"], c["version"], c["heading"], c["passage"]),
            ).fetchone()
            if not row:
                raise SystemExit(f"{c['id']}: the passage is not in the database")
            ids[c["id"]] = row[0]
        elsewhere = limits_elsewhere(owner, list(set(ids.values())))
    counts, right = Counter(), []
    for c, reason in zip(told, removed, strict=True):
        body = c["passage"]
        start, end = whole_sentence(body, *locate(body, c["quote"]))  # pyright: ignore[reportGeneralTypeIssues]
        far = [(f.heading, f.full) for f in elsewhere.get(ids[c["id"]], [])]
        lines = [" ".join(text.split()) for _, text in limits_of(c["sentence"], body, [(start, end)], far)]
        if c["mark"] == "full":
            if not reason:
                right.append(len(lines))
            continue
        limit = " ".join(c["limit"].split())
        note = " ".join(f"{c['title']} {c['version']} {c['heading']} {in_context(body, start, end)}".split())
        kind = (
            "removed"
            if reason
            else "shown beside the sentence"
            if any(limit in line for line in lines)
            else "only in the source note"
            if limit in note
            else "not shown"
        )
        counts[kind] += 1
        counts[f"{c['where']}: {kind}"] += 1
    wrong = sum(c["mark"] != "full" for c in told)
    safe = counts["removed"] + counts["shown beside the sentence"]
    return {
        "removed, or the missing limit stands beside it": f"{safe} of {wrong}",
        "each sentence that leaves a limit out": dict(sorted(counts.items())),
        "right sentences with at least one line beside them": f"{sum(map(bool, right))} of {len(right)}",
        "lines beside right sentences": sum(right),
    }


def by_rules(cases: list[Case], only: frozenset[str] | None = None) -> list[str]:
    """Why the rules, or some of them, remove each claim. Nothing means that they keep it."""
    out = []
    for c in cases:
        quotes = [Quote(passage=n, words=words) for n, (words, _) in enumerate(c.quotes, 1)]
        draft = Draft(covers="all", statements=[Statement(text=c.claim, quotes=quotes)])
        removed = check(draft, [source for _, source in c.quotes], only).removed
        out.append(removed[0].reason if removed else "")
    return out


def calls(cases: list[Case]) -> list[list[int]]:
    """Puts claims about different sources together, as in an answer. Two claims about one source would show the model
    which one was changed."""
    groups: list[list[int]] = []
    for n, case in enumerate(cases):
        free = (
            g
            for g in groups
            if len(g) < IN_ONE_CALL
            and not any({s for _, s in cases[m].quotes} & {s for _, s in case.quotes} for m in g)
        )
        if group := next(free, None):
            group.append(n)
        else:
            groups.append([n])
    return groups


def by_second(cases: list[Case], second: SecondCheck, start=lambda: 0, done=lambda _question: None) -> list[str]:  # fmt: skip
    """Why the second checker removes each claim. It sees every claim here, also those that the rules remove."""
    out = [""] * len(cases)
    for group in calls(cases):
        claims = []
        for c in (cases[n] for n in group):
            near, sources = [], []
            for words, (title, body) in c.quotes:
                if not (found := locate(body, words)):
                    raise SystemExit(f"{c.id}: the words of the proof are not in the source")
                near.append(clause(body, *found))
                sources.append((title, in_context(body, *whole_sentence(body, *found))))
            missing = second.rules is not None and leaves_condition_out(c.claim, near)
            claims.append(
                Claim(c.claim, tuple(dict.fromkeys(sources)), " ".join(needed(c.claim, near)), missing)
            )
        # A paid call can end without a verdict. Only that one is asked again, not the whole list.
        for _ in range(TRIES):
            question = start()
            judged = second.judge(claims, question).judgements
            done(question)
            if judged:
                break
        for n, judgement in zip(group, judged or [None] * len(group), strict=True):
            out[n] = "did not run" if judgement is None else "" if judgement.keep else judgement.reason
    return out


def figures(cases: list[Case], removed: list[str]) -> dict:
    good, total = Counter(), Counter(c.fault for c in cases)
    for c, reason in zip(cases, removed, strict=True):
        good[c.fault] += bool(reason) != (c.fault == "none")
    right, wrong = total["none"], total.total() - total["none"]
    return {
        "right sentences kept": f"{good['none']} of {right}",
        "wrong sentences removed": f"{good.total() - good['none']} of {wrong}",
        "removed by kind of mistake": {
            k: f"{good[k]} of {n}" for k, n in sorted(total.items()) if k != "none"
        },
        "why right sentences were removed": dict(
            Counter(r for c, r in zip(cases, removed, strict=True) if r and c.fault == "none").most_common()
        ),
    }


def with_paid(cases: list[Case], dollars: float | None) -> tuple[list[str], dict]:
    url = settings().app_url
    if not url:
        raise SystemExit("Set STET_APP_URL first. See .env.example.")
    with ConnectionPool(url.get_secret_value(), min_size=0, max_size=2, open=True) as pool:
        purse = paid(pool, dollars)

        def start() -> int:
            with pool.connection() as conn:
                # A visitor of its own, because one visitor has only a few questions a day
                row = conn.execute("SELECT stet.start_question(%s)", (f"measurement {uuid4()}",)).fetchone()
            if not (row and row[0]):
                raise SystemExit("The database allows no more questions today.")
            return row[0]

        removed = by_second(cases, PaidCheck(purse), start, lambda q: finish(pool, q, "measured", 0))
        spent = {
            "paid calls": purse.calls,
            "calls without a verdict": purse.calls - len(calls(cases)),
            "cost in dollars": round(purse.spent / 1_000_000, 4),
        }
    return removed, spent


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("part", nargs="?", choices=["tuning", "aside"])
    parser.add_argument("--list", action="store_true", help="print each claim that was judged wrongly")
    parser.add_argument("--second", metavar="local|paid|MODULE:CLASS")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--spend", type=float, metavar="DOLLARS")
    parser.add_argument("--save")
    args = parser.parse_args(argv)
    to = destination(("--save", args.save) if args.save else ())
    told = []
    if args.file.suffix == ".json":
        cases = written(args.file)
    elif args.file.stem.startswith("limits-"):
        cases, told = left_out(args.file)
    else:
        cases = own(args.file, args.part) if args.part else practice(args.file)
    name = {"claims": f"{args.file.stem} {args.part or ''}".strip()}
    rules = by_rules(cases)
    if args.dry_run:
        dry = DryRun()
        by_second(cases, PaidCheck(dry))
        write({**name, "claims to judge": len(cases), **dry.report()}, None)
        return
    if args.second:
        if args.second == "paid":
            second, about = with_paid(cases, args.spend)
            beside = rules
        else:
            free = checker(args.second)
            second, about = by_second(cases, free), {}
            beside = by_rules(cases, free.rules)
        if "did not run" in second:
            # A part of the claims would give a figure that nobody can compare with the others
            raise SystemExit(f"{second.count('did not run')} claims were not checked. {about}")
        both = [a or b for a, b in zip(beside, second, strict=True)]
        ways = {"rules alone": rules, "second checker alone": second, "both together": both}
        result = {
            **name,
            "second checker": args.second,
            **about,
            **{k: figures(cases, v) for k, v in ways.items()},
        }
    else:
        both, result = rules, {**name, **figures(cases, rules)}
    if told:
        result["limits beside the sentence"] = beside_sentence(told, both)
    if args.list:
        for c, reason in zip(cases, both, strict=True):
            if bool(reason) == (c.fault == "none"):
                print(
                    c.id,
                    c.fault,
                    [reason] if reason else [],
                    "|",
                    c.claim,
                    "|",
                    " // ".join(w for w, _ in c.quotes),
                )
    write(result, to)


if __name__ == "__main__":
    main()
