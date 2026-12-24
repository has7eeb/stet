"""The shape the model must reply in. It is a draft: nothing in it is shown before `check` has approved it."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from stet.answer.sums import Do


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Quote(Part):
    passage: int
    words: str


class Figure(Part):
    # As it stands in the words, such as "£43.00"
    figure: str
    # 0 is the question
    passage: int
    words: str


class Sum(Part):
    do: Do
    first: Figure
    second: Figure


class Statement(Part):
    text: str
    quotes: list[Quote]
    # Code works it out. The model has no place for a result.
    sum: Sum | None = None


class Draft(Part):
    # How much of the question the passages answer. The page has its own fixed sentence for each value.
    covers: Literal["all", "part", "none"]
    # The words of the question that stay open. They are shown only when they stand in the question.
    left_open: str = ""
    statements: list[Statement]

    @model_validator(mode="after")
    def _can_be_used(self) -> "Draft":
        if (self.covers == "none") == bool(self.statements):
            raise ValueError("What it covers does not fit the number of statements")
        if not all(s.text.strip() for s in self.statements):
            raise ValueError("A statement is empty")
        words = [t for s in self.statements for t in (s.text, *(q.words for q in s.quotes))]
        words += [
            t
            for s in self.statements
            if s.sum
            for f in (s.sum.first, s.sum.second)
            for t in (f.figure, f.words)
        ]
        if any("\x00" in t for t in (self.left_open, *words)):
            raise ValueError("The database cannot store a zero character")
        return self
