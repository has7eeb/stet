import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_page_uses_the_same_types_as_the_server():
    spec = importlib.util.spec_from_file_location("make_types", ROOT / "scripts/make_types.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (ROOT / "web/src/types.ts").read_text("utf-8") == module.types(), "run scripts/make_types.py"
