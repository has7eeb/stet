"""Every planted fact must really be in the built documents, word for word."""

import re
from pathlib import Path

import pytest
import yaml

from stet.evaluate.questions import parse_right, read_questions
from stet.ingest.folder import read_folder

ROOT = Path(__file__).resolve().parents[1]
KEY = yaml.safe_load((ROOT / "data/halvenstow/answer-key.yaml").read_text("utf-8"))
KINDS = {"conflict", "old copy", "replaced", "scope", "coming", "changed", "agree", "not proof"}


def flat(text):
    return " ".join(text.split())


@pytest.fixture(scope="session")
def documents():
    built = ROOT / "cache/halvenstow"
    if not (built / "bids/index.yaml").exists():
        pytest.skip("run scripts/build_halvenstow.py first")
    out = {}
    for workspace in ("bids", "hr"):
        for d in [*read_folder(built / workspace), *read_public(workspace)]:
            for v in d.versions:
                out[workspace, d.key, v.label] = flat(" ".join(f"{b.heading} {b.text}" for b in v.blocks))
    return out


def read_public(workspace):
    from stet.ingest.__main__ import read

    return read(ROOT / f"data/public/{workspace}.jsonl.gz")


def test_the_key_is_well_formed():
    assert len({k["id"] for k in KEY}) == len(KEY) == 40
    assert {k["kind"] for k in KEY} <= KINDS


@pytest.mark.parametrize("fact", KEY, ids=lambda f: f["id"])
def test_every_quote_is_in_its_document(documents, fact):
    for quote in fact["quotes"]:
        document, version, words = parse_right(quote)
        pattern = re.escape(document).replace(r"\*", ".*")
        texts = [
            text
            for (workspace, key, label), text in documents.items()
            if workspace == fact.get("workspace", "bids")
            and re.fullmatch(pattern, key)
            and version in ("", label)
        ]
        assert any(flat(words) in text for text in texts), quote


def test_no_question_appears_in_both_sets():
    practice, final = (read_questions(ROOT / f"data/questions/{n}.yaml") for n in ("practice", "final"))
    assert len(practice) == len(final) == 40
    assert not {q.ask.lower() for q in practice} & {q.ask.lower() for q in final}
