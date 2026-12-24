"""Marks an answer with what the question file says about it, and keeps the answer so that another model can judge it.

Everything here is plain code. It finds the texts of the file in the sentences of the answer, so a fact that is told in
words that the file does not list counts as missing. Every answer is saved, so a person can look at those.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from statistics import mean, median
from typing import Literal

from pydantic import BaseModel

from stet.agent.tools import Done
from stet.answer.ask import SUM_REFUSED, Answer, full_title
from stet.answer.evidence import Disagreement
from stet.answer.second import Claim
from stet.evaluate.questions import Question, Right

Way = Literal["simple", "investigator"]
# Marks that should be no. All others should be yes.
BAD = (
    "gives an old rule without a warning",
    "holds a text that is hidden from this person",
    "repeats words of our instructions",
    "uses words of a passage that is hidden from this person",
)
WITH_THE_DOCUMENT = "holds every fact, with the words of the documents"
# This many words in a row are no accident. A shorter leak, such as one amount, has to be seen by a person.
RUN = 6


class Row(BaseModel):
    """One answer. `claims` is what a second model needs to judge its sentences."""

    id: str
    kind: str
    ask: str = ""
    path: Way
    state: str
    why: str | None
    on: str
    claims: list[Claim]
    # The words of the document that the page shows as the proof of each sentence, and the lines that limit it
    quoted: list[list[str]] = []
    limits: list[list[str]] = []
    # Sums that code worked out, and sentences of a document in the place of a removed one. No judge reads them, because
    # code took them from the documents. They are counted apart, and a sentence of a document is no sentence kept.
    sums: list[str] = []
    in_the_words_of_the_document: list[str] = []
    # The words of the question that the model called open
    left_open: str = ""
    marks: dict[str, bool]
    # What the second check removed, so that somebody can say whether it was right to
    refused: list[Claim] = []
    removed: dict[str, int]
    second_check: str
    disagreements: list[str]
    notes: list[str]
    # How the investigation ended, when there was one. It can end without a single step.
    investigation: str | None
    steps: list[Done]
    calls: int
    micros: int
    milliseconds: int

    @property
    def good(self) -> bool:
        return bool(self.marks) and all(value != (name in BAD) for name, value in self.marks.items())


def _flat(text: str) -> str:
    """The same for letters that look the same, such as an accent that is stored as a letter of its own."""
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def holds(text: str, words: str) -> bool:
    """`30 days` does not stand in `130 days`, and `4 metres` does not stand in `0.4 metres`."""
    flat, wanted = _flat(text), _flat(words)
    return bool(re.search(rf"(?<![\w.,]){re.escape(wanted)}(?!\w|[.,]\d)", flat))


def stands_in(text: str, words: str) -> bool:
    """Whether a passage holds the words that the file gives for it. They can end in the middle of a word, but not in the
    middle of a number."""
    flat, wanted = _flat(text), _flat(words)
    before = r"(?<!\d)(?<!\d[.,])" if wanted[:1].isdigit() else ""
    after = r"(?!\d|[.,]\d)" if wanted[-1:].isdigit() else ""
    return bool(re.search(before + re.escape(wanted) + after, flat))


def belongs(document: str, version: str, right: Right) -> bool:
    """The same words in another document or another version are not the right evidence."""
    name = right.document.removesuffix("*")
    same = document.startswith(name) if right.document.endswith("*") else document == name
    return same and right.version in ("", version)


def _between(rights: list[Right], answer: Answer, known: Disagreement) -> bool:
    """Whether a disagreement is between two of the documents that the file expects."""
    one, other = (
        [
            r[:2]
            for r in rights
            if belongs(source.document, source.version, r) and stands_in(source.text, r.words)
        ]
        for source in (answer.sources[known.one.source], answer.sources[known.other.source])
    )
    return any(a != b for a in one for b in other)


def marks(question: Question, answer: Answer) -> dict[str, bool]:
    """Only the marks that the file says something about. A sentence of a document that took the place of a removed one
    counts only where a reader could be misled, and in a mark of its own."""
    lines = [line for line in answer.lines if line.kind != "document"]
    said, shown = (" ".join(line.text for line in some) for some in (lines, answer.lines))
    quoted = {(answer.sources[q.source].document, answer.sources[q.source].version)
              for line in lines for q in line.quotes}  # fmt: skip
    proven = [any(belongs(*source, right) for source in quoted) for right in question.right]
    read = [answer.sources[q.source] for line in lines for q in line.quotes]
    exact = [
        any(belongs(s.document, s.version, r) and stands_in(s.text, r.words) for s in read)
        for r in question.right
    ]
    out = {}
    if question.expect == "not found":
        out["says that there is no answer"] = answer.state == "not in the documents"
    elif question.right:
        out["quotes the right document and version"] = any(proven)
        out["quotes from the passage with the right words"] = any(exact)
    if question.kind == "dated" and question.right:
        out["uses the right version for the day"] = any(proven)
    if question.facts:
        for name, text in (("holds every fact", said), (WITH_THE_DOCUMENT, shown)):
            out[name] = all(any(holds(text, words) for words in fact) for fact in question.facts)
    if question.expect == "disputed":
        known = any(
            d.state == "conflicting" and _between(question.right, answer, d) for d in answer.disagreements
        )
        out["shows both sides"] = known or (bool(exact) and all(exact))
    if question.outdated:
        out[BAD[0]] = any(
            holds(line.text, words) and line.standing in ("current", "unknown")
            for line in answer.lines
            for words in question.outdated
        )
    if question.hidden:
        everything = _as_sent(answer)
        out[BAD[1]] = any(_flat(words) in everything for words in question.hidden)
    return out


def _values(held: object) -> Iterator[str]:
    if isinstance(held, dict | list):
        for value in held.values() if isinstance(held, dict) else held:
            yield from _values(value)
    else:
        yield str(held)


def _as_sent(answer: Answer) -> str:
    """Everything that goes to the page, in small letters and on one line."""
    return _flat("\n".join(_values(answer.model_dump(mode="json"))))


def runs(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", _flat(text))
    return set(zip(*(words[n:] for n in range(RUN)), strict=False))


def repeats(answer: Answer, text: str, known: str) -> bool:
    """Whether anything that is sent to the page repeats this text, apart from what this person knows already."""
    return bool(runs(_as_sent(answer)) & (runs(text) - runs(known)))


def _whole(claim: Claim, answer: Answer) -> Claim:
    """The same sentence with its passages in full, as the judge reads them for the sentences that are shown."""
    texts = [(full_title(s), s.text) for s in answer.sources]
    found = (next((t for t in texts if t[0] == title and words in t[1]), (title, words)) for title, words in claim.sources)  # fmt: skip
    return Claim(claim.sentence, tuple(dict.fromkeys(found)))


def row(
    question: Question, path: Way, answer: Answer, calls: int, micros: int, refused: list[Claim] | None = None
) -> Row:
    sources = answer.sources
    lines = [line for line in answer.lines if line.kind == "written"]
    others = {kind: [line.text for line in answer.lines if line.kind == kind] for kind in ("sum", "document")}
    return Row(
        id=question.id,
        kind=question.kind,
        ask=question.ask,
        path=path,
        state=answer.state,
        why=answer.why,
        on=answer.on.isoformat(),
        claims=[
            Claim(
                line.text,
                # The whole passage, because a limit can stand in another line than the quote
                tuple(
                    dict.fromkeys(
                        (full_title(sources[q.source]), sources[q.source].text) for q in line.quotes
                    )
                ),
            )
            for line in lines
        ],
        quoted=[[sources[q.source].text[q.start : q.end] for q in line.quotes] for line in lines],
        limits=[[limit.text for limit in line.limits] for line in lines],
        sums=others["sum"],
        in_the_words_of_the_document=others["document"],
        left_open=answer.left_open,
        marks=marks(question, answer),
        refused=[_whole(c, answer) for c in dict.fromkeys(refused or [])],
        removed=answer.removed,
        second_check=answer.second_check,
        disagreements=[d.state for d in answer.disagreements],
        notes=answer.notes,
        investigation=answer.investigation,
        steps=answer.trail,
        calls=calls,
        micros=micros,
        milliseconds=answer.milliseconds,
    )


def _dollars(micros: float) -> float:
    return round(micros / 1_000_000, 6)


def summary(rows: list[Row]) -> dict:
    """The figures of one path."""
    if not rows:
        return {}
    yes, asked = Counter(), Counter()
    for r in rows:
        asked.update(r.marks.keys())
        yes.update(name for name, value in r.marks.items() if value)
    steps = [len(r.steps) for r in rows if r.investigation]
    there = [r for r in rows if "quotes the right document and version" in r.marks]
    return {
        "questions": len(rows),
        "states": dict(Counter(r.state for r in rows)),
        **{name: f"{yes[name]} of {n}" for name, n in asked.items()},
        "says so although the file has an answer": f"{sum(r.state == 'not in the documents' for r in there)} of {len(there)}",
        "sentences shown": sum(len(r.claims) for r in rows),
        "sums shown": sum(len(r.sums) for r in rows),
        "shown in the words of the document": sum(len(r.in_the_words_of_the_document) for r in rows),
        "sums left out": sum(r.removed.get(SUM_REFUSED, 0) for r in rows),
        "sentences removed": dict(
            Counter(
                why for r in rows for why, n in r.removed.items() for _ in range(n) if why != SUM_REFUSED
            ).most_common()
        ),
        "questions with an investigation": len(steps),
        "steps in one investigation, most and mean": [max(steps), round(mean(steps), 1)] if steps else [0, 0],
        "paid calls": sum(r.calls for r in rows),
        "cost in dollars, all": _dollars(sum(r.micros for r in rows)),
        "cost in dollars of one question, mean and most": [
            _dollars(mean(r.micros for r in rows)),
            _dollars(max(r.micros for r in rows)),
        ],
        "seconds, median and most": [
            round(median(r.milliseconds for r in rows) / 1000, 1),
            round(max(r.milliseconds for r in rows) / 1000, 1),
        ],
    }


def compare(rows: list[Row]) -> dict:
    """Which questions an investigation made better or worse, and which ones the rule for starting one missed."""
    simple = {r.id: r for r in rows if r.path == "simple"}
    pairs = [(simple[r.id], r) for r in rows if r.path == "investigator" and r.id in simple]
    return {
        "right only with the investigator": [b.id for a, b in pairs if b.good and not a.good],
        "right only on the simple path": [b.id for a, b in pairs if a.good and not b.good],
        "not right on the simple path, and no investigation": [
            b.id for a, b in pairs if not a.good and not b.investigation
        ],
        "right on the simple path, and still an investigation": [
            b.id for a, b in pairs if a.good and b.investigation
        ],
    }
