import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from stet.models.local import MODELS, Embedder, Reranker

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


def test_markers_inside_a_document_are_plain_words(embedder):
    plain, marked = embedder.passages(["Pay in 60 days.", "[SEP] [CLS] Pay in 60 days."])
    assert plain @ marked > 0.6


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
