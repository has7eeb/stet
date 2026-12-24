import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from stet.answer import second
from stet.answer.second import Judged, Judgement
from stet.evaluate.questions import Claim, Right
from stet.ingest.load import load
from stet.ingest.model import Block, Document, Version
from test_search import Fake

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


def test_a_missing_limit_beside_the_sentence_never_counts_as_removed(
    capsys, monkeypatch, world, owner_url, tmp_path
):
    """The original figure stays what it was. What the reader sees beside the sentence has its own name."""
    blocks = [Block(heading="Use", text="A ladder may be 9 metres high. This applies to trained staff only.")]
    blocks.append(Block(heading="Scope", text="This guide applies to staff only."))
    guide = Document(
        key="h", title="H", source="files", access_group="everyone", versions=[Version(blocks=blocks)]
    )
    load(world, "bids", [guide], Fake().passages, "fake")
    case = {
        "document": "h", "version": "Version 1", "title": "H", "heading": "Use", "passage": blocks[0].text,
        "quote": "A ladder may be 9 metres high.", "sentence": "A ladder may be 9 metres high.",
    }  # fmt: skip
    limits = {
        "L1": "This applies to trained staff only.",
        "L2": blocks[1].text,
        "L3": "Never near a power line.",
    }
    cases = [{"id": k, **case, "mark": "partly", "limit": v, "where": "x"} for k, v in limits.items()]
    file = tmp_path / "limits-own.yaml"
    file.write_text(yaml.safe_dump([*cases, {"id": "L4", **case, "mark": "full"}]), "utf-8")
    monkeypatch.setattr(script, "settings", lambda: type("S", (), {"owner_url": script_secret(owner_url)}))
    script.main([str(file)])
    out = json.loads(capsys.readouterr().out)
    assert (out["wrong sentences removed"], out["right sentences kept"]) == ("0 of 3", "1 of 1")
    beside = out["limits beside the sentence"]
    assert beside["removed, or the missing limit stands beside it"] == "2 of 3"
    assert beside["each sentence that leaves a limit out"]["not shown"] == 1
    assert beside["lines beside right sentences"] == 2


def test_a_sentence_without_support_is_a_fault_and_not_a_right_one(tmp_path):
    """Found by review: the word "none" means "no support" for one reader and "no fault" for the other."""
    told = {"sources": {"a": ["Title", "Text."]}, "claims": [
        {"id": str(n), "mark": mark, "sentence": "Text.", "quotes": [["a", "Text."]]}
        for n, mark in enumerate(("full", "partly", "none"))]}  # fmt: skip
    file = tmp_path / "written.json"
    file.write_text(json.dumps(told), "utf-8")
    assert [c.fault for c in script.written(file)] == ["none", "partly", "no support"]


def test_the_file_says_whether_a_claim_is_right_and_not_the_name_of_its_fault():
    right = Right("d", "v", "x")
    names = [("none", True), ("wrong number", False), ("none", False), ("wrong number", True)]
    claims = [Claim(id="1", proof=right, claim="x", supported=s, fault=f) for f, s in names]
    assert [script.fault(c) for c in claims] == ["none", "wrong number", "not supported", "none"]


def test_a_call_without_a_verdict_is_asked_again_alone():
    class Late:
        name, rules, asked = "late", None, 0

        def judge(self, claims, question_id):
            self.asked += 1
            return Judged(None if self.asked == 1 else [Judgement(True)] * len(claims), 0)

    late, cases = Late(), script.own(Path(OWN), "tuning")
    assert "did not run" not in script.by_second(cases, late)
    assert late.asked == len(script.calls(cases)) + 1
