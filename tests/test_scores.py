"""The scoring rules, with answers worked out by hand."""

import pytest

from stet.evaluate.scores import (
    changes,
    first_right,
    mean_reciprocal,
    percentile,
    right_version,
    share,
    spread,
)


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


def test_mean_reciprocal_rewards_a_high_place():
    # First place gives 1, second gives 1/2, and beyond the tenth or not found gives 0
    assert mean_reciprocal([1, 2, 11, None], within=10) == pytest.approx((1 + 0.5) / 4)


def test_changes_counts_what_a_step_fixed_and_what_it_broke():
    before, after = [None, 12, 3, 4, None], [2, 9, 3, 40, None]
    assert changes(before, after, within=10) == {"fixed": 2, "broke": 1}


def test_percentile_is_a_time_that_really_happened():
    assert percentile([10, 20, 30, 40], 0.5) == 20
    assert percentile(list(range(1, 101)), 0.95) == 95
    assert percentile([7], 0.95) == 7


def test_the_first_version_shown_of_the_right_document_must_be_the_right_one():
    right = {("policy", "v3")}
    assert right_version([("other", "v1"), ("policy", "v3"), ("policy", "v2")], right)
    assert not right_version([("policy", "v2"), ("policy", "v3")], right)
    # A document that was not found at all is a miss, not a question to leave out
    assert not right_version([("other", "v1")], right)
