"""The shape of one step. The model picks a tool from this list and nothing else. Code runs it."""

from typing import Annotated, Literal

from pydantic import Field

from stet.answer.draft import Part

Action = Literal["search", "open", "versions", "links", "disagreements", "facts", "finish"]


class Step(Part):
    # The numbers of passages that help to answer the question
    keep: Annotated[list[Annotated[int, Field(ge=0, le=10_000)]], Field(max_length=20)]
    action: Action
    # A label such as "D3" that an earlier result gave
    document: Annotated[str, Field(max_length=10, pattern=r"^[A-Za-z0-9]*$")]
    # The words to search for
    text: Annotated[str, Field(max_length=200, pattern=r"^[^\x00-\x1f\x7f]*$")]
    # Where to start reading in a document
    place: Annotated[int, Field(ge=0, le=100_000)]
