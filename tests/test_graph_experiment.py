"""The walk over shared names, on graphs small enough to check by hand."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from extract_graph import PART, names
from graph_experiment import shared, walk
from stet.answer.gateway import Reply


def test_a_name_on_one_passage_or_on_all_of_them_connects_nothing():
    weights = shared([{"alone", "everywhere"}, {"everywhere"}])
    assert not weights.any()


def test_the_walk_reaches_a_passage_that_shares_a_rare_name_and_not_one_that_shares_none():
    weights = shared([{"atlas"}, {"atlas"}, {"other"}, {"other"}])
    reached = walk(weights, np.array([1, 0, 0, 0], dtype=np.float32))
    assert reached[0] > reached[1] > 0
    assert reached[2] == reached[3] == 0


def test_a_name_that_the_model_made_up_is_dropped_and_a_failed_call_stops_the_run():
    class Fixed:
        name = "test"

        def __init__(self, *replies):
            self.replies = list(replies)

        def write(self, question_id, instructions, prompt, shape, bounds):
            said = self.replies.pop(0)
            return Reply(None, "limit") if said is None else Reply(shape(names=said))

    text = "Atlas Ltd signed. " + "x" * PART + " Harbour House"
    writer = Fixed(["Atlas Ltd", "Zenith"], ["Harbour House", "Atlas Ltd"])
    assert names(writer, 1, "Contract", text) == ["atlas ltd", "harbour house"]
    with pytest.raises(SystemExit, match="limit"):
        names(Fixed(["Atlas Ltd"], None), 1, "Contract", text)
