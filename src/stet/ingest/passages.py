"""Groups blocks into passages: large enough to make sense alone, small enough to search precisely."""

import re

from stet.ingest.model import Block, Passage

SENTENCE_END = re.compile(r"(?<=[.!?;:])\s+")


def _size(text: str) -> int:
    return len(text.split())


def _split_long(text: str, limit: int) -> list[str]:
    """Cut an over-long block at sentence ends, or between words if a single sentence is too long."""
    parts: list[str] = []
    current: list[str] = []
    for sentence in SENTENCE_END.split(text):
        words = sentence.split()
        if current and len(current) + len(words) > limit:
            parts.append(" ".join(current))
            current = []
        current += words
        while len(current) > limit:
            parts.append(" ".join(current[:limit]))
            current = current[limit:]
    return [*parts, " ".join(current)] if current else parts


def make_passages(blocks: list[Block], target: int = 160, limit: int = 240) -> list[Passage]:
    """Join neighbouring blocks under the same heading until about `target` words, never above `limit`."""
    passages: list[Passage] = []
    room = 0
    for block in blocks:
        for piece in _split_long(block.text, limit) if _size(block.text) > limit else [block.text]:
            last = passages[-1] if passages else None
            if last and last.heading == block.heading and last.page == block.page and _size(piece) <= room:
                last.body += "\n" + piece
            else:
                passages.append(Passage(heading=block.heading, body=piece, page=block.page))
                room = target
            room -= _size(piece)
    return passages
