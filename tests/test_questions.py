import pytest

from stet.evaluate.questions import QuestionError, parse_right, resolve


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
