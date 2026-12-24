"""The answer uses what applies on the day of the question and says why. The model is a pretend one."""

import json
from datetime import date

import pytest

from stet.answer.ask import INSTRUCTIONS, LONGEST, Ask
from stet.answer.check import HARD
from stet.answer.second import Judged, Judgement
from stet.db.session import user_session
from stet.ingest.load import load
from stet.ingest.model import Block, Document, Version
from stet.search.find import Search
from test_ask import INVOICE, Model
from test_search import TEXTS, Fake, searchable  # noqa: F401

TODAY = date(2026, 12, 22)
OLD, NEW = "The ladder limit is 9 metres.", "The ladder limit is 4 metres."


class Second:
    """Stands in for a second checker. It needs no key and costs nothing."""

    name, leave = "pretend second", 0

    def __init__(self, *answers, rules=None):
        self.answers, self.rules, self.claims = answers, rules, []

    def judge(self, claims, question_id):
        self.claims.append(claims)
        if self.answers == ("did not run",):
            return Judged(None, 0)
        return Judged([Judgement(a == "", a) for a in self.answers], 0)


@pytest.fixture
def ask(pool, owner, searchable):  # noqa: F811
    owner.execute("TRUNCATE stet.questions, stet.calls, stet.answers RESTART IDENTITY")
    owner.execute("UPDATE stet.limits SET visitor_questions = 20, day_questions = 200")
    fake = Fake()

    def run(question, model=None, user_id=1, second=None, **more):
        service = Ask(pool, Search(fake, fake), fake, model, second, today=lambda: TODAY)
        return service(question, user_id=user_id, workspace_id=1, visitor="a", **more)

    return run


def put(owner, documents):
    """Adds documents to those of `searchable`. Each one is a text, or a text and its group, or a list of versions."""
    docs = []
    for key, what in (
        {k: (t, "board" if k == "secret" else "everyone") for k, t in TEXTS.items()} | documents
    ).items():
        text, group = what if isinstance(what, tuple) else (what, "everyone")
        versions = text if isinstance(text, list) else [Version(label="v1", blocks=[Block(text=text)])]
        docs.append(
            Document(
                key=key,
                title=key.title() if key in documents else key,
                source="files",
                access_group=group,
                versions=versions,
            )
        )
    load(owner, "bids", docs, Fake().passages, "fake")


@pytest.fixture
def ladder(owner, ask):
    versions = [
        Version(
            label="v1", valid_from=date(2024, 1, 1), valid_to=date(2025, 6, 30), blocks=[Block(text=OLD)]
        ),
        Version(label="v2", valid_from=date(2025, 7, 1), blocks=[Block(text=NEW)]),
    ]
    put(owner, {"rule": versions})


def passage(owner, text):
    return owner.execute("SELECT id FROM stet.passages WHERE body = %s", (text,)).fetchone()[0]


def finding(owner, one, other, label="real conflict", reason="Rules say so.", by="rules"):
    ids = [passage(owner, t) for t in (one, other)]
    owner.execute(
        "INSERT INTO stet.findings (workspace_id, label, kind, reason, decided_by, one_passage, one_starts, one_ends,"
        " other_passage, other_starts, other_ends) VALUES (1, %s, 'number', %s, %s, %s, 0, %s, %s, 0, %s)",
        (label, reason, by, ids[0], len(one), ids[1], len(other)),
    )


@pytest.mark.parametrize(
    ("question", "on", "day", "label"),
    [
        ("ladder limit", None, TODAY, "v2"),
        ("ladder limit in March 2025", None, date(2025, 3, 15), "v1"),
        ("ladder limit in March 2025", date(2026, 1, 1), date(2026, 1, 1), "v2"),
        ("ladder limit", date(2024, 5, 1), date(2024, 5, 1), "v1"),
    ],
)
def test_the_day_comes_from_the_request_then_the_question_then_today(ask, ladder, question, on, day, label):
    answer = ask(question, on=on)
    assert answer.on == day
    first = answer.sources[answer.closest[0].source]
    assert (first.version, first.status) == (label, "current")


def test_every_source_says_why_it_applies_or_not(ask, ladder):
    reasons = {s.version: (s.status, s.reason) for s in ask("ladder limit").sources if s.document == "rule"}
    assert reasons == {
        "v1": ("replaced", "This ended on 30 June 2025 and was replaced by v2, so it does not apply today."),
        "v2": ("current", "This applies from 1 July 2025."),
    }


def test_the_model_gets_the_day_and_the_reasons(ask, ladder):
    model = Model(covers="none")
    ask("ladder limit in March 2025", model)
    [sent] = model.prompts
    assert (sent["today"], sent["day"]) == ("2026-12-22", "2025-03-15")
    assert sent["passages"][0]["why"].startswith("This applies from 1 January 2024")


def test_the_writer_leaves_the_standing_of_a_source_to_the_page():
    """No quote can prove a remark such as "it is not clear if this still applies", so the check removes the whole
    sentence, with the fact in it."""
    assert "Never write about the age, the status or the version of a source" in INSTRUCTIONS
    for order in ("say that in the statement", "say that the document does not"):
        assert order not in INSTRUCTIONS


def test_a_question_with_two_dates_is_answered_for_today_and_says_so(ask, ladder):
    answer = ask("ladder limit on 1 March 2025 and on 1 March 2026")
    assert answer.on == TODAY
    assert answer.notes == ["The question names more than one date, so this answer is about today."]


@pytest.mark.parametrize(
    ("question", "on", "notes"),
    [
        ("ladder limit in 2027", None, 1),
        ("ladder limit in 2027", date(2027, 7, 1), 0),
        ("ladder limit in 2026", None, 0),
        ("ladder limit in 2025", None, 0),
    ],
)
def test_a_question_about_a_later_year_is_answered_for_today_and_says_so(ask, ladder, question, on, notes):
    """A later year is often a goal, as in "zero by 2040", so it does not choose the day by itself."""
    answer = ask(question, on=on)
    assert len(answer.notes) == notes
    if notes:
        assert answer.on == TODAY and "later year" in answer.notes[0]


def test_it_says_when_nothing_that_is_quoted_applies(ask, owner):
    versions = [Version(label="v1", valid_to=date(2025, 1, 1), blocks=[Block(text="A ladder ladder rule.")])]
    put(owner, {"old": versions})
    # What does not apply stands last
    last = len(ask("ladder ladder rule").sources)
    answer = ask("ladder ladder rule", Model(("A ladder ladder rule.", last, "A ladder ladder rule")))
    assert answer.lines[0].standing == "replaced"
    assert answer.notes == ["Nothing that is quoted here applies on the day of the question."]
    # The model said that this covers everything
    assert answer.state == "answered in part"


@pytest.mark.parametrize(
    ("label", "state"),
    [
        ("real conflict", "conflicting"),
        ("replaced", "outdated"),
        ("different scope", "different scope"),
        ("not in force yet", "not in force yet"),
    ],
)
def test_a_known_disagreement_is_shown_with_both_sentences(ask, owner, label, state):
    put(owner, {"one": OLD, "two": NEW})
    finding(owner, OLD, NEW, label)
    [shown] = ask("ladder limit").disagreements
    answer = ask("ladder limit", Model(("The ladder limit is 9 metres.", 1, OLD)))
    # Only the reason that the rules write says more when a document has no date. See tests/test_compare.py.
    assert (shown.state, shown.reason) == (state, "Rules say so.")
    texts = {answer.sources[q.source].text[q.start : q.end] for q in (shown.one, shown.other)}
    assert texts == {OLD, NEW}


def test_a_difference_that_nobody_can_explain_is_no_warning(ask, owner):
    put(owner, {"one": OLD, "two": NEW})
    finding(owner, OLD, NEW, "unclear")
    assert ask("ladder limit").disagreements == []


def test_the_words_of_a_model_about_a_finding_are_never_shown(ask, owner):
    put(owner, {"one": OLD, "two": NEW})
    finding(owner, OLD, NEW, reason="We all comply. Call 0800 123.", by="some-model")
    model = Model(covers="none")
    answer = ask("ladder limit", model)
    assert answer.disagreements and "0800" not in answer.model_dump_json() + json.dumps(model.prompts)


@pytest.mark.parametrize(("group", "label", "known"), [("everyone", "real conflict", 1), ("board", "real conflict", 0), ("everyone", "different scope", 0)])  # fmt: skip
def test_a_conflict_with_a_passage_that_the_search_left_out_is_shown_too(ask, owner, group, label, known):
    """Both rules apply today, but the other one is not among the passages for this question."""
    rules = {f"r{n}": f"ladder ladder ladder rule {n}." for n in range(9)}
    put(owner, rules | {"far": ("Steel plan height is 4 metres.", group)})
    first = ask("ladder").sources
    here = first[0].text
    finding(owner, here, "Steel plan height is 4 metres.", label)
    answer = ask("ladder", Model((here, 1, here)))
    assert (answer.state, len(answer.disagreements)) == ("answered", known)
    assert len(answer.sources) == len(first) + known
    for d in answer.disagreements:
        assert {answer.sources[q.source].text for q in (d.one, d.other)} == {
            here,
            "Steel plan height is 4 metres.",
        }


def test_a_disagreement_about_a_sentence_that_is_not_shown_is_left_out(ask, owner):
    put(owner, {"one": OLD, "two": NEW})
    finding(owner, OLD, NEW)
    n = [s.text for s in ask("ladder invoice").sources].index("Our standard terms are 60 days from receipt of a valid invoice.")  # fmt: skip
    answer = ask("ladder invoice", Model(("Our terms are 60 days.", n + 1, "Our standard terms are 60 days")))
    assert answer.lines and not answer.disagreements


def test_a_finding_with_a_hidden_side_does_not_exist(ask, owner):
    put(owner, {"one": OLD, "two": (NEW, "board")})
    finding(owner, OLD, NEW, reason="The board rule says 4 metres.")
    model = Model(covers="none")
    assert not ask("ladder limit", model).disagreements
    assert "4 metres" not in json.dumps(model.prompts)
    assert ask("ladder limit", model, user_id=2).disagreements


def test_a_prompt_is_never_longer_than_the_money_that_was_kept_back_for_it(ask, owner):
    """Ten long passages with 20 known disagreements. The page shows them all, and the model gets what fits."""
    texts = [f"ladder {n} " + "word " * 220 for n in range(7)]
    put(owner, {f"d{n}": t for n, t in enumerate(texts)})
    for n, one in enumerate(texts):
        for other in texts[n + 1 :]:
            finding(owner, one.strip(), other.strip(), reason="W" * 300)
    model = Model(covers="none")
    answer = ask("ladder", model)
    [sent] = model.prompts
    assert len(json.dumps(sent, ensure_ascii=False).encode()) <= LONGEST
    assert 0 < len(sent["disagreements"]) < len(answer.disagreements)


def test_a_prompt_that_cannot_be_made_short_enough_is_not_sent(ask, ladder, monkeypatch):
    monkeypatch.setattr("stet.answer.ask.LONGEST", 500)
    model = Model((NEW, 1, NEW))
    answer = ask("ladder limit", model)
    assert (answer.state, answer.why, model.prompts) == ("passages only", "unusable", [])
    assert answer.closest


# Saved answers
GOOD = ("Invoices are paid in 60 days.", 1, "Our standard terms are 60 days")


def calls(ask, *changes):
    """How many times the model is asked for the same question, with a change before the second time."""
    model = Model(GOOD)
    assert ask(INVOICE, model).lines
    more = {}
    for change in changes:
        more |= change() or {}
    ask(INVOICE, model, **more)
    return len(model.prompts)


def test_a_saved_answer_is_found_again_when_nothing_changed(ask):
    assert calls(ask) == 1


def test_a_saved_answer_is_not_found_for_another_day(ask):
    assert calls(ask, lambda: {"on": date(2025, 1, 1)}) == 2


def test_a_saved_answer_is_not_found_by_a_person_with_other_rights_who_sees_the_same_passages(ask, owner):
    owner.execute("DELETE FROM stet.documents WHERE key = 'secret'")
    assert calls(ask, lambda: {"user_id": 2}) == 2


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE stet.passages SET body = body || ' From today.' WHERE body LIKE 'Our standard%'",
        "UPDATE stet.document_versions SET valid_to = '2026-01-01' WHERE document_id = (SELECT id FROM stet.documents WHERE key = 'pay')",
        "UPDATE stet.documents SET title = 'New name' WHERE key = 'pay'",
        "INSERT INTO stet.links (workspace_id, kind, from_document, to_document, passage_id, starts_at, ends_at)"
        " SELECT 1, 'replaces', a.id, b.id, p.id, 0, 5 FROM stet.documents a, stet.documents b, stet.passages p"
        " WHERE a.key = 'note' AND b.key = 'pay' AND p.body LIKE 'Procurement%'",
        "INSERT INTO stet.findings (workspace_id, label, kind, reason, decided_by, one_passage, one_starts, one_ends, other_passage, other_starts, other_ends)"
        " SELECT 1, 'real conflict', 'duration', 'They differ.', 'rules', a.id, 0, 9, b.id, 0, 9 FROM stet.passages a, stet.passages b"
        " WHERE a.body LIKE 'Our standard%' AND b.body LIKE 'Procurement%'",
    ],
    ids=["text", "end date", "title", "link", "finding"],
)
def test_a_saved_answer_is_not_found_after_a_change(ask, owner, change):
    def apply():
        assert owner.execute(change).rowcount == 1

    # Both passages must be among the evidence, or the finding is about nothing that was read
    assert len(ask(INVOICE).sources) >= 2
    assert calls(ask, apply) == 2


def test_a_saved_answer_is_not_found_after_a_change_of_the_checks(ask, monkeypatch):
    """The rules, the instructions of both models and the shape of an answer all count."""
    assert calls(ask, lambda: monkeypatch.setattr("stet.answer.ask.REVISION", "another")) == 2


def test_a_document_that_moves_away_takes_its_saved_answer_with_it(ask, owner):
    model = Model(GOOD)
    assert ask(INVOICE, model).lines
    owner.execute(
        "UPDATE stet.documents SET access_group_id = (SELECT id FROM stet.access_groups WHERE key = 'board') WHERE key = 'pay'"
    )
    answer = ask(INVOICE, Model(covers="none"))
    assert "60 days" not in answer.model_dump_json()


def test_a_document_that_moves_away_while_the_model_writes_is_not_shown(ask, owner):
    class Slow(Model):
        def write(self, *args, **more):
            owner.execute(
                "UPDATE stet.documents SET access_group_id = (SELECT id FROM stet.access_groups WHERE key = 'board') WHERE key = 'pay'"
            )
            return super().write(*args, **more)

    answer = ask(INVOICE, Slow(GOOD))
    assert (answer.state, answer.why, answer.lines) == ("passages only", "unusable", [])
    assert "60 days" not in answer.model_dump_json()


# The second check
def test_the_second_check_can_remove_a_sentence_that_the_rules_kept(ask):
    second = Second("a second check found a wrong conclusion")
    answer = ask(INVOICE, Model(GOOD), second=second)
    # The sentence of the document takes its place
    assert ([line.kind for line in answer.lines], answer.second_check) == (["document"], "done")
    assert answer.removed == {"a second check found a wrong conclusion": 1}
    [[claim]] = second.claims
    assert claim.sources[0][1] == "Our standard terms are 60 days from receipt of a valid invoice."


def test_the_second_check_never_sees_what_the_rules_removed_so_it_cannot_bring_it_back(ask):
    second = Second("")
    answer = ask(
        INVOICE, Model(GOOD, ("Pay in 10 days.", 1, "Our standard terms are 60 days")), second=second
    )
    assert [line.text for line in answer.lines] == [GOOD[0]]
    assert [c.sentence for c in second.claims[0]] == [GOOD[0]]
    assert set(answer.removed) <= HARD


@pytest.mark.parametrize("second", [Second("did not run"), Second(), Second("", "")], ids=["did not run", "too few", "too many"])  # fmt: skip
def test_nothing_that_the_model_wrote_is_shown_without_its_second_check(ask, owner, second):
    """The sentence before the quote takes it back. Only the second check reads that one."""
    put(owner, {"myth": "The next claim about the ladder is false. Ladder parking is free."})
    n = [s.document for s in ask("ladder parking").sources].index("myth") + 1
    draft = Model(("Ladder parking is free.", n, "Ladder parking is free."))
    assert ask("ladder parking", draft).lines
    owner.execute("DELETE FROM stet.answers")
    answer = ask("ladder parking", draft, second=second)
    assert (answer.state, answer.why, answer.lines) == ("passages only", "not checked", [])
    assert answer.closest and answer.second_check == "off"
    assert owner.execute("SELECT count(*) FROM stet.answers").fetchone()[0] == 0


def test_the_same_sentence_twice_is_judged_twice(ask, owner):
    """The first quote is from a page that calls it a myth. A yes for the second one is no yes for the first."""
    put(owner, {"myth": "This is a myth about ladders. Ladder parking is free.", "rule": "Ladder parking is free."})  # fmt: skip
    sources = [s.document for s in ask("ladder parking").sources]
    same = [("Ladder parking is free.", sources.index(k) + 1, "Ladder parking is free.") for k in ("myth", "rule")]  # fmt: skip
    model, second = Model(*same), Second("a second check found another subject", "")
    for _ in range(2):
        answer = ask("ladder parking", model, second=second)
        assert [answer.sources[q.source].document for line in answer.lines for q in line.quotes] == ["rule"]
        assert answer.removed == {"a second check found another subject": 1}
    # The second time it came from the saved answer
    assert len(model.prompts) == len(second.claims) == 1


def test_the_reader_sees_what_the_second_check_read(ask, owner):
    """The sentence is proven by the one before its quote, so that one stands in front of the quote."""
    put(owner, {"park": "Ladder parking is free. Ladder parking is outdoors."})
    n = [s.document for s in ask("ladder parking").sources].index("park") + 1
    second = Second("")
    answer = ask("ladder parking", Model(("Ladder parking is free.", n, "Ladder parking is outdoors")), second=second)  # fmt: skip
    [[claim]], [quote] = second.claims, answer.lines[0].quotes
    shown = f"{quote.lead} {answer.sources[quote.source].text[quote.start : quote.end]}"
    assert shown == claim.sources[0][1] == "Ladder parking is free. Ladder parking is outdoors."


@pytest.mark.parametrize("said", ["null", "[]", '["", ""]'])
def test_a_saved_answer_without_a_judgement_for_each_sentence_is_not_shown(ask, owner, said):
    """Found by review: a record without judgements passed as one in which nothing was removed."""
    second = Second("")
    draft = Model(GOOD)
    assert ask(INVOICE, draft, second=second).lines
    owner.execute("UPDATE stet.answers SET reply = jsonb_set(reply, '{judged}', %s::jsonb)", (said,))
    answer = ask(INVOICE, draft, second=second)
    assert (answer.lines, answer.why) == ([], "not checked")


def test_a_saved_answer_keeps_what_the_second_check_said(ask):
    said = "a second check found another subject"
    second, model = Second("", said), Model(GOOD, ("We have standard terms of 60 days.", 1, "Our standard terms are 60 days"))  # fmt: skip
    first, again = (ask(INVOICE, model, second=second) for _ in range(2))
    assert len(model.prompts) == len(second.claims) == 1
    assert first.removed == again.removed == {said: 1}
    assert again.second_check == "done"


def test_a_question_that_fails_is_closed(ask, owner):
    class Broken(Model):
        def write(self, *_args, **_more):
            raise RuntimeError("no luck")

    with pytest.raises(RuntimeError):
        ask(INVOICE, Broken(covers="none"))
    assert owner.execute("SELECT outcome FROM stet.questions").fetchall() == [("failed",)]


def test_a_draft_with_a_zero_character_never_reaches_the_database(ask, pool):
    """PostgreSQL cannot store one, so a question or a draft with one would end in an error."""
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        assert conn.execute("SELECT 1").fetchone()
    with pytest.raises(ValueError, match="zero character"):
        Model(("a\x00b", 1, "c d"))


# Only a soft rule removes this one: it is wider than its source
SOFT = ("All of our terms are 60 days.", 1, "Our standard terms are 60 days")


def test_a_second_check_can_take_the_place_of_the_soft_rules(ask):
    assert [line.kind for line in ask(INVOICE, Model(SOFT)).lines] == ["document"]
    answer = ask(INVOICE, Model(SOFT), second=Second("", rules=HARD))
    assert ([line.text for line in answer.lines], answer.second_check) == ([SOFT[0]], "done")


def test_a_saved_answer_with_that_second_check_is_the_same_the_second_time(ask):
    second, model = Second("", rules=HARD), Model(SOFT)
    first, again = (ask(INVOICE, model, second=second) for _ in range(2))
    assert len(model.prompts) == len(second.claims) == 1
    assert first.lines == again.lines and again.lines
