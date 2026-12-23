"""A second check, for what the plain rules cannot see: a conclusion that does not follow, or another subject.

It gets only the sentences that passed the rules, and it can only remove. It cannot add a sentence, change one, or
bring one back. It is off until it has been measured (STET_SECOND_CHECK). Any checker that fits `SecondCheck` can
take the place, whether it runs on this computer or is paid for.
"""

import json
from importlib.resources import files
from typing import Literal, NamedTuple, Protocol

from stet.answer.draft import Part
from stet.answer.gateway import Bounds, Writer

INSTRUCTIONS = files("stet.answer").joinpath("second.txt").read_text("utf-8")
BOUNDS = Bounds(tokens=1_000, seconds=5.0)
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
    # The title of each document and the whole sentence that was quoted from it
    sources: tuple[tuple[str, str], ...]


class Judgement(NamedTuple):
    keep: bool
    reason: str = ""


class Judged(NamedTuple):
    # One for each claim, in the same order. None means that the check did not run.
    judgements: list[Judgement] | None
    micros: int


class SecondCheck(Protocol):
    name: str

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

    def __init__(self, writer: Writer) -> None:
        self._writer, self.name = writer, writer.name

    def judge(self, claims: list[Claim], question_id: int) -> Judged:
        if not claims:
            return Judged([], 0)
        reply = self._writer.write(question_id, INSTRUCTIONS, prompt(claims), Verdicts, BOUNDS)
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
