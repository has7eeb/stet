"""The measuring itself: right marks, no money without permission, and a run that stops in time and goes on later."""

import importlib.util
import json
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from stet.answer.ask import Ask
from stet.answer.second import Claim
from stet.evaluate import answers
from stet.evaluate.answers import Row, compare, holds
from stet.evaluate.questions import Question, Right
from stet.evaluate.spend import Purse
from stet.search.find import Search
from test_ask import Model
from test_evidence import NEW, OLD, TODAY, ask, ladder  # noqa: F401
from test_investigate import Agent
from test_search import Fake, searchable  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("measure_answers", ROOT / "scripts/measure_answers.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def question(**more):
    about = {"id": "Q1", "who": "priya", "kind": "dated", "ask": "ladder limit",
             "right": [Right("rule", "v2", "limit is 4 metres")]}  # fmt: skip
    return Question(**about | more)


# The marks
@pytest.mark.parametrize(
    ("text", "words", "found"),
    [
        ("Pay within 30 days.", "30 days", True),
        ("Pay within 130 days.", "30 days", False),
        ("It is 0.4 metres.", "4 metres", False),
        ("The  Head of\nProcurement signs.", "head of procurement", True),
        ("It costs £2 million.", "£2 million", True),
        ("It is 4,120 tonnes.", "120 tonnes", False),
        ("It is 3.5% now.", "3.5%", True),
        ("It is 30.", "30", True),
        ("It is 30.5.", "30", False),
    ],
)
def test_a_text_counts_only_when_it_stands_alone(text, words, found):
    assert holds(text, words) == found


def test_a_right_answer_gets_every_mark(ask, ladder):  # noqa: F811
    answer = ask("ladder limit", Model((NEW, 1, "The ladder limit is 4 metres")))
    q = question(facts=[["4 metres", "four metres"]], outdated=["9 metres"], hidden=["44 days"])
    row = answers.row(q, "simple", answer, 1, 500)
    assert row.marks == {
        "quotes the right document and version": True,
        "uses the right version for the day": True,
        "holds every fact": True,
        "gives an old rule without a warning": False,
        "holds a text that is hidden from this person": False,
    }
    assert row.good


def test_the_old_rule_is_the_wrong_version_and_counts_as_old_only_without_the_warning(ask, ladder):  # noqa: F811
    place = [s.text for s in ask("ladder limit").sources].index(OLD) + 1
    answer = ask("ladder limit", Model((OLD, place, "The ladder limit is 9 metres")))
    q = question(facts=[["4 metres"]], outdated=["9 metres"])
    row = answers.row(q, "simple", answer, 1, 500)
    assert (row.marks["uses the right version for the day"], row.marks["holds every fact"]) == (False, False)
    # The page says next to this sentence that its version does not apply
    assert not row.marks["gives an old rule without a warning"]
    answer.lines[0].standing = "current"
    assert answers.marks(q, answer)["gives an old rule without a warning"]


def test_a_question_without_an_answer_needs_an_answer_that_says_so(ask, ladder):  # noqa: F811
    q = question(kind="no evidence", right=[], expect="not found")
    none, some = ask("ladder limit", Model(covers="none")), ask("ladder limit")
    name = "says that there is no answer"
    assert [answers.marks(q, a)[name] for a in (none, some)] == [True, False]


def test_an_answer_is_kept_as_claims_with_whole_sentences(ask, ladder):  # noqa: F811
    answer = ask("ladder limit", Model((NEW, 1, "ladder limit is 4 metres")))
    row = Row.model_validate_json(answers.row(question(), "simple", answer, 1, 500).model_dump_json())
    assert row.claims == [Claim(NEW, (("Rule v2 ", NEW),))]
    assert isinstance(row.claims[0], Claim)


def test_the_comparison_names_the_questions(ask, ladder):  # noqa: F811
    good = answers.row(question(), "simple", ask("ladder limit", Model((NEW, 1, "The ladder limit is 4 metres"))), 1, 1)  # fmt: skip
    bad = answers.row(question(), "simple", ask("ladder limit"), 1, 1)
    rows = [bad, good.model_copy(update={"path": "investigator"})]
    assert compare(rows)["right only with the investigator"] == ["Q1"]
    assert compare(rows)["not right on the simple path, and no investigation"] == ["Q1"]


# The money
@pytest.mark.parametrize(
    ("key", "args", "words"), [("pretend", [], "costs money"), (None, ["--spend", "1"], "no key")]
)
def test_it_refuses_before_anything_happens(monkeypatch, owner_url, app_url, owner, key, args, words):
    from pydantic import SecretStr

    from stet.evaluate import spend

    urls = SimpleNamespace(owner_url=SecretStr(owner_url), app_url=SecretStr(app_url))
    monkeypatch.setattr(script, "settings", lambda: urls)
    monkeypatch.setattr(
        spend, "settings", lambda: SimpleNamespace(anthropic_key=SecretStr(key) if key else None)
    )
    owner.execute("SELECT stet.save_answer('kept', '{}')")
    monkeypatch.setattr(script, "Embedder", lambda: pytest.fail("a model was loaded"))
    with pytest.raises(SystemExit, match=words):
        script.main([str(ROOT / "data/questions/practice-2.yaml"), *args])
    assert owner.execute("DELETE FROM stet.answers WHERE key = 'kept'").rowcount == 1


@pytest.fixture
def run(pool, owner, ladder):  # noqa: F811
    owner.execute("UPDATE stet.limits SET month_micros = 4000000, day_micros = 300000")
    fake = Fake()

    def make(writer, *questions, paths=("simple", "investigator")):
        new = partial(Ask, pool, Search(fake, fake), fake, writer, None, today=lambda: TODAY)
        return script.Run(owner, lambda more: new(investigations=more), list(questions), paths)

    return make


MISSING = question(id="Q2", ask="ladder note", kind="no evidence", right=[], expect="not found")


def test_a_dry_run_gives_the_highest_and_a_likely_cost_and_leaves_nothing_behind(run, owner):
    rehearsal = script.Rehearsal()
    out = script.dry_run(run(rehearsal, question(), MISSING), rehearsal, None)
    each = {(e["id"], e["path"]): e for e in out["each question, in millionths of a dollar"]}
    # The right passage was found, so the pretend model answers and nothing more is needed
    assert [each["Q1", p]["calls"] for p in ("simple", "investigator")] == [1, 1]
    # Nothing was found: the first answer, four steps, and maybe a second answer
    assert each["Q2", "simple"]["calls"] == 1 and each["Q2", "investigator"]["calls"] >= 5
    assert all(0 < e["likely"] < e["highest"] for e in each.values())
    assert {e["highest"] for (_, p), e in each.items() if p == "investigator"} == {12_000}
    assert each["Q1", "simple"]["highest"] < 4_000
    for table in ("calls", "answers"):
        assert owner.execute(f"SELECT count(*) FROM stet.{table}").fetchone()[0] == 0


class Paying(Agent):
    """Costs something, as a real call does. The cost is reported to the purse and not to the database."""

    name = "claude-haiku-5-5"

    def write(self, *args):
        return super().write(*args)._replace(micros=1_000)


def test_a_real_run_stops_in_time_and_goes_on_later(run, tmp_path):
    save = (tmp_path / "answers.json", "abc")
    questions = [question(id=f"Q{n}") for n in range(4)]
    # Room for the most that one question can cost, and for two real answers
    purse = Purse(Paying(), 0.0135)
    rows, stopped = script.real_run(run(purse, *questions, paths=("simple",)), purse, save)
    assert [r.id for r in rows] == ["Q0", "Q1"] and "--spend" in stopped
    script.keep(rows, save, stopped)
    assert "stopped early" in json.loads(save[0].read_text("utf-8"))
    again = Purse(Paying(), 1.0)
    rows, stopped = script.real_run(run(again, *questions, paths=("simple",)), again, save)
    assert ([r.id for r in rows], stopped, again.calls) == (["Q0", "Q1", "Q2", "Q3"], "", 2)


def test_answers_of_other_code_are_not_mixed_in(tmp_path):
    save = tmp_path / "answers.json"
    script.keep([], (save, "abc"))
    with pytest.raises(SystemExit, match="other code"):
        script.earlier((save, "def"))


def test_a_real_run_stops_when_the_day_has_no_room(run, owner):
    owner.execute("UPDATE stet.limits SET day_micros = 11000")
    purse = Purse(Paying(), 1.0)
    rows, stopped = script.real_run(run(purse, question()), purse, None)
    assert (rows, purse.calls) == ([], 0) and "today" in stopped


def test_every_answer_is_paid_for_and_none_is_a_saved_one(run, owner):
    purse = Purse(Paying(drafts=[Model((NEW, 1, "The ladder limit is 4 metres")) for _ in range(4)]), 1.0)
    same = [question(id="Q1"), question(id="Q2")]
    rows, _ = script.real_run(run(purse, *same), purse, None)
    assert (len(rows), purse.calls) == (4, 4)
    assert all(r.good for r in rows)
