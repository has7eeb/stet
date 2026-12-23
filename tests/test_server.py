"""The start-up code joins everything together, so a mistake there would undo rules that are right elsewhere."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from stet.answer.gateway import Claude
from stet.api import server
from stet.db.session import UnsafeLogin
from stet.search.find import WrongModel
from stet.settings import Settings
from test_search import Fake, searchable  # noqa: F401


@pytest.fixture
def start(monkeypatch, app_url, searchable):  # noqa: F811
    def run(url=app_url, name="fake", **values):
        fake = Fake()
        fake.name = name
        monkeypatch.setattr(server, "Embedder", lambda: fake)
        monkeypatch.setattr(server, "Reranker", lambda: fake)
        made = Settings(_env_file=None, app_url=SecretStr(url) if url else None, **values)  # pyright: ignore[reportCallIssue]
        monkeypatch.setattr(server, "settings", lambda: made)
        seen = {}
        real = server.create_app
        monkeypatch.setattr(server, "create_app", lambda *a, **k: seen.update(ask=a[1], **k) or real(*a, **k))
        return TestClient(server.start()), seen

    return run


def test_it_starts_and_answers(start):
    client, _ = start()
    assert client.get("/api/health").json() == {"status": "ok"}


def test_it_stops_without_a_database_address_with_the_wrong_login_or_the_wrong_model(start, owner_url):
    with pytest.raises(SystemExit):
        start(url=None)
    with pytest.raises(UnsafeLogin):
        start(url=owner_url)
    with pytest.raises(WrongModel):
        start(name="another")


def test_without_a_key_nothing_can_be_paid_for(start):
    assert start()[1]["ask"]._writer is None
    assert isinstance(start(anthropic_key=SecretStr("not-a-key"))[1]["ask"]._writer, Claude)


def test_the_number_of_proxies_and_the_secret_reach_the_application(start):
    """Without the first, every visitor behind Cloud Run would share one limit of 20 questions."""
    _, seen = start(proxies=1, visitor_secret=SecretStr("long random text"))
    assert (seen["proxies"], seen["secret"]) == (1, b"long random text")


def test_the_second_check_and_investigations_are_off_until_somebody_switches_them_on(start):
    ask = start(anthropic_key=SecretStr("not-a-key"))[1]["ask"]
    assert (ask._second, ask._investigations) == (None, False)
    ask = start(anthropic_key=SecretStr("not-a-key"), second_check="paid", investigations=True)[1]["ask"]
    assert (ask._second.name, ask._investigations) == (ask._writer.name, True)


def test_the_local_check_loads_its_model_only_when_there_are_answers_to_check(start, monkeypatch):
    class Loaded:
        name = "local model"

    monkeypatch.setattr(server, "Entailment", Loaded)
    ask = start(anthropic_key=SecretStr("not-a-key"), second_check="local")[1]["ask"]
    assert ask._second.name.startswith("local model")
    assert start(second_check="local")[1]["ask"]._second is None
