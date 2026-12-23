"""What every reader produces, whatever kind of file it read."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Block(Strict):
    """One paragraph, list item, table row or message, in the words of the document."""

    heading: str = ""
    text: str = Field(min_length=1)
    page: int | None = None


class Version(Strict):
    label: str = "Version 1"
    published_on: date | None = None
    file_changed_on: date | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    # What the publisher or the history of the page says about it, and where that was read, in words for the reader
    publisher_status: Literal["current", "out of date", "draft"] | None = None
    publisher_note: str | None = None
    blocks: list[Block] = Field(min_length=1)


class Document(Strict):
    key: str = Field(min_length=1)
    title: str = Field(min_length=1)
    source: str = Field(min_length=1)
    # Required, with no default. A document whose readers are unknown must not be loaded.
    access_group: str = Field(min_length=1)
    owner: str | None = None
    url: str | None = None
    licence: str | None = None
    synthetic: bool = False
    versions: list[Version] = Field(min_length=1)


class Passage(Strict):
    heading: str
    body: str = Field(min_length=1)
    page: int | None = None
