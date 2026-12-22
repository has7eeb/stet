"""The scoring rules, with answers worked out by hand."""

import pytest

from stet.evaluate.scores import first_right, share, spread


def test_position_of_the_first_right_passage():
    assert first_right([7, 3, 9], {9, 3}) == 2
    assert first_right([7, 3, 9], {1}) is None
    assert first_right([], {1}) is None


def test_share_found_within_the_first_places():
    # Four questions: right passage at 1, at 5, at 11, and never.
    positions = [1, 5, 11, None]
    assert share(positions, within=1) == 0.25
    assert share(positions, within=5) == 0.5
    assert share(positions, within=10) == 0.5
    assert share(positions, within=20) == 0.75


def test_no_questions_is_an_error_not_a_perfect_score():
    with pytest.raises(ValueError, match="no questions to score"):
        share([], within=10)


def test_spread_matches_the_published_wilson_example():
    # 8 right out of 10 at 95%: Wilson's interval is 0.490 to 0.943.
    low, high = spread(8, 10)
    assert (round(low, 3), round(high, 3)) == (0.490, 0.943)
