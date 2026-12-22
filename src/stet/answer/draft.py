"""The shape the model must reply in. It is a draft: nothing in it is shown before `check` has approved it."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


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
