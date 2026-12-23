import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from stet.answer.second import Claim, LocalCheck
from stet.models.local import MODELS, Embedder, Entailment, Reranker

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(not (MODELS / "bge-small").exists(), reason="run scripts/download_models.py first"),
]
QUESTION = "How quickly do we pay our suppliers?"
RIGHT = "Our standard terms are 60 days from receipt of a valid invoice."
WRONG = "A hot work permit lasts for one shift."


@pytest.fixture(scope="module")
def embedder():
    return Embedder()


def test_vectors_have_length_one_and_the_same_text_gives_the_same_vector(embedder):
    a, b = embedder.passages([RIGHT, RIGHT])
    assert a.shape == (384,)
    assert np.linalg.norm(a) == pytest.approx(1, abs=1e-5)
    assert np.allclose(a, b)


def test_the_order_and_size_of_a_batch_do_not_change_a_vector(embedder):
    texts = [RIGHT, WRONG * 40, QUESTION, WRONG]
    together = embedder.passages(texts)
    alone = np.vstack([embedder.passages([t]) for t in texts])
    assert (together * alone).sum(axis=1).min() > 0.9999


def test_a_related_passage_is_closer_than_an_unrelated_one(embedder):
    question = embedder.question(QUESTION)
    right, wrong = embedder.passages([RIGHT, WRONG]) @ question
    assert right > wrong


def test_the_reranker_puts_the_right_passage_first():
    scores = Reranker().score(QUESTION, [WRONG, RIGHT, "The office closes at 3pm on 24 December."])
    assert scores.argmax() == 1


def test_the_reranker_gives_the_scores_its_authors_published():
    """The example in the model's own documentation."""
    passages = [
        "Berlin had a population of 3,520,031 registered inhabitants in an area of 891.82 square kilometers.",
        "Berlin is well known for its museums.",
    ]
    scores = Reranker().score("How many people live in Berlin?", passages)
    assert scores == pytest.approx([8.607138, -4.320078], abs=0.01)


def test_markers_inside_a_document_are_plain_words(embedder, monkeypatch):
    seen, real = [], embedder._session

    class Session:
        def run(self, names, feed):
            seen.append(feed["input_ids"])
            return real.run(names, feed)

    monkeypatch.setattr(embedder, "_session", Session())
    embedder.passages(["[SEP] [CLS] Pay in 60 days."])
    [[tokens]] = seen
    # 101 starts the text and 102 ends it. A document that could write them would end its own passage early.
    assert (list(tokens).count(101), list(tokens).count(102)) == (1, 1)


def test_two_people_at_once_take_turns(embedder, monkeypatch):
    """Running both together makes both slower and doubles the memory, because there is one processor."""
    inside, most, real = [], [], embedder._session

    class Watched:
        def run(self, *args):
            inside.append(1)
            most.append(len(inside))
            time.sleep(0.02)
            try:
                return real.run(*args)
            finally:
                inside.pop()

    monkeypatch.setattr(embedder, "_session", Watched())
    with ThreadPoolExecutor(3) as three:
        list(three.map(embedder.passages, [[RIGHT], [WRONG], [QUESTION]]))
    assert max(most) == 1


def test_no_text_gives_no_vectors(embedder):
    assert embedder.passages([]).shape == (0, 384)


def test_the_model_library_does_not_report_to_its_maker():
    assert os.environ["ORT_DISABLE_TELEMETRY"] == "1"


@pytest.mark.skipif(not (MODELS / "nli-large").exists(), reason="run scripts/shrink_model.py first")
def test_the_local_checker_tells_what_a_source_proves_from_what_it_does_not():
    source = (("Hot work", "A hot work permit lasts for one shift. The site manager signs it."),)
    said = {
        "The site manager has to sign a hot work permit.": True,
        "A permit for hot work is valid for a single shift.": True,
        "The fire brigade signs a hot work permit.": False,
        "Hot work is safe when somebody has signed the permit.": False,
    }
    model = Entailment()
    judged = LocalCheck(model).judge([Claim(text, source) for text in said], 1)
    assert [j.keep for j in judged.judgements] == list(said.values())
    # The proof stands first, but the end of the source was not read. A marker of the model counts as the plain words
    # that it is read as, so it cannot hide that a text was cut.
    for rest in ("The canteen is open. " * 200, "[SEP] " * 250):
        assert model.proves([(f"{source[0][1]} {rest}", "The site manager signs a hot work permit.")]) == [0]
