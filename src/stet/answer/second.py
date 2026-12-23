"""A second check, for what the plain rules cannot see: a conclusion that does not follow, or another subject.

It gets only the sentences that passed the rules, and it can only remove. It cannot add a sentence, change one, or
bring one back. There are two: an open model on our own server, which is free, and one more call to the paid model.
The local one reads the meaning better than most of the soft rules, so it takes their place (`rules`). The hard rules
always count. STET_SECOND_CHECK chooses one or none.
"""

import json
import pkgutil
from importlib.resources import files
from typing import Literal, NamedTuple, Protocol

from stet.answer.check import HARD
from stet.answer.draft import Part
from stet.answer.gateway import Bounds, Writer
from stet.models.local import Entailment

INSTRUCTIONS = files("stet.answer").joinpath("second.txt").read_text("utf-8")
BOUNDS = Bounds(tokens=1_000, seconds=5.0)
# The longest prompt for the paid check, in bytes. It decides `PaidCheck.leave`.
LONGEST = 10_000
Problem = Literal["none", "something is added", "a condition is missing", "other subject", "wrong conclusion"]
REASONS: dict[Problem, str] = {
    "something is added": "a second check found something that was added",
    "a condition is missing": "a second check found a missing condition",
    "other subject": "a second check found another subject",
    "wrong conclusion": "a second check found a wrong conclusion",
}
NOT_CONFIRMED = "a second check did not confirm it"


class Claim(NamedTuple):
    sentence: str
    # The title of each document and the whole sentence that was quoted from it, with the two before it
    sources: tuple[tuple[str, str], ...]
    # The same as in `Kept`
    rests_on: str = ""
    doubt: bool = False


class Judgement(NamedTuple):
    keep: bool
    reason: str = ""


class Judged(NamedTuple):
    # One for each claim, in the same order. None means that the check did not run.
    judgements: list[Judgement] | None
    micros: int


class SecondCheck(Protocol):
    name: str
    # The rules that still count beside this checker. None means all of them.
    rules: frozenset[str] | None
    # The most that one check can cost, in millionths of a dollar. It is kept back before the answer is written.
    leave: int

    def judge(self, claims: list[Claim], question_id: int) -> Judged: ...


class Verdict(Part):
    sentence: int
    problem: Problem


class Verdicts(Part):
    verdicts: list[Verdict]


def prompt(claims: list[Claim]) -> str:
    sentences = [
        {
            "number": n,
            "sentence": claim.sentence,
            "sources": [{"document": title, "text": text} for title, text in claim.sources],
        }
        for n, claim in enumerate(claims, 1)
    ]
    return json.dumps({"sentences": sentences}, ensure_ascii=False)


class PaidCheck:
    """One call for all sentences of an answer, under the same limits as every other call."""

    rules: frozenset[str] | None = None
    # tests/test_investigate.py works it out from the real prices
    leave = 1_900

    def __init__(self, writer: Writer) -> None:
        self._writer, self.name = writer, writer.name

    def judge(self, claims: list[Claim], question_id: int) -> Judged:
        if not claims:
            return Judged([], 0)
        text = prompt(claims)
        if len(text.encode()) > LONGEST:
            return Judged(None, 0)
        reply = self._writer.write(question_id, INSTRUCTIONS, text, Verdicts, BOUNDS)
        if not reply.draft:
            return Judged(None, reply.micros)
        said: dict[int, set[Problem]] = {}
        for verdict in reply.draft.verdicts:
            said.setdefault(verdict.sentence, set()).add(verdict.problem)
        return Judged([self._judgement(said.get(n, set())) for n in range(1, len(claims) + 1)], reply.micros)

    @staticmethod
    def _judgement(problems: set[Problem]) -> Judgement:
        """Kept only when every verdict about it says so. No verdict is not a yes."""
        if problems == {"none"}:
            return Judgement(True)
        return Judgement(False, next((REASONS[p] for p in REASONS if p in problems), NOT_CONFIRMED))


class Meaning(Protocol):
    name: str

    def proves(self, pairs: list[tuple[str, str]]) -> list[float]: ...


class LocalCheck:
    """An open model on our own server. No text leaves it and no answer costs more."""

    rules: frozenset[str] | None = HARD
    # The highest limit that kept nine of ten right sentences in each set that was used for tuning
    LIMIT = 0.8
    # From here up to the limit it is more likely than not, and the other way round decides
    UNSURE = 0.5
    leave = 0

    def __init__(self, model: Meaning) -> None:
        self._model, self.name = model, f"{model.name} {self.LIMIT}"

    def judge(self, claims: list[Claim], question_id: int) -> Judged:
        if not claims:
            return Judged([], 0)
        titles = [[title.replace(" > ", ", ") for title, _ in c.sources] for c in claims]
        pairs = [
            (" ".join(f"{t}. {text}" for t, (_, text) in zip(names, c.sources, strict=True)), c.sentence)
            for names, c in zip(titles, claims, strict=True)
        ]
        sure = self._model.proves(pairs)
        said = [Judgement(True) if s >= self.LIMIT else Judgement(False, NOT_CONFIRMED) for s in sure]
        # "Drivers must stop" follows from "Drivers must stop if it is wet" for this model, but not the other way round.
        # So where a rule misses the condition, the sentence has to prove the source too. The same decides when the
        # model is not sure: a sentence that says the same in other words follows in both directions.
        again = [n for n, s in enumerate(sure) if (claims[n].doubt if said[n].keep else s >= self.UNSURE)]
        if again:
            back = [
                (f"{'. '.join(dict.fromkeys(titles[n]))}. {claims[n].sentence}", claims[n].rests_on)
                for n in again
            ]
            for n, s in zip(again, self._model.proves(back), strict=True):
                if s >= self.LIMIT:
                    said[n] = Judgement(True)
                elif said[n].keep:
                    said[n] = Judgement(False, "a condition in the quote is missing")
        return Judged(said, 0)


def checker(name: str) -> SecondCheck:
    """For a measurement: "local", or any other class that fits, as "package.module:Class"."""
    if name == "local":
        return LocalCheck(Entailment())
    return pkgutil.resolve_name(name)()
