"""What counts as a planted disagreement that was found."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import measure_findings as script
from stet.evaluate.questions import Pair, Right

ONE, OTHER = (1, 0, 40), (2, 0, 40)


def test_a_disagreement_about_another_amount_is_not_the_planted_one(monkeypatch):
    """Found by review: two sentences can each hold a price and a number of days."""
    monkeypatch.setattr(script, "sentence_places", lambda _, right: {ONE if right.document == "a" else OTHER})
    pair = Pair(id="P", label="real conflict", measure="money", about="", a=Right("a", "", "£5"), b=Right("b", "", "£6"), why="")  # fmt: skip

    def found(kind):
        told = script.Reported("real conflict", "", kind, ONE, OTHER, "bids", True)
        out = script.measure(None, [pair], [told], show=False)
        return [out[k] for k in ("found", "found_and_shown", "warnings_between_listed_sentences_and_right")]

    assert found("money") == ["1 of 1 (100%)"] * 3
    assert found("duration")[:2] == ["0 of 1 (0%)"] * 2
