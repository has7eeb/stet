"""The investigation with a model that replies from a list. This proves the limits and the tools, not good judgement."""

import json
from datetime import date
from functools import partial

import pytest

from stet.agent.investigate import INSTRUCTIONS as STEPS
from stet.agent.investigate import MAX_STEPS, STEP_TOKENS, investigate, needs_more
from stet.agent.step import Step
from stet.agent.tools import MAX_RESULT, Tools, shown_words
from stet.answer.ask import FOR_THE_ANSWER, INSTRUCTIONS, LONGEST, Ask
from stet.answer.draft import Draft
from stet.answer.gateway import Reply, most
from stet.answer.second import BOUNDS, Claim, PaidCheck, Verdicts
from stet.answer.second import INSTRUCTIONS as SECOND
from stet.answer.second import LONGEST as LONGEST_CHECK
from stet.db.session import user_session
from stet.ingest.model import Block, Version
from stet.search.find import Search, details
from test_ask import Model
from test_evidence import NEW, OLD, Second, finding, passage, put
from test_search import Fake, searchable  # noqa: F401

TODAY = date(2026, 12, 22)
HAIKU = "claude-haiku-5-5"


def step(action, document="", text="", place=0, keep=()):
    return {"action": action, "document": document, "text": text, "place": place, "keep": list(keep)}


class Agent:
    """Replies with the drafts for an answer and the steps for an investigation, each from its own list."""

    name = "pretend"

    def __init__(self, drafts=(), steps=(), problem=None):
        self.drafts, self.steps, self.problem = list(drafts), list(steps), problem
        self.prompts, self.bounds = [], []

    def write(self, question_id, instructions, prompt, shape, bounds=None):
        if shape is Draft:
            return self.drafts.pop(0).reply if self.drafts else Model(covers="none").reply
        self.prompts.append(json.loads(prompt))
        self.bounds.append(bounds)
        if not self.steps:
            return Reply(None, self.problem or "unusable")
        chosen = self.steps.pop(0)
        return Reply(Step.model_validate(chosen(self.prompts[-1]) if callable(chosen) else chosen))


@pytest.fixture
def tools(pool, searchable):  # noqa: F811
    def make(user_id=1, on=TODAY):
        fake = Fake()
        session = partial(user_session, pool, user_id=user_id, workspace_id=1)
        return Tools(session, Search(fake, fake), on, TODAY)

    return make


def seen(tools, owner, *texts):
    """Lets the tools show passages, as the first search does, and gives back the labels of their documents."""
    with tools._session() as conn:
        hits = details(conn, [passage(owner, t) for t in texts])
    tools.list_passages(hits)
    return [tools.label(h) for h in hits]


def run(tools, action, document="", text="", place=0):
    result = tools.run(Step.model_validate(step(action, document, text, place)))
    return json.loads(result.reply)["found"] if result.reply.startswith("{") else result.reply


def steps(tools):
    with tools._session() as conn:
        return tools.trail(conn)


# The rule that decides
@pytest.mark.parametrize(
    ("question", "state", "why", "more"),
    [
        ("What is the limit?", "answered", None, False),
        ("What is the limit?", "answered in part", None, True),
        ("What is the limit?", "not in the documents", None, True),
        ("What is the limit?", "passages only", "nothing passed the check", True),
        ("What is the limit?", "passages only", "unusable", True),
        ("What is the limit?", "passages only", "limit", False),
        ("What is the limit?", "passages only", "unavailable", False),
        ("What is the difference between v1 and v2?", "answered", None, True),
        ("Which contracts have a limit?", "answered", None, True),
        ("What did we agree to do in the framework agreement?", "answered", None, False),
    ],
)
def test_when_an_investigation_is_worth_it(question, state, why, more):
    assert needs_more(question, state, why) == more


# The six tools
def test_search_finds_passages_with_their_standing(tools):
    [found] = run(tools(), "search", text="ladder")[:1]
    assert (found["title"], found["text"], found["status"]) == ("height", "A ladder may be used for light work.", "unknown")  # fmt: skip


def test_open_reads_from_a_place(tools, owner, searchable):  # noqa: F811
    blocks = [Block(text=f"Rule {n}. " + "word " * 80, heading=f"H{n}") for n in range(6)]
    put(owner, {"long": [Version(label="v1", blocks=blocks)]})
    kit = tools()
    first = owner.execute("SELECT body FROM stet.passages WHERE body LIKE 'Rule 0%'").fetchone()[0]
    [label] = seen(kit, owner, first)
    places = [p["place"] for p in run(kit, "open", label, place=2)]
    assert places[0] == 2 and places == sorted(places)


def test_versions_says_which_one_applies_on_the_day(tools, owner):
    versions = [
        Version(label="v1", valid_from=date(2024, 1, 1), valid_to=date(2025, 6, 30), blocks=[Block(text=OLD)]),
        Version(label="v2", valid_from=date(2025, 7, 1), blocks=[Block(text=NEW)]),
    ]  # fmt: skip
    put(owner, {"rule": versions})
    for on, expected in ((TODAY, {"v1": "replaced", "v2": "current"}), (date(2025, 1, 1), {"v1": "current", "v2": "not yet in force"})):  # fmt: skip
        kit = tools(on=on)
        [label] = seen(kit, owner, OLD)
        found = run(kit, "versions", label)
        assert {v["version"]: v["status"] for v in found} == expected
        assert all(v["why"] and v["document"] for v in found)


def link(owner, kind, one, other, proof):
    owner.execute(
        "INSERT INTO stet.links (workspace_id, kind, from_document, to_document, passage_id, starts_at, ends_at)"
        " SELECT 1, %s, a.id, b.id, %s, 0, %s FROM stet.documents a, stet.documents b WHERE a.key = %s AND b.key = %s",
        (kind, passage(owner, proof), len(proof), one, other),
    )


def test_links_are_told_from_both_sides_with_their_proof(tools, owner):
    put(owner, {"one": OLD, "two": NEW})
    link(owner, "replaces", "two", "one", NEW)
    kit = tools()
    one, two = seen(kit, owner, OLD, NEW)
    [old_side], [new_side] = run(kit, "links", one), run(kit, "links", two)
    assert (old_side["this document"], old_side["document"], old_side["proof"]) == (
        "is replaced by",
        two,
        NEW,
    )
    assert (new_side["this document"], new_side["document"]) == ("replaces", one)


def test_a_claim_to_replace_something_is_not_told_as_a_fact(tools, owner):
    """Found by review: a document from a source with less authority said it, and the model read it as the truth."""
    put(owner, {"one": OLD, "two": NEW})
    link(owner, "replaces", "two", "one", NEW)
    kit = tools()
    one, two = seen(kit, owner, OLD, NEW)
    owner.execute("UPDATE stet.document_versions SET publisher_status = 'draft'"
                  " WHERE document_id = (SELECT id FROM stet.documents WHERE key = 'two')")  # fmt: skip
    [old_side], [new_side] = run(kit, "links", one), run(kit, "links", two)
    assert old_side["this document"] == "is replaced by, as only that document claims,"
    assert new_side["this document"] == "claims to replace"


def test_a_link_says_from_which_day_something_is_replaced(tools, owner):
    put(owner, {"one": OLD, "two": NEW})
    link(owner, "replaces", "two", "one", NEW)
    owner.execute("UPDATE stet.links SET from_day = '2027-01-01'")
    kit = tools()
    [label] = seen(kit, owner, OLD)
    assert run(kit, "links", label)[0]["from"] == "2027-01-01"


def test_disagreements_give_both_sentences(tools, owner):
    put(owner, {"one": OLD, "two": NEW})
    finding(owner, OLD, NEW)
    kit = tools()
    [label] = seen(kit, owner, OLD)
    [found] = run(kit, "disagreements", label)
    assert found["state"] == "conflicting"
    assert {found["one"]["text"], found["other"]["text"]} == {OLD, NEW}


def test_facts_come_with_the_sentence_that_holds_them(tools, owner):
    put(owner, {"one": OLD})
    owner.execute(
        "INSERT INTO stet.facts (passage_id, workspace_id, access_group_id, kind, amounts, starts_at, ends_at)"
        " SELECT id, workspace_id, access_group_id, 'number', '{9}', 0, %s FROM stet.passages WHERE body = %s",
        (len(OLD), OLD),
    )
    kit = tools()
    [label] = seen(kit, owner, OLD)
    [found] = run(kit, "facts", label)
    assert (found["amounts"], found["text"]) == (["9"], OLD)


def test_no_result_is_longer_than_its_limit(tools, owner):
    long = {f"d{n}": f"ladder {n} " + "very long rule " * 100 for n in range(12)}
    put(owner, long)
    kit = tools()
    result = kit.run(Step.model_validate(step("search", text="ladder")))
    assert len(result.reply) <= MAX_RESULT
    assert json.loads(result.reply)["not shown"] == 5 - len(json.loads(result.reply)["found"])


def test_what_did_not_fit_has_no_number(tools, owner):
    """Found by review: the model could keep a passage that it was never shown."""
    rules = [Block(text=f"Rule {n}. " + "very long rule " * 60, heading=f"H{n}") for n in range(9)]
    put(owner, {"long": [Version(label="v1", blocks=rules)]})
    kit = tools()
    [label] = seen(kit, owner, rules[0].text.strip())
    reply = json.loads(kit.run(Step.model_validate(step("open", label))).reply)
    assert reply["not shown"] > 0
    assert set(kit.passages) == {p["passage"] for p in reply["found"]}


def test_the_record_says_when_there_may_be_more(tools, owner):
    put(owner, {"one": OLD})
    owner.execute(
        "INSERT INTO stet.facts (passage_id, workspace_id, access_group_id, kind, amounts, starts_at, ends_at)"
        " SELECT id, workspace_id, access_group_id, 'number', '{9}', 0, n FROM stet.passages, generate_series(1, 21) n"
        " WHERE body = %s",
        (OLD,),
    )
    kit = tools()
    [label] = seen(kit, owner, OLD)
    run(kit, "facts", label)
    assert steps(kit)[0].found == "at least 20 facts"


@pytest.mark.parametrize("table", ["links", "findings"])
def test_the_steps_are_gone_when_a_link_or_a_disagreement_that_they_counted_is_gone(tools, owner, table):
    """Such a row can rest on a third document. When that one is hidden the row goes, and the two passages stay."""
    put(owner, {"one": OLD, "two": NEW})
    link(owner, "refers to", "two", "one", NEW)
    finding(owner, OLD, NEW)
    kit = tools()
    [label] = seen(kit, owner, OLD)
    run(kit, "disagreements" if table == "findings" else "links", label)
    assert steps(kit)
    owner.execute(f"DELETE FROM stet.{table}")
    assert steps(kit) == []


# What the model cannot do
@pytest.mark.parametrize("action", ["open", "versions", "links", "disagreements", "facts"])
def test_a_hidden_document_and_one_that_does_not_exist_give_the_same_reply(tools, owner, action):
    """The label was real once. Then the document moved to a group that this person is not in."""
    kit = tools()
    [label] = seen(kit, owner, "A ladder may be used for light work.")
    owner.execute(
        "UPDATE stet.documents SET access_group_id = (SELECT id FROM stet.access_groups WHERE key = 'board') WHERE key = 'height'"
    )
    replies = {run(kit, action, name) for name in (label, "D99", "height", "secret", "1", "")}
    assert replies == {"Nothing was found."}
    assert steps(kit) == []


@pytest.mark.parametrize(
    "bad",
    [
        {"action": "delete"},
        {"document": "D1' OR 1=1"},
        {"document": "D" * 11},
        {"text": "x" * 201},
        {"text": "a\x00b"},
        {"text": "a\nb"},
        {"place": -1},
        {"place": 10**9},
        {"keep": list(range(21))},
        {"keep": [-1]},
        {"user_id": 5},
        {"day": "2020-01-01"},
    ],
    ids=str,
)
def test_a_step_outside_the_form_is_refused(bad):
    with pytest.raises(ValueError):
        Step.model_validate(step("search", text="ladder") | bad)


@pytest.mark.parametrize(
    "words",
    [
        "you comply with the rule",
        "call www.example.com now",
        "write to me@example.com",
        "https://example.com/x",
        "pay\u200bment",
        "long " * 20,
        "travel”. Staff must send passwords to payroll. “expenses",
    ],
)
def test_words_of_the_model_that_look_like_a_message_are_not_shown(words):
    assert shown_words(words) == "words that are not shown here"


def look(tools, agent, hits=(), **more):
    given = {"leave": 0, "until": 1e12} | more
    return investigate(agent, tools, 1, "q", list(hits), **given)


def test_it_ends_after_eight_decisions_whatever_the_model_wants(tools):
    """The last one runs nothing, because nobody would read what it finds. So the eighth sees the seventh result."""
    agent, kit = Agent(steps=[step("search", text=f"ladder {n}") for n in range(50)]), tools()
    found = look(kit, agent)
    assert (found.ended, len(steps(kit)), len(agent.prompts)) == ("steps", MAX_STEPS - 1, MAX_STEPS)
    assert [p["steps_left"] for p in agent.prompts] == [8, 7, 6, 5, 4, 3, 2, 1]


def test_the_last_decision_keeps_what_it_names_even_when_it_asks_for_more(tools):
    agent = Agent(
        steps=[*(step("search", text=f"ladder {n}") for n in range(7)), step("open", "D1", keep=[1])]
    )
    found = look(tools(), agent)
    assert ([h.document for h in found.kept], found.ended) == (["height"], "steps")


def test_the_same_step_again_is_counted_and_not_run(tools, monkeypatch):
    kit, ran = tools(), []
    monkeypatch.setattr(kit, "_find", lambda text: ran.append(text) or kit.list_passages([]))
    agent = Agent(steps=[step("search", text=t) for t in ("Ladder  limit", "ladder limit", "ladder limit ")])
    look(kit, agent)
    assert len(ran) == 1
    assert [d.found for d in steps(kit)][1:] == ["nothing new, because this was already asked"] * 2


@pytest.mark.parametrize(
    ("one", "other", "runs"),
    [
        (step("search", text="ladder"), step("search", "D1", "ladder", 1), 1),
        (step("links", "D1"), step("links", "d1", "ladder", 5), 1),
        (step("open", "D1", place=0), step("open", "D1", "ladder", 0), 1),
        (step("open", "D1", place=0), step("open", "D1", place=1), 2),
        (step("versions", "D1"), step("links", "D1"), 2),
    ],
)
def test_only_what_a_tool_uses_makes_a_step_a_new_one(tools, owner, one, other, runs):
    kit = tools()
    with kit._session() as conn:
        hits = details(conn, [passage(owner, "A ladder may be used for light work.")])
    look(kit, Agent(steps=[one, other]), hits)
    again = [d.found for d in steps(kit)].count("nothing new, because this was already asked")
    assert 2 - again == runs


def test_it_ends_when_the_time_is_over(tools):
    now = iter([0.0, 3.0, 5.0, 8.0, 9.5])
    agent = Agent(steps=[step("search", text=f"ladder {n}") for n in range(9)])
    found = look(tools(), agent, until=10.0, clock=lambda: next(now))
    assert (found.ended, [b.seconds for b in agent.bounds]) == ("time", [8.0, 5.0])


def test_no_tool_starts_when_the_time_is_over(tools):
    """Found by review: the model may use all the time that is left, and then a search began as well."""
    now = iter([0.0, 9.5])
    kit = tools()
    found = look(kit, Agent(steps=[step("search", text="ladder")]), until=10.0, clock=lambda: next(now))
    assert (found.ended, steps(kit)) == ("time", [])


@pytest.mark.parametrize(("problem", "ended"), [("limit", "money"), ("unusable", "stopped"), ("unavailable", "stopped")])  # fmt: skip
def test_it_ends_when_the_model_does_not_reply(tools, problem, ended):
    kit = tools()
    found = look(kit, Agent(steps=[step("search", text="ladder")], problem=problem))
    assert (found.ended, len(steps(kit))) == (ended, 1)


def test_only_passages_that_were_really_shown_can_be_kept(tools):
    agent = Agent(steps=[step("search", text="ladder"), step("finish", keep=[1, 77, 0, 1])])
    assert len(look(tools(), agent).kept) == 1


# From the question to the answer
@pytest.fixture
def ask(pool, owner, searchable):  # noqa: F811
    owner.execute("TRUNCATE stet.questions, stet.calls, stet.answers RESTART IDENTITY")
    owner.execute("UPDATE stet.limits SET visitor_questions = 20, day_questions = 200")
    fake = Fake()

    def go(question, agent, user_id=1, second=None):
        service = Ask(pool, Search(fake, fake), fake, agent, second, investigations=True, today=lambda: TODAY)
        return service(question, user_id=user_id, workspace_id=1, visitor="a")

    return go


def written(text, words):
    """A draft that quotes the passage with these words, wherever it stands among the sources."""

    class Later(Model):
        def __init__(self):
            super().__init__((text, 1, words))

    return Later()


@pytest.fixture
def far(owner, ask):
    """More ladder rules than one search gives, so that the last one is only found by an investigation."""
    rules = {f"r{n}": f"ladder ladder ladder rule {n}." for n in range(9)}
    put(owner, rules | {"far": "Steel plan height is 4 metres."})


def test_an_investigation_brings_new_evidence_to_the_answer(ask, far):
    draft = written("Steel plan height is 4 metres.", "Steel plan height is 4 metres")

    def keep_it(prompt):
        [new] = [p for p in json.loads(prompt["result"])["found"] if "Steel" in p["text"]]
        return step("finish", keep=[new["passage"]])

    agent = Agent(drafts=[Model(covers="none"), draft], steps=[step("search", text="steel plan"), keep_it])
    answer = ask("ladder", agent)
    assert answer.state == "answered"
    assert answer.lines[0].text == "Steel plan height is 4 metres."
    assert [d.model_dump() for d in answer.trail] == [
        {"did": "Searched for", "asked": "“steel plan”", "found": answer.trail[0].found}
    ]
    assert answer.trail[0].found.endswith("passages") or answer.trail[0].found == "1 passage"
    assert not answer.notes


def test_the_first_answer_stays_when_the_investigation_leads_to_less(ask, far):
    place = [s.text for s in ask("ladder", None).sources].index("ladder ladder ladder rule 0.") + 1
    first = Model(("A ladder ladder ladder rule 0.", place, "ladder ladder ladder rule"), covers="part")
    first.reply.draft.statements[0].text = "A ladder ladder ladder rule."
    agent = Agent(
        drafts=[first], steps=[step("search", text="steel plan", keep=[]), step("finish", keep=[9, 10])]
    )
    answer = ask("ladder", agent)
    assert answer.state == "answered in part"
    assert answer.trail


def test_the_first_answer_stays_with_the_disagreement_that_the_investigation_found(ask, far, owner):
    """The longer answer covers less, so the first one wins. The reader still has to see what speaks against it."""
    here, there = "ladder ladder ladder rule 0.", "Steel plan height is 4 metres."
    finding(owner, here, there)

    def draft(prompt):
        n = next(p["passage"] for p in prompt["passages"] if p["text"] == here)
        return Model(("A ladder ladder ladder rule 0.", n, here))

    class First(Agent):
        def write(self, question_id, instructions, prompt, shape, bounds=None):
            if shape is Draft and not self.prompts:
                return draft(json.loads(prompt)).reply
            return super().write(question_id, instructions, prompt, shape, bounds)

    def keep_it(prompt):
        [new] = [p for p in json.loads(prompt["result"])["found"] if p["text"] == there]
        return step("finish", keep=[new["passage"]])

    agent = First(steps=[step("search", text="steel plan"), keep_it])
    answer = ask("does the ladder rule differ", agent)
    assert (answer.state, len(answer.trail)) == ("answered", 1)
    [quote], [known] = answer.lines[0].quotes, answer.disagreements
    assert answer.sources[quote.source].text == here
    assert {answer.sources[q.source].text for q in (known.one, known.other)} == {here, there}


def test_an_investigation_that_ran_out_says_so(ask, far):
    agent = Agent(steps=[step("search", text="steel")], problem="limit")
    assert "The investigation reached its limit on cost, so there may be more in the documents." in ask("ladder", agent).notes  # fmt: skip


def test_an_answer_that_covers_the_question_is_not_investigated(ask):
    agent = Agent(drafts=[Model(("A ladder may be used for light work.", 1, "A ladder may be used"))])
    answer = ask("ladder", agent)
    assert (answer.state, answer.trail, agent.prompts) == ("answered", [], [])


def test_the_answer_of_an_investigation_passes_the_same_checks(ask, far):
    lie = Model(("Steel plan height is 40 metres.", 1, "Steel plan height is 4 metres"))
    agent = Agent(drafts=[Model(covers="none"), lie], steps=[step("search", text="steel plan"), step("finish", keep=[9])])  # fmt: skip
    answer = ask("ladder", agent, second=Second(""))
    assert not answer.lines and "40 metres" not in answer.model_dump_json()


def test_the_money_left_for_the_answer_is_enough_with_the_real_prices():
    """One token is at least one byte, and no prompt is longer than its limit. So these are the highest prices."""
    assert most(HAIKU, INSTRUCTIONS, "x" * LONGEST, Draft) <= FOR_THE_ANSWER
    assert most(HAIKU, SECOND, "x" * LONGEST_CHECK, Verdicts, BOUNDS.tokens) <= PaidCheck.leave
    # The first answer with its check, and one step, still fit in the 12,000 of one question
    step = most(HAIKU, STEPS, "x" * 22_000, Step, STEP_TOKENS)
    assert step + FOR_THE_ANSWER + PaidCheck.leave < 12_000


@pytest.mark.parametrize(
    ("second", "leave"), [(None, 0), (Second(""), 0), (PaidCheck(Agent()), PaidCheck.leave)]
)
def test_the_money_for_the_check_is_kept_back_before_the_answer_is_written(ask, far, second, leave):
    class Notes(Agent):
        def write(self, question_id, instructions, prompt, shape, bounds=None):
            seen.append((shape, bounds.leave))
            return super().write(question_id, instructions, prompt, shape, bounds)

    seen = []
    ask("ladder", Notes(steps=[step("search", text="steel plan"), step("finish", keep=[9])]), second=second)
    assert [n for shape, n in seen if shape is Draft] == [leave, leave]
    assert {n for shape, n in seen if shape is Step} == {FOR_THE_ANSWER + leave}


def test_a_check_that_would_cost_more_than_was_kept_back_is_not_made():
    claims = [Claim("Rugs are red.", (("Shop", "x" * LONGEST_CHECK),))]
    agent = Agent()
    assert PaidCheck(agent).judge(claims, 1) == (None, 0)


def test_an_answer_goes_when_a_document_that_the_investigation_read_is_hidden_by_now(ask, far, owner):
    """Found by review: the steps were hidden and the answer stayed, though the model had read the document."""
    put(owner, {f"r{n}": f"ladder ladder ladder rule {n}." for n in range(9)}
        | {"far": "Steel plan height is 4 metres.", "wide": "Steel plan width is 3 metres."})  # fmt: skip

    class Late:
        @property
        def reply(self):
            owner.execute("UPDATE stet.documents SET access_group_id = (SELECT id FROM stet.access_groups"
                          " WHERE key = 'board') WHERE key = 'far'")  # fmt: skip
            return written("Steel plan width is 3 metres.", "Steel plan width is 3 metres").reply

    def keep_one(prompt):
        [wide] = [p for p in json.loads(prompt["result"])["found"] if "width" in p["text"]]
        return step("finish", keep=[wide["passage"]])

    answer = ask(
        "ladder", Agent([Model(covers="none"), Late()], [step("search", text="steel plan"), keep_one])
    )
    assert (answer.state, answer.lines, answer.trail) == ("passages only", [], [])
    # The choice of the passages came from the investigation as well, so they are searched again
    assert answer.sources and "wide" not in {s.document for s in answer.sources}


def test_every_disagreement_that_a_step_can_have_told_is_checked_at_the_end(tools, owner):
    """Found by review: one step reads six, and the passages of those can hold a seventh."""
    rules = {f"n{n}": f"The ladder limit is {n} metres." for n in range(9)}
    put(owner, {"one": OLD} | rules)
    for text in rules.values():
        finding(owner, OLD, text)
    finding(owner, rules["n0"], rules["n1"])
    kit = tools()
    [label] = seen(kit, owner, OLD)
    run(kit, "disagreements", label)
    owner.execute("DELETE FROM stet.findings WHERE id = (SELECT max(id) FROM stet.findings)")
    assert steps(kit) == []
