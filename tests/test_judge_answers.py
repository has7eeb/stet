"""Marking saved answers with a pretend judge: what is paid, what is kept, and how it goes on after a stop."""

import json
import sys
from functools import partial
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import judge_answers as script
from stet.answer.second import Claim
from stet.evaluate.judge import aside, fetch
from test_judge import Service, clean, said  # noqa: F401


def claim(number: int) -> Claim:
    return Claim(f"Leave starts on day {number}.", (("Leave policy", f"Leave starts on day {number}."),))


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(script, "FOLDER", tmp_path)
    monkeypatch.setattr(script, "fetch", partial(fetch, sleep=lambda _: None))
    return tmp_path


def run(service, pool, owner, claims, dollars=1.0, marks=None):
    return script.mark(service, pool, owner, claims, dollars, marks if marks is not None else {})


def test_each_sentence_is_paid_for_once_and_the_marks_are_saved(clean, pool, folder):  # noqa: F811
    service = Service(said("full", "partly"))
    marks, why = run(service, pool, clean, [claim(1), claim(2), claim(1)])
    assert [marks[script.name(claim(n))]["support"] for n in (1, 2)] == ["full", "partly"]
    assert (why, len(service.sent)) == ("", 1)
    again = Service()
    assert (
        run(again, pool, clean, [claim(1), claim(2)], marks=script.saved()) == (marks, "") and not again.sent
    )


def test_it_sends_only_what_the_amount_allows_and_goes_on_later(clean, pool, folder):  # noqa: F811
    three = [claim(1), claim(2), claim(3)]
    first = Service(said("full", "full", "full"))
    marks, why = run(first, pool, clean, [*three, claim(4)], dollars=(aside(three) + 1) / 1_000_000)
    assert len(marks) == 3 and "amount" in why
    marks, why = run(Service(said("none")), pool, clean, [*three, claim(4)], marks=script.saved())
    assert marks[script.name(claim(4))]["support"] == "none" and not why


def test_the_limit_of_the_day_holds(clean, pool, folder):  # noqa: F811
    before = clean.execute("SELECT day_micros FROM stet.limits").fetchone()
    clean.execute("UPDATE stet.limits SET day_micros = 1000")
    try:
        service = Service()
        marks, why = run(service, pool, clean, [claim(1)])
        assert not marks and not service.sent and "today" in why
    finally:
        clean.execute("UPDATE stet.limits SET day_micros = %s", before)


def test_a_batch_that_was_sent_before_a_stop_is_fetched_and_not_sent_again(clean, pool, folder):  # noqa: F811
    class Stops(Service):
        def retrieve(self, batch):
            raise KeyboardInterrupt

    first = Stops(said("full"))
    with pytest.raises(KeyboardInterrupt):
        run(first, pool, clean, [claim(1)])
    second = Service(said("full"))
    second.sent = first.sent
    second.create = None
    marks, _ = run(second, pool, clean, [claim(1)], marks=script.saved())
    assert marks[script.name(claim(1))]["support"] == "full"
    assert not list(folder.glob("*batch*"))


def test_a_sentence_without_a_usable_mark_is_counted_apart_and_not_asked_again(clean, pool, folder):  # noqa: F811
    marks, _ = run(Service(said("full", stop="max_tokens")), pool, clean, [claim(1)])
    assert marks[script.name(claim(1))]["support"] is None
    of = script.report({"simple": [claim(1)]}, marks)
    assert of["simple"] == {"sentences": 1, "full": 0, "partly": 0, "none": 0, "no mark": 1, "fully supported": "0 of 1"}  # fmt: skip


def test_the_file_of_answers_gives_the_sentences_of_each_path(tmp_path):
    file = tmp_path / "answers.json"
    rows = [{"path": p, "claims": [claim(1)._asdict()]} for p in ("simple", "investigator")]
    file.write_text(json.dumps({"answers": rows}), "utf-8")
    assert script.sentences(file) == {"simple": [claim(1)], "investigator": [claim(1)]}
