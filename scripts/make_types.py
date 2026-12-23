"""Writes the TypeScript types of the API from the Python models, so the page and the server cannot disagree.

uv run python scripts/make_types.py
"""

from pathlib import Path

from pydantic.json_schema import models_json_schema

from stet.answer.ask import Answer
from stet.api.app import DocumentText, People, SourceSummary

TARGET = Path(__file__).resolve().parents[1] / "web/src/types.ts"


def kind(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[1]
    if "enum" in schema:
        return " | ".join(f'"{v}"' for v in schema["enum"])
    if "anyOf" in schema:
        return " | ".join(kind(s) for s in schema["anyOf"])
    if schema["type"] == "array":
        inner = kind(schema["items"])
        return f"({inner})[]" if " " in inner else f"{inner}[]"
    if schema["type"] == "object":
        return f"Record<string, {kind(schema['additionalProperties'])}>"
    return {"integer": "number", "string": "string", "boolean": "boolean", "null": "null"}[schema["type"]]


def types() -> str:
    _, schema = models_json_schema(
        [(m, "serialization") for m in (Answer, DocumentText, People, SourceSummary)]
    )
    out = ["// Made by scripts/make_types.py. Do not edit by hand."]
    for name, model in sorted(schema["$defs"].items()):
        fields = "\n".join(f"  {field}: {kind(s)};" for field, s in model["properties"].items())
        out.append(f"export interface {name} {{\n{fields}\n}}")
    return "\n\n".join(out) + "\n"


if __name__ == "__main__":
    TARGET.write_text(types(), "utf-8", newline="\n")
