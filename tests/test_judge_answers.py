"""Marking saved answers with a pretend judge: what is paid, what is kept, and how it goes on after a stop."""

import json
import sys
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import judge_answers as script
from stet.answer.second import Claim
from stet.evaluate import judge
from stet.evaluate.answers import Row
from stet.evaluate.judge import aside, fetch
from test_judge import Service, clean, said  # noqa: F401


def claim(number: int) -> Claim:
    return Claim(f"Leave starts on day {number}.", (("Leave policy", f"Leave starts on day {number}."),))


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(script, "FOLDER", tmp_path)
    monkeypatch.setattr(script, "fetch", partial(fetch, sleep=lambda _: None))
    return tmp_path


def answers(folder, refused={}, **more) -> Path:  # noqa: B006
    """A file as scripts/measure_answers.py writes it."""
    rows = [
        Row(id="A", kind="k", path=path, state="answered", why=None, on="2026-12-22", claims=[claim(1)],
            marks={"holds every fact": True}, removed={}, second_check="done", disagreements=[], notes=[],
            investigation=None, steps=[], calls=1, micros=1, milliseconds=1, refused=refused.get(path, [])
            ).model_dump(mode="json")
        for path in ("simple", "investigator")
    ]  # fmt: skip
    file = folder / "answers.json"
    file.write_text(json.dumps({"answers": rows, **more}), "utf-8")
    return file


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
    file = answers(tmp_path)
    assert script.sentences(script.read(file)) == {"simple": [claim(1)], "investigator": [claim(1)]}


@pytest.fixture
def paid(clean, folder, owner_url, app_url, monkeypatch):  # noqa: F811
    login = SimpleNamespace(owner_url=SecretStr(owner_url), app_url=SecretStr(app_url))
    monkeypatch.setattr(script, "settings", lambda: login)
    monkeypatch.setattr(script, "destination", lambda args: (Path(args[1]), "abc1234") if args else None)
    events, known = [], script.fetch

    def use(service, allowed=True):
        monkeypatch.setattr(script, "with_key", lambda: service)
        no = lambda *_: pytest.fail("new money was asked for")  # noqa: E731
        monkeypatch.setattr(script, "service", (lambda *_: service) if allowed else no)
        monkeypatch.setattr(script, "alone", lambda *_: events.append("alone"))
        monkeypatch.setattr(script, "fetch", lambda *a: events.append("fetch") or known(*a))
        service.events = events
        return service

    return use


def test_the_whole_program_pays_marks_and_saves_a_report(paid, folder):
    paid(Service(said("partly")))
    script.main([str(answers(folder)), "--spend", "0.1", "--save", str(folder / "marks-out.json")])
    out = json.loads((folder / "marks-out.json").read_text("utf-8"))
    assert out["paths"]["simple"]["fully supported"] == "0 of 1"
    assert out["each sentence"]["investigator"][0]["support"] == "partly"


def test_marks_that_are_paid_for_are_fetched_without_new_money(paid, folder, pool, clean):  # noqa: F811
    """Found by review: when the last money was set aside for a batch, its marks could not be fetched any more."""

    class Stops(Service):
        def retrieve(self, batch):
            raise KeyboardInterrupt

    first = Stops(said("full"))
    with pytest.raises(KeyboardInterrupt):
        run(first, pool, clean, [claim(1)])
    second = paid(Service(said("full")), allowed=False)
    second.sent = first.sent
    script.main([str(answers(folder)), "--save", str(folder / "marks-out.json")])
    assert "full" in (folder / "marks-out.json").read_text("utf-8")
    # Two programs that fetch the same batch could give its marks to other sentences
    assert second.events == ["alone", "fetch"]


def test_a_batch_is_not_sent_again_when_nobody_knows_whether_it_was_sent(clean, pool, folder):  # noqa: F811
    class Breaks(Service):
        def create(self, requests):
            raise ConnectionError

    with pytest.raises(ConnectionError):
        run(Breaks(), pool, clean, [claim(1)])
    with pytest.raises(SystemExit, match="may have been sent"):
        run(Service(said("full")), pool, clean, [claim(1)])


def test_a_batch_belongs_to_the_database_that_set_the_money_aside(clean, folder):  # noqa: F811
    assert clean.info.dbname in script.batch_of(clean).name


def test_answers_of_a_run_that_did_not_end_are_not_marked(folder):
    file = answers(folder, **{"stopped early": "The model could not be used."})
    with pytest.raises(SystemExit, match="did not end"):
        script.read(file)


def test_the_request_asks_for_the_normal_price(clean, pool, tmp_path):  # noqa: F811
    service = Service()
    judge.send(service, pool, [[claim(1)]], 1.0, tmp_path / "batch.json")
    assert service.sent[0]["params"]["inference_geo"] == "global"


def test_removed_sentences_are_marked_as_well_and_a_question_needs_every_sentence(paid, folder):
    """A sentence that the check removed and the judge calls right shows a check that is too strict."""
    paid(Service(said("full", "partly", "full")))
    file = answers(folder, {"simple": [claim(2)], "investigator": [claim(3)]})
    script.main([str(file), "--spend", "0.1", "--save", str(folder / "marks-out.json")])
    out = json.loads((folder / "marks-out.json").read_text("utf-8"))
    assert set(out["paths"]) == {"simple", "investigator", "simple, removed by the second check", "investigator, removed by the second check"}  # fmt: skip
    assert out["right answers with every sentence fully supported"] == {
        "simple": "1 of 1", "investigator": "1 of 1", "only simple": [], "only investigator": []}  # fmt: skip


def test_an_answer_with_one_weak_sentence_is_not_right(folder):
    rows = script.read(answers(folder))
    marks = {script.name(claim(1)): {"support": "partly", "why": ""}}
    assert script.right(rows, marks)["simple"] == "0 of 1"


def test_the_judge_is_compared_with_the_readers_who_marked_the_same_sentences(paid, folder):
    """Nobody had tested the judge, and it decides whether a target is reached."""
    told = {"sources": {"a": ["Title", "Text one."]}, "claims": [
        {"id": str(n), "mark": m, "sentence": f"Sentence {n}.", "quotes": [["a", "Text"], ["a", "one"]]}
        for n, m in enumerate(("full", "partly", "full"))]}  # fmt: skip
    second = {"written": [{"sentence": f"Sentence {n}.", "mark": "full"} for n in range(3)]}
    (folder / "written.json").write_text(json.dumps(told), "utf-8")
    (folder / "marks-second-reader.json").write_text(json.dumps(second), "utf-8")
    paid(Service(said("full", "partly", "partly")))
    script.main([str(folder / "written.json"), "--spend", "0.1", "--save", str(folder / "marks-out.json")])
    out = json.loads((folder / "marks-out.json").read_text("utf-8"))
    assert out["the judge and the readers"] == {
        "first reader": {"the same": "2 of 3", "full, judge full": 1, "full, judge partly": 1, "partly, judge partly": 1},
        "second reader": {"the same": "1 of 3", "full, judge full": 1, "full, judge partly": 2},
    }  # fmt: skip
    assert out["each sentence"]["written"][0]["support"] == "full"


def test_a_sentence_that_is_too_long_is_kept_without_a_mark(clean, pool, folder):  # noqa: F811
    """Found by review: a batch without requests was sent for it."""
    long = Claim("Leave.", (("Leave policy", "x" * 20_000),))
    service = Service()
    marks, why = run(service, pool, clean, [long])
    assert (marks[script.name(long)]["support"], service.sent, why) == (None, [], "")
    assert not list(folder.glob("*batch*"))


def test_a_question_without_an_answer_in_the_file_is_not_called_right(folder):
    """Found by review: a true sentence from the right passage can still answer another question."""
    file = answers(folder)
    rows = script.read(file)
    marks = {script.name(claim(1)): {"support": "full", "why": ""}}
    assert script.right(rows, marks)["simple"] == "1 of 1"
    for r in rows:
        r.marks = {"quotes from the passage with the right words": True}
    assert script.right(rows, marks)["simple"] == "0 of 0"


def test_a_part_of_the_sealed_marks_is_not_shown(paid, folder, capsys, monkeypatch):
    paid(Service())
    monkeypatch.setattr(script, "mark", lambda *a: (a[-1], "There is no room for more today."))
    out = folder / "marks-out.json"
    script.main([str(answers(folder)), "--spend", "0.1", "--sealed", "--save", str(out)])
    assert not out.exists() and "supported" not in capsys.readouterr().out


def test_two_readers_must_have_marked_different_sentences(folder):
    told = {"sources": {}, "claims": []}
    second = {"written": [{"sentence": "Same.", "mark": m} for m in ("full", "none")]}
    (folder / "written.json").write_text(json.dumps(told), "utf-8")
    (folder / "marks-second-reader.json").write_text(json.dumps(second), "utf-8")
    with pytest.raises(SystemExit, match="twice"):
        script.read_marked(folder / "written.json")
