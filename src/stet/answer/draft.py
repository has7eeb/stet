"""The shape the model must reply in. It is a draft: nothing in it is shown before `check` has approved it."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Quote(Part):
    passage: int
    words: str


class Statement(Part):
    text: str
    quotes: list[Quote]


class Draft(Part):
    # How much of the question the passages answer. The page has its own fixed sentence for each value.
    covers: Literal["all", "part", "none"]
    statements: list[Statement]

    @model_validator(mode="after")
    def _can_be_stored(self) -> "Draft":
        if any("\x00" in t for s in self.statements for t in (s.text, *(q.words for q in s.quotes))):
            raise ValueError("The database cannot store a zero character")
        return self
