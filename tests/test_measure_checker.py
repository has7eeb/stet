import importlib.util
import json
from pathlib import Path

import pytest

from stet.answer import second
from stet.answer.second import Judged, Judgement

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("measure_checker", ROOT / "scripts/measure_checker.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
OWN = str(ROOT / "data/questions/claims-own.yaml")


class Strict:
    """Stands in for a second checker that removes every sentence with "all" in it."""

    name, rules = "strict", None

    def judge(self, claims, question_id):
        return Judged([Judgement(" all " not in c.sentence, "it says all") for c in claims], 0)


def result(capsys, *args):
    script.main([OWN, "tuning", *args])
    return json.loads(capsys.readouterr().out)


def number(text):
    return int(text.split()[0])


def test_it_reports_the_rules_the_second_checker_and_both_on_the_same_claims(capsys, monkeypatch):
    monkeypatch.setattr(second.pkgutil, "resolve_name", lambda _name: Strict)
    out = result(capsys, "--second", "pretend:Strict")
    ways = [out[k] for k in ("rules alone", "second checker alone", "both together")]
    kept = [number(w["right sentences kept"]) for w in ways]
    removed = [number(w["wrong sentences removed"]) for w in ways]
    assert {w["right sentences kept"].split(" of ")[1] for w in ways} == {"111"}
    # Together they can only remove more than each one alone
    assert kept[2] <= min(kept[:2]) and removed[2] >= max(removed[:2])
    assert ways[0]["right sentences kept"] == result(capsys)["right sentences kept"]


def test_a_free_checker_that_did_not_run_gives_no_figures(monkeypatch):
    """Else each claim without a check would count as a wrong one that was found."""
    monkeypatch.setattr(Strict, "judge", lambda *_: Judged(None, 0))
    monkeypatch.setattr(second.pkgutil, "resolve_name", lambda _name: Strict)
    with pytest.raises(SystemExit, match="253 claims were not checked"):
        script.main([OWN, "tuning", "--second", "pretend:Strict"])


def test_written_sentences_can_have_several_quotes(capsys, monkeypatch):
    monkeypatch.setattr(second.pkgutil, "resolve_name", lambda _name: Strict)
    script.main([str(ROOT / "data/questions/written.json"), "--second", "pretend:Strict"])
    out = json.loads(capsys.readouterr().out)
    assert out["both together"]["right sentences kept"].endswith(" of 114")
    assert out["both together"]["wrong sentences removed"].endswith(" of 12")


def test_the_dry_run_needs_no_key_and_no_database(capsys, monkeypatch):
    monkeypatch.setattr(script, "with_paid", lambda *_: pytest.fail("this would cost money"))
    out = result(capsys, "--dry-run")
    assert out["paid calls"] * script.IN_ONE_CALL >= out["claims to judge"] == 253
    assert 0 < out["highest possible cost in dollars"] < 0.3


def test_the_paid_checker_does_not_start_without_an_amount(monkeypatch, app_url):
    monkeypatch.setattr(script, "settings", lambda: type("S", (), {"app_url": script_secret(app_url)}))
    with pytest.raises(SystemExit, match="costs money"):
        script.main([OWN, "tuning", "--second", "paid"])


def script_secret(url):
    return type("Url", (), {"get_secret_value": staticmethod(lambda: url)})


def test_one_call_never_holds_two_claims_about_the_same_source():
    cases = script.own(Path(OWN), "tuning")
    groups = script.calls(cases)
    assert sorted(n for g in groups for n in g) == list(range(len(cases)))
    assert all(len({cases[n].quotes[0][1] for n in g}) == len(g) <= script.IN_ONE_CALL for g in groups)
