"""Downloads the open search models into `models/`.

Each one is pinned to an exact revision, and each file must match its fingerprint in models.sha256.

uv run python scripts/download_models.py            the models Stet uses
uv run python scripts/download_models.py --server   only those that answer questions, for the live server
uv run python scripts/download_models.py --compare  also the ones it was compared with
"""

import hashlib
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "models"
ETTIN_HEAD = ["2_Dense/model.safetensors", "3_LayerNorm/model.safetensors", "4_Dense/model.safetensors"]
SERVER = {
    "arctic-m": (
        "Snowflake/snowflake-arctic-embed-m-v1.5",
        "e58a8f7561",
        ["tokenizer.json", "onnx/model_int8.onnx"],
    ),
    "minilm-l6": ("Xenova/ms-marco-MiniLM-L-6-v2", "a09144355a", ["tokenizer.json", "onnx/model.onnx"]),
}
# It compares sentences when the graph is built, and that happens after a load
LOADING = {
    "bge-small": ("Xenova/bge-small-en-v1.5", "ea104dacec", ["tokenizer.json", "onnx/model.onnx"]),
}
COMPARED = {
    "granite-small": (
        "onnx-community/granite-embedding-small-english-r2-ONNX",
        "1dc7835ba0",
        ["tokenizer.json", "onnx/model_quantized.onnx", "onnx/model_quantized.onnx_data"],
    ),
    "granite-small-fp32": (
        "onnx-community/granite-embedding-small-english-r2-ONNX",
        "1dc7835ba0",
        ["tokenizer.json", "onnx/model.onnx", "onnx/model.onnx_data"],
    ),
    "ettin-32m": (
        "cross-encoder/ettin-reranker-32m-v1",
        "b33e5ceb51",
        ["tokenizer.json", "onnx/model.onnx", *ETTIN_HEAD],
    ),
    "ettin-32m-int8": (
        "cross-encoder/ettin-reranker-32m-v1",
        "b33e5ceb51",
        ["tokenizer.json", "onnx/model_quint8_avx2.onnx", *ETTIN_HEAD],
    ),
    "arctic-s": ("Snowflake/snowflake-arctic-embed-s", "e596f50746", ["tokenizer.json", "onnx/model.onnx"]),
    "gte-small": ("Xenova/gte-small", "5927d1727b", ["tokenizer.json", "onnx/model.onnx"]),
    "e5-small": ("Xenova/e5-small-v2", "02af799852", ["tokenizer.json", "onnx/model.onnx"]),
}


def check(target: Path) -> None:
    known = dict(line.split("  ")[::-1] for line in (HERE / "models.sha256").read_text("utf-8").splitlines())
    with target.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if known[target.relative_to(OUT).as_posix()] != found:
        raise SystemExit(f"{target} is not the file we tested. Delete it and find out why.")


def main() -> None:
    wanted = SERVER if "--server" in sys.argv else SERVER | LOADING
    if "--compare" in sys.argv:
        wanted |= COMPARED
    for name, (repo, revision, files) in wanted.items():
        for file in files:
            target = OUT / name / Path(file).name if file.startswith("onnx/") else OUT / name / file
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(hf_hub_download(repo, file, revision=revision), target)
            check(target)
        print(name, f"{sum(p.stat().st_size for p in (OUT / name).rglob('*') if p.is_file()) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
