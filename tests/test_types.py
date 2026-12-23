import importlib.util
import re
from pathlib import Path

from stet.answer.check import HARD
from stet.answer.second import NOT_CONFIRMED, REASONS

ROOT = Path(__file__).resolve().parents[1]


def test_the_page_uses_the_same_types_as_the_server():
    spec = importlib.util.spec_from_file_location("make_types", ROOT / "scripts/make_types.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (ROOT / "web/src/types.ts").read_text("utf-8") == module.types(), "run scripts/make_types.py"


def test_the_page_has_words_for_every_reason_to_remove_a_sentence():
    """Without them the reader would see the short name that the code uses."""
    code = (ROOT / "src/stet/answer/check.py").read_text("utf-8")
    page = (ROOT / "web/src/words.ts").read_text("utf-8").split("const REMOVED")[1].split("};")[0]
    reasons = set(re.findall(r'(?:return|reason =) "(.+)"$', code, re.M))
    assert reasons > HARD, "a hard reason that nothing gives"
    reasons |= {*REASONS.values(), NOT_CONFIRMED}
    assert reasons == set(re.findall(r'^  "(.+?)":', page, re.M))
