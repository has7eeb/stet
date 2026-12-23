"""The start-up code joins everything together, so a mistake there would undo rules that are right elsewhere."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from stet.answer.gateway import Claude
from stet.api import server
from stet.db.session import UnsafeLogin
from stet.models.local import Entailment
from stet.search.find import WrongModel
from stet.settings import Settings
from test_search import Fake, searchable  # noqa: F401

KEY = SecretStr("not-a-key")


class Loaded:
    """Stands in for the model that checks answers. The real one needs 600 MB."""

    name = "local model"


@pytest.fixture
def start(monkeypatch, app_url, searchable):  # noqa: F811
    def run(url=app_url, name="fake", local=Loaded, **values):
        fake = Fake()
        fake.name = name
        monkeypatch.setattr(server, "Embedder", lambda: fake)
        monkeypatch.setattr(server, "Reranker", lambda: fake)
        monkeypatch.setattr(server, "Entailment", local)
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


def test_behind_another_server_a_key_needs_the_secret(start):
    """Without it a visitor would get 20 new questions each time that the server starts again."""
    with pytest.raises(SystemExit, match="STET_VISITOR_SECRET"):
        start(anthropic_key=KEY, proxies=1)
    start(proxies=1)
    start(anthropic_key=KEY, proxies=1, visitor_secret=SecretStr("long random text"))


def test_investigations_are_off_until_somebody_switches_them_on(start):
    assert not start(anthropic_key=KEY)[1]["ask"]._investigations
    assert start(anthropic_key=KEY, investigations=True)[1]["ask"]._investigations


def test_the_second_check_can_be_the_paid_model_or_nothing(start):
    ask = start(anthropic_key=KEY, second_check="paid")[1]["ask"]
    assert ask._second.name == ask._writer.name
    assert start(anthropic_key=KEY, second_check="off")[1]["ask"]._second is None


def test_the_local_model_checks_every_answer_unless_somebody_chooses_otherwise(start):
    """It is loaded only when there are answers to check."""
    assert start(anthropic_key=KEY)[1]["ask"]._second.name.startswith("local model")
    assert start()[1]["ask"]._second is None


def test_it_stops_when_the_files_of_the_local_model_are_missing(start, monkeypatch, tmp_path):
    monkeypatch.setattr("stet.models.local.MODELS", tmp_path)
    with pytest.raises(SystemExit, match=r"shrink_model\.py"):
        start(anthropic_key=KEY, local=Entailment)
