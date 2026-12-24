"""The judge with a pretend service. No call leaves this computer."""

import json
from types import SimpleNamespace as Thing

import pytest

from stet.answer.second import Claim
from stet.evaluate.judge import MODEL, MOST, aside, fetch, groups, send

ONE = Claim("Leave starts on Monday.", (("Leave policy", "Leave starts on Monday."),))
ANSWERS = [[ONE, ONE], [ONE]]


class Service:
    """Keeps what was sent, and gives the results that a test prepared."""

    def __init__(self, *replies):
        self.sent, self.replies, self.asked = [], replies, 0
        self.messages = Thing(batches=self)

    def with_options(self, max_retries):
        assert max_retries == 0
        return self

    def create(self, requests):
        self.sent = requests
        return Thing(id="batch-1")

    def retrieve(self, batch):
        self.asked += 1
        return Thing(processing_status="ended" if self.asked > 1 else "in_progress")

    def results(self, batch):
        for request, reply in zip(self.sent, self.replies, strict=True):
            yield Thing(custom_id=request["custom_id"], result=reply)


def said(*support, tokens=(1_000, 200), stop="end_turn"):
    text = json.dumps(
        {"marks": [{"sentence": n, "support": s, "why": "x"} for n, s in enumerate(support, 1)]}
    )
    usage = Thing(input_tokens=tokens[0], output_tokens=tokens[1])
    return Thing(type="succeeded", message=Thing(usage=usage, stop_reason=stop, content=[Thing(type="text", text=text)]))  # fmt: skip


@pytest.fixture
def clean(owner):
    owner.execute("TRUNCATE stet.questions CASCADE")
    return owner


def test_every_sentence_is_marked_at_half_the_price_and_the_calls_are_settled(clean, pool, tmp_path):
    service = Service(said("full", "none"), said("partly"))
    send(service, pool, ANSWERS, 1.0, tmp_path / "batch.json")
    waited = []
    marks, spent = fetch(service, pool, tmp_path / "batch.json", waited.append)
    assert {place: m.support for place, m in marks.items()} == {
        (0, 0): "full",
        (0, 1): "none",
        (1, 0): "partly",
    }
    # 1,000 tokens at $2 and 200 at $10 for a million are 4,000 millionths, and a batch costs half
    assert spent == 2 * 2_000 and len(waited) == 1
    rows = clean.execute("SELECT model, cost, settled_at IS NOT NULL FROM stet.calls").fetchall()
    assert rows == [(MODEL, 2_000, True)] * 2


def test_a_failed_request_or_a_cut_off_reply_gives_no_mark_and_only_the_second_costs(clean, pool, tmp_path):
    service = Service(Thing(type="errored"), said("full", stop="max_tokens"))
    send(service, pool, ANSWERS, 1.0, tmp_path / "batch.json")
    assert fetch(service, pool, tmp_path / "batch.json", lambda _: None) == ({}, 2_000)


@pytest.mark.parametrize("dollars", [0.001, 0, -1, float("nan"), float("inf")])
def test_nothing_is_sent_above_the_amount_that_was_allowed_or_without_one(clean, pool, tmp_path, dollars):
    service = Service()
    with pytest.raises(SystemExit, match="Nothing was sent"):
        send(service, pool, ANSWERS, dollars, tmp_path / "batch.json")
    assert not service.sent and clean.execute("SELECT count(*) FROM stet.calls").fetchone() == (0,)


def test_when_the_day_has_no_room_nothing_is_sent_and_nothing_stays_set_aside(clean, pool, tmp_path):
    before = clean.execute("SELECT day_micros FROM stet.limits").fetchone()
    clean.execute("UPDATE stet.limits SET day_micros = %s", (aside([ONE, ONE]) + 1,))
    try:
        service = Service()
        with pytest.raises(SystemExit, match="limits in the database"):
            send(service, pool, ANSWERS, 1.0, tmp_path / "batch.json")
        assert not service.sent and clean.execute("SELECT count(*) FROM stet.calls").fetchone() == (0,)
    finally:
        clean.execute("UPDATE stet.limits SET day_micros = %s", before)


def test_a_request_stays_inside_the_limit_of_one_question():
    long = Claim("A sentence. " * 20, (("Policy", "Words of a source. " * 60),))
    made = groups([ONE] * 4 + [long] * 3)
    assert [n for group in made for n in group] == list(range(7))
    assert all(aside([([ONE] * 4 + [long] * 3)[n] for n in group]) <= MOST for group in made)


def test_a_sentence_that_is_too_long_for_one_question_does_not_stop_the_others():
    huge = Claim("A sentence.", (("Policy", "Words of a source. " * 400),))
    assert aside([huge]) > MOST
    assert groups([ONE, huge, ONE]) == [[0, 2]]


def test_two_marks_for_one_sentence_are_no_mark(clean, pool, tmp_path):
    twice = said("full", "none")
    text = json.loads(twice.message.content[0].text)
    text["marks"][1]["sentence"] = 1
    twice.message.content[0].text = json.dumps(text)
    service = Service(twice, said("full"))
    send(service, pool, ANSWERS, 1.0, tmp_path / "batch.json")
    assert set(fetch(service, pool, tmp_path / "batch.json", lambda _: None)[0]) == {(1, 0)}


def test_results_that_are_not_complete_are_not_taken(clean, pool, tmp_path):
    """Found by review: the missing marks were lost, and their money stayed set aside."""
    service = Service(said("full", "none"), said("partly"))
    send(service, pool, ANSWERS, 1.0, tmp_path / "batch.json")
    whole = service.sent
    service.sent, service.replies = whole[:1], service.replies[:1]
    with pytest.raises(SystemExit, match="not complete"):
        fetch(service, pool, tmp_path / "batch.json", lambda _: None)
    assert clean.execute("SELECT count(*) FROM stet.calls WHERE settled_at IS NULL").fetchone() == (2,)
