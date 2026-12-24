import pytest

from stet.evaluate.questions import QuestionError, parse_right, read_claims, read_pairs, resolve


def test_a_right_passage_is_found_by_document_version_and_words(world):
    assert resolve(world, "bids", parse_right("doc-1 | v1 | open  words")) == {1}


def test_a_star_matches_the_start_of_a_document_name(world):
    assert resolve(world, "bids", parse_right("doc-* | | words")) == {1, 2}


@pytest.mark.parametrize(
    "text", ["doc-1 | v2 | open words", "doc-1 | | words that are not there", "doc-9 | | open words"]
)
def test_a_question_whose_answer_is_not_in_the_documents_is_an_error(world, text):
    with pytest.raises(QuestionError):
        resolve(world, "bids", parse_right(text))


def test_a_document_in_another_workspace_does_not_count(world):
    with pytest.raises(QuestionError):
        resolve(world, "bids", parse_right("doc-4 | | hr words"))


def test_words_that_are_only_in_a_heading_are_not_proof(world):
    """A quote is checked against the text of a passage, so the answer key must be too."""
    world.execute("UPDATE stet.passages SET context = 'Title > Late payment' WHERE id = 1")
    with pytest.raises(QuestionError):
        resolve(world, "bids", parse_right("doc-1 | | Late payment"))


def test_an_empty_answer_is_refused():
    with pytest.raises(QuestionError, match="no words"):
        parse_right("doc-1 | v1 | ")


@pytest.mark.parametrize(
    ("read", "item"),
    [
        (read_claims, "- {id: A, from: d | | words, claim: Words., supported: true, fault: none}\n"),
        (
            read_pairs,
            "- {id: A, label: replaced, measure: money, about: x, a: d | | w, b: e | | w, why: x}\n",
        ),
    ],
)
def test_an_id_that_is_used_twice_is_an_error(tmp_path, read, item):
    """Found by review: the second one took the place of the first."""
    file = tmp_path / "cases.yaml"
    file.write_text(item, "utf-8")
    assert len(read(file)) == 1
    file.write_text(item * 2, "utf-8")
    with pytest.raises(QuestionError, match="twice"):
        read(file)
