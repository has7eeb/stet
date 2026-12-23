import pytest

from stet.search.merge import merge


def test_a_passage_found_by_both_searches_comes_first():
    assert merge([[1, 2, 3], [4, 2, 5]])[0] == 2


def test_scores_follow_the_published_formula():
    order = merge([[10, 20], [20]], k=60)
    # 20 scores 1/62 + 1/61, and 10 scores 1/61
    assert order == [20, 10]


def test_ties_keep_the_order_of_the_first_list():
    assert merge([[1], [2]]) == [1, 2]


def test_a_passage_repeated_in_one_list_counts_once():
    assert merge([[1, 2, 2, 2], [1]]) == [1, 2]


@pytest.mark.parametrize("lists", [[], [[]], [[], []]])
def test_nothing_in_gives_nothing_out(lists):
    assert merge(lists) == []
