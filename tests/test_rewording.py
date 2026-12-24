"""The test of everyday words: no money without permission, and a search that only ever gets more ways to look."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from pydantic import SecretStr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import compare_search
import measure_rewording as script
from stet.answer.gateway import Reply
from stet.db.session import user_session
from stet.evaluate.questions import Question
from stet.search.find import Search, by_meaning, by_words, closeness
from test_search import Fake, searchable  # noqa: F401

ASK = "how soon do we settle an invoice"


class Pretend:
    """Stands in for the paid model and keeps all that it was given."""

    name = "pretend"

    def __init__(self, *replies):
        self.replies, self.sent, self.of = list(replies), [], []

    def write(self, question_id, instructions, prompt, shape, bounds):
        self.sent.append(prompt)
        self.of.append(question_id)
        said = self.replies.pop(0) if self.replies else []
        return said if isinstance(said, Reply) else Reply(shape(ways=said))


class Sorter(Fake):
    """The second sort, which writes down which questions it was asked."""

    name = "sorter"
    asked: list[str]

    def score(self, question, passages):
        self.asked.append(question)
        return super().score(question, passages)


def question(ask):
    return Question(id=ask[:5], who="priya", kind="paraphrase", ask=ask, right=[])


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    # A folder that is not there yet, as on a new computer: a reply that is paid for must not get lost
    monkeypatch.setattr(script, "OUT", tmp_path / "cache/rewordings.json")
    monkeypatch.setattr(compare_search, "SCORES", tmp_path / "scores.json")
    monkeypatch.setattr(compare_search, "Reranker", Sorter)
    monkeypatch.setattr(Sorter, "asked", [], raising=False)


@pytest.fixture
def small(monkeypatch, owner_url, app_url):
    """The program with two questions, a database and no key."""
    code = question("What does ABC 012 ask us to do?").model_copy(update={"kind": "code"})
    asked = {"practice/1": question(ASK), "code/ABC 012": code}
    urls = {"owner_url": SecretStr(owner_url), "app_url": SecretStr(app_url), "anthropic_key": None}
    settings = lambda: type("S", (), urls)  # noqa: E731
    monkeypatch.setattr(script, "settings", settings)
    monkeypatch.setattr("stet.evaluate.spend.settings", settings)
    monkeypatch.setattr(script, "material", lambda _owner: (asked, {}, [], {}))


# Money
@pytest.mark.parametrize(("args", "why"), [([], "costs money"), (["--spend", "0.1"], "no key")])
def test_it_refuses_without_an_amount_and_without_a_key(small, args, why):
    with pytest.raises(SystemExit, match=why):
        script.main(args)
    assert not script.OUT.exists()


def test_the_dry_run_needs_no_key_and_sends_nothing(small, capsys, monkeypatch):
    monkeypatch.setattr(script, "paid", lambda *_: pytest.fail("this would cost money"))
    script.main(["--dry-run"])
    out = json.loads(capsys.readouterr().out)
    assert [out[k]["paid calls"] for k in ("open questions", "questions that name a code", "all")] == [
        1,
        1,
        2,
    ]
    assert (
        0
        < out["all"]["guess of the cost in dollars, not measured"]
        < out["all"]["highest possible cost in dollars"]
    )


def test_a_question_is_paid_for_once_and_again_only_when_it_changes(pool, owner):
    writer, done = Pretend(["When are invoices paid?"]), {}
    script.ask(pool, writer, script.missing([ASK, ASK], done), done)
    assert len(writer.sent) == 1 and script.missing([ASK], script.saved()) == []
    assert script.missing([ASK + "?"], script.saved()) == [ASK + "?"]
    # The question is closed, so nothing more can be spent on it
    assert owner.execute("SELECT outcome FROM stet.questions WHERE id = %s", (writer.of[0],)).fetchone()[0]


def test_no_database_question_gets_more_calls_than_the_limit_allows(pool):
    writer = Pretend()
    script.ask(pool, writer, [f"question {n}" for n in range(13)], {})
    assert [writer.of.count(n) for n in dict.fromkeys(writer.of)] == [12, 1]


@pytest.mark.parametrize("problem", ["limit", "unavailable"])
def test_a_call_that_was_not_made_stops_the_run_and_keeps_what_is_done(pool, problem):
    with pytest.raises(SystemExit, match=problem):
        script.ask(pool, Pretend(["Other words"], Reply(None, problem)), ["one", "two"], {})
    assert script.missing(["one", "two"], script.saved()) == ["two"]


# What the model gets and what is kept of its reply
def test_the_model_gets_the_question_and_nothing_else(pool):
    writer = Pretend()
    script.ask(pool, writer, [ASK], {})
    assert [json.loads(p) for p in writer.sent] == [{"question": ASK}]


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        (["When are invoices\n paid?", "Payment terms", "A third one"], ["When are invoices paid?", "Payment terms"]),
        (["", "  ", ASK.upper(), "Payment terms", "Payment terms"], ["Payment terms"]),
        # Longer than a question to Stet may be
        (["x" * 301], []),
        # The database takes no such sign
        (["Payment\x00terms"], []),
        (Reply(None, "unusable", 90), []),
    ],
)  # fmt: skip
def test_only_usable_rewordings_are_kept(pool, said, kept):
    done = {}
    script.ask(pool, Pretend(said), [ASK], done)
    assert script.others({"q": question(ASK)}, done) == {"q": kept}


# The search
def test_both_searches_get_the_rewordings_and_the_second_sort_only_the_question():
    seen = {"words": [], "meaning": []}

    def part(name, found):
        return lambda key, text: seen[name].append(text) or found[text]

    # The second sort prefers passage 1 to passage 2, and closeness turns that round, as in the real search
    near = lambda _text: {1: 0.1, 2: 0.3, 3: 0.1}  # noqa: E731
    parts = (
        part("words", {ASK: [1], "Payment terms": [2]}),
        part("meaning", {ASK: [1], "Payment terms": [3]}),
    )
    texts = {1: "an invoice", 2: "soon", 3: "how soon do we settle an invoice"}
    found = script.search({"q": question(ASK)}, {"q": ["Payment terms"]}, {"today": parts}, texts, near)
    assert found == {"today": {"q": [1]}, "today + rewording": {"q": [3, 2, 1]}}
    assert {*seen["words"]} == {*seen["meaning"]} == {ASK, "Payment terms"}
    assert {*Sorter.asked} == {ASK}


@pytest.mark.parametrize("said", [[], ["", ASK], Reply(None, "unusable")])
def test_a_reply_without_a_usable_rewording_gives_exactly_the_search_of_today(searchable, pool, said):  # noqa: F811
    fake, done, asks = Fake(), {}, [ASK, "PPN 018", "ladder work", "plan"]
    questions = {a: question(a) for a in asks}
    script.ask(pool, Pretend(*[said] * len(asks)), asks, done)
    as_priya = lambda: user_session(pool, user_id=1, workspace_id=1)  # noqa: E731

    def words(_key, text):
        with as_priya() as conn:
            return by_words(conn, text, script.POOL)

    def meaning(_key, text):
        with as_priya() as conn:
            return by_meaning(conn, fake.question(text), script.POOL)

    def near(text):
        with as_priya() as conn:
            return closeness(conn, fake.question(text), list(texts))

    texts = dict(searchable.execute("SELECT id, context || E'\\n' || body FROM stet.passages").fetchall())
    found = script.search(questions, script.others(questions, done), {"today": (words, meaning)}, texts, near)
    now = {a: [h.passage_id for h in Search(fake, fake)(as_priya(), a, keep=40).kept] for a in asks}
    assert found["today"] == found["today + rewording"] == now
    assert all(now.values())


def test_a_passage_that_the_asker_may_not_read_never_enters_the_comparison():
    """Found by review: it got the worst place, and there was a place when somebody may read only a few."""
    ids, close = np.array([7, 8, 9]), np.array([0.9, 0.5, 0.7])
    assert compare_search.nearest(ids, close, np.array([False, True, True]), 3) == [9, 8]
    assert compare_search.nearest(ids, close, np.array([False, False, False]), 3) == []


def test_many_groups_of_questions_are_not_one_visitor(pool, owner):
    """Found by review: one visitor has 20 questions a day, and the paid run needs 32."""
    script.ask(pool, writer := Pretend(), [f"text {n}" for n in range(13)], {})
    sql = "SELECT count(DISTINCT visitor) FROM stet.questions WHERE id = ANY(%s)"
    assert owner.execute(sql, (list(set(writer.of)),)).fetchone() == (2,)


def test_a_changed_question_gets_a_new_score(tmp_path, monkeypatch):
    """Found by review: the scores were kept under the number of the question and of the passage."""
    monkeypatch.setattr(compare_search, "SCORES", tmp_path / "scores.json")
    sorter = Sorter()
    sorter.asked = []
    monkeypatch.setattr(compare_search, "Reranker", lambda: sorter)
    for ask, text in (("one", "a"), ("one", "a"), ("two", "a"), ("two", "b")):
        compare_search.second_sort({"Q": question(ask)}, {"way": {"Q": [5]}}, {5: text}, ("way",))
    assert sorter.asked == ["one", "two", "two"]
