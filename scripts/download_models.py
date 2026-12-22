"""Downloads the open search models into `models/`. Each one is pinned to an exact revision.

uv run python scripts/download_models.py            the models Stet uses
uv run python scripts/download_models.py --compare  also the ones it was compared with
"""

import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

OUT = Path(__file__).resolve().parents[1] / "models"
ETTIN_HEAD = ["2_Dense/model.safetensors", "3_LayerNorm/model.safetensors", "4_Dense/model.safetensors"]
USED = {
    "granite-small": (
        "onnx-community/granite-embedding-small-english-r2-ONNX",
        "1dc7835ba0",
        ["tokenizer.json", "onnx/model_quantized.onnx", "onnx/model_quantized.onnx_data"],
    ),
    "ettin-32m": (
        "cross-encoder/ettin-reranker-32m-v1",
        "b33e5ceb51",
        ["tokenizer.json", "onnx/model.onnx", *ETTIN_HEAD],
    ),
}
COMPARED = {
    "granite-small-fp32": (
        "onnx-community/granite-embedding-small-english-r2-ONNX",
        "1dc7835ba0",
        ["tokenizer.json", "onnx/model.onnx", "onnx/model.onnx_data"],
    ),
    "bge-small": ("Xenova/bge-small-en-v1.5", "ea104dacec", ["tokenizer.json", "onnx/model.onnx"]),
    "ettin-32m-int8": (
        "cross-encoder/ettin-reranker-32m-v1",
        "b33e5ceb51",
        ["tokenizer.json", "onnx/model_quint8_avx2.onnx", *ETTIN_HEAD],
    ),
    "minilm-l6": ("Xenova/ms-marco-MiniLM-L-6-v2", "a09144355a", ["tokenizer.json", "onnx/model.onnx"]),
}


def main() -> None:
    for name, (repo, revision, files) in (USED | (COMPARED if "--compare" in sys.argv else {})).items():
        for file in files:
            target = OUT / name / Path(file).name if file.startswith("onnx/") else OUT / name / file
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(hf_hub_download(repo, file, revision=revision), target)
        print(name, f"{sum(p.stat().st_size for p in (OUT / name).rglob('*') if p.is_file()) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
