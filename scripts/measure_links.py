"""How many of the links that a reader sees are found, and which others are made for the same documents.

    uv run python scripts/measure_links.py [--save docs/results/phase-3-links.json]
    uv run python scripts/measure_links.py --sample 40    links chosen at random, to judge by hand

The list was made by hand in 100 documents (data/halvenstow/links-key.yaml). It reads the links in the database, so
run `python -m stet.graph.build bids` first.
"""

import random
import sys
from collections import Counter

import psycopg
import yaml

from stet.evaluate.results import ROOT, destination, write
from stet.settings import settings

LINKS_SQL = """
SELECT k.kind, a.key, b.key, substr(p.body, k.starts_at + 1, k.ends_at - k.starts_at)
FROM stet.links k JOIN stet.documents a ON a.id = k.from_document JOIN stet.documents b ON b.id = k.to_document
JOIN stet.passages p ON p.id = k.passage_id ORDER BY k.id
"""


def matches(pattern: str, key: str) -> bool:
    return key.startswith(pattern[:-1]) if pattern.endswith("*") else key == pattern


def main(*args: str) -> None:
    path = destination(args)
    listed = yaml.safe_load((ROOT / "data/halvenstow/links-key.yaml").read_text("utf-8"))
    secret = settings().owner_url
    assert secret
    with psycopg.connect(secret.get_secret_value()) as owner:
        made = owner.execute(LINKS_SQL).fetchall()
    if args[:1] == ("--sample",):
        for kind, one, other, words in random.Random(1).sample([m for m in made if m[0] != "repeats"], int(args[1])):  # noqa: S311  # fmt: skip
            print(f"{one}\n  {kind}: {other}\n  {' '.join(words.split())[:300]}")
        return
    # Which side is "from" matters only for "replaces". For the rest a reader wants to get from one to the other.
    found, right_kind, missed = Counter(), Counter(), []
    for link in listed:
        ends = link["from"], link["to"]
        kinds = {k for k, a, b, _ in made if k != "repeats" and (
            (matches(ends[0], a) and matches(ends[1], b))
            or (link["kind"] != "replaces" and matches(ends[1], a) and matches(ends[0], b)))}  # fmt: skip
        found[link["how"]] += bool(kinds)
        right_kind[link["how"]] += link["kind"] in kinds
        if not kinds:
            missed.append(f"{link['how']}: {ends[0]} -> {ends[1]}")
    total = Counter(link["how"] for link in listed)
    write(
        {
            "links": dict(Counter(kind for kind, *_ in made)),
            "listed_by_hand": dict(total),
            "found": {how: found[how] for how in total},
            "found_with_the_right_kind": {how: right_kind[how] for how in total},
            "missed": missed,
        },
        path,
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
