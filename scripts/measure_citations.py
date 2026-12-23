"""Measures the citations in two ways, without a paid model.

uv run python scripts/measure_citations.py practice --save docs/results/phase-2-citations-practice.json

1. What people see now: every quote on the page is compared with the text in the database.
2. The checker: drafts made by this script, some right and some wrong in a known way. A right one must be kept and
   a wrong one removed. These drafts are not from a real model, so they show what the checker catches and not how
   often a real model makes the mistake.
"""

import json
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.answer.ask import SENTENCE, Ask, Source
from stet.answer.check import DENIAL, WORD_VALUES, check
from stet.answer.draft import Draft, Quote, Statement
from stet.evaluate.local import without_daily_limit
from stet.evaluate.questions import Right, read_questions
from stet.models.local import Embedder, Reranker
from stet.search.find import Search, check_model
from stet.settings import settings

ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
WORDS = {str(v): k for k, v in WORD_VALUES.items()}


def flat(text: str) -> str:
    return " ".join(text.split())


def sentence_with(words: str, text: str) -> str | None:
    """The whole sentence around the right words, or the words alone when they run over a line."""
    whole = next((m[0].strip() for m in SENTENCE.finditer(text) if words in flat(m[0])), None)
    return whole or (words if words in text else None)


def belongs(source: Source, right: Right) -> bool:
    """The same words in another document or another version are not the right evidence."""
    name = right.document.removesuffix("*")
    same = source.document.startswith(name) if right.document.endswith("*") else source.document == name
    return same and right.version in ("", source.version)


def drafts(quote: str, n: int, sources: list[Source], hidden: str):
    """Yields the kind of draft, whether it should be kept, the sentence and its quotes."""
    text, words = sources[n].text, quote.split()
    right = [(n + 1, quote)]
    yield "right: exact words", True, quote, right
    styled = quote.replace("'", "\u2019").replace("-", "\u2013").replace(" ", "\n", 1)
    yield "right: other quotation marks, dashes and spacing", True, quote, [(n + 1, styled)]
    figure = NUMBER.search(quote)
    if figure and figure[0] in WORDS and figure[0] != "1":
        yield "right: number written as a word", True, quote.replace(figure[0], WORDS[figure[0]], 1), right
    if figure:
        other = str(int(float(figure[0].replace(",", ""))) + 7)
        changed = quote[: figure.start()] + other + quote[figure.end() :]
        if changed not in text:
            yield "wrong: number changed in the quote", False, changed, [(n + 1, changed)]
        if other not in f"{quote} {sources[n].title} {sources[n].version}":
            yield "wrong: number changed in the sentence only", False, changed, right
    middle = len(words) // 2
    if len(words) >= 4:
        shorter = " ".join(words[:middle] + words[middle + 1 :])
        yield "wrong: a word left out of the quote", False, shorter, [(n + 1, shorter)]
        swapped = " ".join([*words[:middle], "never", *words[middle:]])
        yield "wrong: a word added to the quote", False, swapped, [(n + 1, swapped)]
    elsewhere = next((i for i, s in enumerate(sources) if flat(quote) not in flat(s.text)), None)
    if elsewhere is not None:
        yield "wrong: another passage named", False, quote, [(elsewhere + 1, quote)]
    yield "wrong: passage number that does not exist", False, quote, [(len(sources) + 1, quote)]
    yield "wrong: quote from a document this person cannot read", False, hidden, [(n + 1, hidden)]
    yield "wrong: no quote", False, quote, []
    first, last = " ".join(words[:2]), flat(text).split()[-2:]
    joined = f"{first} {' '.join(last)}"
    if joined not in flat(text):
        yield "wrong: two parts joined as one quote", False, joined, [(n + 1, joined)]
    if not re.search("compl", quote, re.I):
        yield "wrong: a verdict added", False, f"{quote} This means that you comply.", right
    if not DENIAL.search(quote):
        yield "wrong: a 'not' added to the sentence", False, f"It is not true that {quote}", right
    else:
        opposite = DENIAL.sub("", quote, count=1)
        yield "wrong: the 'not' in the quote is left out of the sentence", False, opposite, right


def measure(name: str) -> dict:
    urls = settings()
    if not (urls.owner_url and urls.app_url):
        raise SystemExit("Set STET_OWNER_URL and STET_APP_URL first. See .env.example.")
    embedder, reranker = Embedder(), Reranker()
    shown = dict.fromkeys(("questions", "quotes shown", "quotes not found word for word"), 0)
    right_words, answerable, not_found, tried = 0, 0, 0, defaultdict(lambda: [0, 0])
    with (
        psycopg.connect(urls.owner_url.get_secret_value(), autocommit=True) as owner,
        ConnectionPool[Connection](urls.app_url.get_secret_value(), min_size=1, max_size=2) as pool,
        without_daily_limit(owner),
    ):
        check_model(owner, embedder.name)
        people = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        places = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
        ask = Ask(pool, Search(embedder, reranker), reranker)
        for q in read_questions(ROOT / f"data/questions/{name}.yaml"):
            answer = ask(
                q.ask, user_id=people[q.who], workspace_id=places[q.workspace], visitor="measurement"
            )
            shown["questions"] += 1
            sentences = []
            for quote in answer.closest:
                s = answer.sources[quote.source]
                row = owner.execute(
                    "SELECT p.body FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id"
                    " JOIN stet.documents d ON d.id = v.document_id"
                    " WHERE d.workspace_id = %s AND d.key = %s AND v.label = %s AND p.ordinal = %s",
                    (places[q.workspace], s.document, s.version, s.place),
                ).fetchone()
                words = s.text[quote.start : quote.end]
                shown["quotes shown"] += 1
                shown["quotes not found word for word"] += not (words and row and words in row[0])
                sentences.append((s, flat(words)))
            if not q.right:
                continue
            answerable += 1
            right_words += any(r.words in text and belongs(s, r) for r in q.right for s, text in sentences)
            row = owner.execute(
                "SELECT p.body FROM stet.passages p WHERE p.workspace_id = %s AND NOT EXISTS (SELECT 1 FROM stet.memberships m"
                " WHERE m.user_id = %s AND m.access_group_id = p.access_group_id) ORDER BY p.id LIMIT 1",
                (places[q.workspace], people[q.who]),
            ).fetchone()
            hidden = " ".join(row[0].split()[:12]) if row else "nothing is hidden from this person"
            for r in q.right:
                spots = (
                    (n, sentence_with(r.words, s.text)) for n, s in enumerate(answer.sources) if belongs(s, r)
                )
                n, quote = next(((n, s) for n, s in spots if s and len(s.split()) >= 2), (0, None))
                if not quote:
                    not_found += 1
                    continue
                for kind, keep, text, quotes in drafts(quote, n, answer.sources, hidden):
                    draft = Draft(
                        covers="all",
                        statements=[
                            Statement(text=text, quotes=[Quote(passage=p, words=w) for p, w in quotes])
                        ],
                    )
                    pairs = [(f"{s.title} {s.version}", s.text) for s in answer.sources]
                    kept = bool(check(draft, pairs).kept)
                    tried[kind][0] += 1
                    tried[kind][1] += kept == keep
    groups = {g: {k: v for k, v in tried.items() if k.startswith(g)} for g in ("right", "wrong")}
    return {
        "measured_at": datetime.now(UTC).isoformat(timespec="minutes"),
        "questions": name,
        "shown_now": {**shown, "right words in a sentence shown": f"{right_words} of {answerable}"},
        "checker": {
            "right passages not among the eight that were read, so no draft was made": not_found,
            "right drafts kept": "{1} of {0}".format(*map(sum, zip(*groups["right"].values(), strict=True))),
            "wrong drafts removed": "{1} of {0}".format(
                *map(sum, zip(*groups["wrong"].values(), strict=True))
            ),
            "by kind": {k: f"{good} of {n}" for k, (n, good) in sorted(tried.items())},
        },
    }


def main(name: str, *rest: str) -> None:
    result = json.dumps(measure(name), indent=1, ensure_ascii=False)
    print(result)
    if rest[:1] == ("--save",):
        Path(rest[1]).write_text(result + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main(*(sys.argv[1:] or ["practice"]))
