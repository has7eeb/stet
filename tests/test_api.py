from datetime import date

import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool
from starlette.requests import Request

from stet.answer.ask import Ask
from stet.api.app import HEADERS, create_app, visitor_code
from stet.search.find import Search
from test_search import Fake, searchable  # noqa: F401

TODAY = date(2026, 12, 22)


@pytest.fixture
def client(pool, owner, searchable):  # noqa: F811
    owner.execute("TRUNCATE stet.questions, stet.calls, stet.answers RESTART IDENTITY")
    owner.execute("UPDATE stet.limits SET visitor_questions = 20, day_questions = 200")
    owner.execute("UPDATE stet.users SET is_demo = key <> 'admin'")
    fake = Fake()
    return TestClient(
        create_app(pool, Ask(pool, Search(fake, fake), fake, today=lambda: TODAY), today=lambda: TODAY)
    )


def ask(client, question="invoice terms", person="priya", workspace="bids", **extra):
    return client.post(
        "/api/ask", json={"person": person, "workspace": workspace, "question": question, **extra}
    )


def test_a_question_gets_passages_with_everything_a_citation_needs(client):
    body = ask(client).json()
    assert body["state"] == "passages only"
    first = body["sources"][0]
    assert first["document"] == "pay"
    assert {"title", "version", "status", "text", "source_name", "synthetic"} <= set(first)


def test_no_score_vector_group_or_database_number_is_returned(client):
    text = ask(client).text + client.get("/api/documents/pay?person=priya&workspace=bids").text
    for word in ("score", "embedding", "vector", "access", "group", "passage_id", '"id"'):
        assert word not in text.lower()


def test_the_same_question_shows_each_person_only_their_own_documents(client):
    assert "44 days" not in ask(client, "plan to pay invoices").text
    assert "44 days" in ask(client, "plan to pay invoices", "marcus").text


def test_hidden_and_missing_give_exactly_the_same_reply(client):
    hidden = client.get("/api/documents/secret?person=priya&workspace=bids")
    missing = client.get("/api/documents/nothing?person=priya&workspace=bids")
    assert (
        (hidden.status_code, hidden.content)
        == (missing.status_code, missing.content)
        == (404, b'{"detail":"Not found"}')
    )
    assert dict(hidden.headers) == dict(missing.headers)
    assert client.get("/api/documents/secret?person=marcus&workspace=bids").status_code == 200


@pytest.mark.parametrize(
    ("person", "workspace"), [("priya", "hr"), ("priya", "nowhere"), ("nobody", "bids"), ("admin", "bids")]
)
def test_an_unknown_person_a_real_account_or_a_closed_workspace_is_not_found(client, person, workspace):
    replies = [
        ask(client, person=person, workspace=workspace),
        client.get(f"/api/sources?person={person}&workspace={workspace}"),
        client.get(f"/api/documents/pay?person={person}&workspace={workspace}"),
    ]
    assert {(r.status_code, r.content) for r in replies} == {(404, b'{"detail":"Not found"}')}


@pytest.mark.parametrize("extra", [{"role": "Finance"}, {"groups": [3]}, {"user_id": 2}])
def test_the_browser_cannot_send_a_role(client, extra):
    assert ask(client, **extra).status_code == 422


@pytest.mark.parametrize("question", ["", "  ", "ab", "x" * 301, "pay\x00me", "one\ntwo"])
def test_a_question_must_be_one_line_of_reasonable_length(client, question):
    assert ask(client, question).status_code == 422


def test_a_long_body_is_refused_before_it_is_read(client):
    assert client.post("/api/ask", content=b"x" * 5000).status_code == 413
    assert client.post("/api/ask", content=iter([b"x"])).status_code == 413


@pytest.mark.parametrize(
    "question", ["'; DROP TABLE stet.users; --", "a & | ! ( ) : *", "\\ % _ $$", "🙂🙂🙂", "the of and"]
)
def test_strange_questions_do_not_break_the_search(client, question):
    assert ask(client, question).status_code == 200


def test_the_daily_limit_gives_a_clear_message(client, owner):
    owner.execute("UPDATE stet.limits SET visitor_questions = 1")
    assert ask(client).status_code == 200
    late = ask(client)
    assert late.status_code == 429
    assert "tomorrow" in late.json()["detail"]


def test_people_are_listed_with_a_clear_notice(client):
    body = client.get("/api/people").json()
    assert "simulated" in body["notice"]
    assert [(p["key"], [w["key"] for w in p["workspaces"]]) for p in body["people"]] == [
        ("priya", ["bids"]),
        ("marcus", ["bids", "hr"]),
    ]


def test_sources_count_only_what_the_person_can_read(client):
    def documents(person):
        [row] = client.get(f"/api/sources?person={person}&workspace=bids").json()
        return row["documents"]

    assert documents("marcus") == documents("priya") + 1


def test_every_reply_carries_the_safety_headers(client):
    for reply in (
        client.get("/api/people"),
        client.get("/nothing"),
        client.post("/api/ask", content=b"x" * 5000),
    ):
        assert {k: reply.headers.get(k) for k in HEADERS} == HEADERS
    policy = HEADERS["Content-Security-Policy"]
    assert "default-src 'none'; script-src 'self';" in policy and "frame-ancestors 'none'" in policy
    assert client.get("/api/people").headers["cache-control"] == "no-store"


def request(host, *forwarded):
    headers = [(b"x-forwarded-for", f.encode()) for f in forwarded]
    return Request({"type": "http", "client": (host, 1), "headers": headers})


def test_a_false_address_sent_by_the_visitor_is_ignored():
    def code(r, proxies, day=TODAY):
        return visitor_code(r, b"secret", proxies, day)

    real = code(request("10.0.0.1", "203.0.113.5"), 1)
    assert code(request("10.0.0.1", "1.1.1.1, 203.0.113.5"), 1) == real
    assert code(request("10.0.0.1", "1.1.1.1", "203.0.113.5"), 1) == real
    assert code(request("203.0.113.5", "1.1.1.1"), 0) == real
    assert code(request("10.0.0.1", "203.0.113.5"), 1, date(2026, 12, 23)) != real
    assert "203.0.113.5" not in real


def test_one_home_with_many_version_6_addresses_counts_once():
    a, b, c = (
        visitor_code(request(h), b"s", 0, TODAY)
        for h in ("2001:db8:1:1::1", "2001:db8:1:1::2", "2001:db8:1:2::1")
    )
    assert a == b != c


def test_the_same_visitor_keeps_the_same_code_after_a_restart(pool, owner, searchable):  # noqa: F811
    owner.execute("TRUNCATE stet.questions, stet.calls")
    owner.execute("UPDATE stet.users SET is_demo = true WHERE key = 'priya'")
    fake = Fake()
    for _ in range(2):
        app = create_app(pool, Ask(pool, Search(fake, fake), fake), secret=b"kept outside the server")
        ask(TestClient(app))
    assert owner.execute("SELECT count(*), count(DISTINCT visitor) FROM stet.questions").fetchone() == (2, 1)


def test_a_database_that_is_too_busy_gives_a_clear_message(app_url, searchable):  # noqa: F811
    fake = Fake()
    with ConnectionPool(app_url, min_size=1, max_size=1, timeout=0.2) as small:
        app = create_app(small, Ask(small, Search(fake, fake), fake))
        # The pool opens its connection in the background. The 0.2 seconds are for the application, not for that
        small.wait()
        with small.connection():
            reply = ask(TestClient(app, raise_server_exceptions=False))
    assert (reply.status_code, reply.json()["detail"]) == (503, "Stet is busy. Please try again in a moment.")
    assert "Content-Security-Policy" in reply.headers


@pytest.mark.parametrize(
    "body",
    [
        '{"person": "priya", "workspace": "bids", "question": "hello \\ud800 there"}',
        '{"person": "\\ud800", "workspace": "bids", "question": "hello there"}',
        '{"person": "priya", "workspace": "bids", "question": NaN}',
        "[" * 1900 + "]" * 1900,
        "{",
    ],
)
def test_broken_input_gets_a_plain_refusal_with_every_safety_header(client, body):
    quiet = TestClient(client.app, raise_server_exceptions=False)
    reply = quiet.post("/api/ask", content=body, headers={"content-type": "application/json"})
    assert reply.status_code == 422
    assert reply.json() == {"detail": "The request is not in the right form"}
    assert {k: reply.headers.get(k) for k in HEADERS} == HEADERS


def test_a_document_name_with_a_zero_character_is_refused(client):
    quiet = TestClient(client.app, raise_server_exceptions=False)
    assert quiet.get("/api/documents/a%00b?person=priya&workspace=bids").status_code == 422


def test_a_fault_in_the_server_says_nothing_and_keeps_the_headers(pool, caplog):
    def broken():
        raise RuntimeError("private detail")

    app = create_app(pool, lambda *_: None)
    app.get("/api/broken")(broken)
    reply = TestClient(app, raise_server_exceptions=False).get("/api/broken")
    assert (reply.status_code, reply.json()) == (500, {"detail": "Something went wrong"})
    assert {k: reply.headers.get(k) for k in HEADERS} == HEADERS
    assert "private detail" in caplog.text


def test_an_old_address_inside_a_new_one_is_still_one_visitor():
    codes = {
        visitor_code(request(a), b"secret", 0, TODAY)
        for a in ("::ffff:203.0.113.5", "203.0.113.5", "::ffff:203.0.113.6")
    }
    assert len(codes) == 2


def test_the_reply_does_not_say_that_someone_else_asked_the_same(client):
    assert "saved" not in ask(client).json()


def test_the_day_of_the_question_can_be_sent_and_must_be_a_real_one(client):
    assert ask(client, on="2025-03-01").json()["on"] == "2025-03-01"
    for wrong in ("yesterday", "2025-02-30", "0001-01-01", "9999-12-31"):
        assert ask(client, on=wrong).status_code == 422


def test_the_document_and_the_answer_say_the_same_about_a_version(client, owner):
    """A link to another document can end a version, also when the version itself says nothing about it."""
    owner.execute(
        "INSERT INTO stet.links (workspace_id, kind, from_document, to_document, passage_id, starts_at, ends_at, from_day)"
        " SELECT 1, 'replaces', a.id, b.id, p.id, 0, 5, '2025-01-01' FROM stet.documents a, stet.documents b, stet.passages p"
        " WHERE a.key = 'note' AND b.key = 'pay' AND p.body LIKE 'Procurement%'"
    )
    source = next(s for s in ask(client).json()["sources"] if s["document"] == "pay")
    [version] = client.get("/api/documents/pay?person=priya&workspace=bids").json()["versions"]
    assert (version["status"], version["reason"]) == (source["status"], source["reason"])
    assert (
        version["reason"]
        == "This ended on 31 December 2024 and was replaced by note, so it does not apply today."
    )
