"""The walk over shared names, on graphs small enough to check by hand."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from graph_experiment import shared, walk


def test_a_name_on_one_passage_or_on_all_of_them_connects_nothing():
    weights = shared([{"alone", "everywhere"}, {"everywhere"}])
    assert not weights.any()


def test_the_walk_reaches_a_passage_that_shares_a_rare_name_and_not_one_that_shares_none():
    weights = shared([{"atlas"}, {"atlas"}, {"other"}, {"other"}])
    reached = walk(weights, np.array([1, 0, 0, 0], dtype=np.float32))
    assert reached[0] > reached[1] > 0
    assert reached[2] == reached[3] == 0
