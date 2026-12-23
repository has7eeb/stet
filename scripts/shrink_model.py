"""Makes the small copy of the model that checks sentences, in `models/nli-large/`.

The official file holds each weight in 4 bytes and has 1,742 MB. Here each weight gets 1 byte, and each group of 32
weights gets its own scale, so one large weight does not blur the others. The small file that the same page offers
has one scale for a whole table. It was measured too, and it is much worse (docs/answer-checks.md).

The weights go into a file of their own. The server then maps that file into memory and does not copy it, which
halves the memory that it needs while it starts.

uv run --no-project --with onnx==1.24.0 --with onnx-ir==1.2.0 --with onnxruntime==1.32.0 \\
  --with huggingface-hub==2.8.0 python scripts/shrink_model.py
"""

import shutil

import numpy as np
import onnx
from huggingface_hub import hf_hub_download
from onnx import TensorProto, helper, numpy_helper
from onnxruntime.quantization.matmul_nbits_quantizer import DefaultWeightOnlyQuantConfig, MatMulNBitsQuantizer

from download_models import OUT, check

# Laurer and others, MIT licence. Trained on MultiNLI, FEVER, ANLI, LingNLI and WANLI.
OFFICIAL = "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli"
REVISION = "b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7"
FOLDER = OUT / "nli-large"
FILES = ("model.onnx", "model.onnx_data", "tokenizer.json")
WORDS = "deberta.embeddings.word_embeddings.weight"


def shrink_words(graph: onnx.GraphProto) -> None:
    """The table of words is not part of a multiplication, so the library leaves it alone. Each word gets one scale."""
    table = next(t for t in graph.initializer if t.name == WORDS)
    weights = numpy_helper.to_array(table)
    scale = np.maximum(np.abs(weights).max(axis=1, keepdims=True), 1e-9) / 127
    small = np.clip(np.rint(weights / scale), -127, 127).astype(np.int8)
    graph.initializer.remove(table)
    graph.initializer.extend(
        [
            numpy_helper.from_array(small, "words"),
            numpy_helper.from_array(scale.astype(np.float32), "scales"),
        ]
    )
    [(place, look_up)] = [(n, node) for n, node in enumerate(graph.node) if WORDS in node.input]
    ids, out = look_up.input[1], look_up.output[0]
    graph.node.remove(look_up)
    for n, node in enumerate(
        [
            helper.make_node("Gather", ["words", ids], ["word"], axis=0),
            helper.make_node("Gather", ["scales", ids], ["scale"], axis=0),
            helper.make_node("Cast", ["word"], ["word_as_float"], to=TensorProto.FLOAT),
            helper.make_node("Mul", ["word_as_float", "scale"], [out]),
        ]
    ):
        graph.node.insert(place + n, node)


def main() -> None:
    if not all((FOLDER / file).exists() for file in FILES):
        FOLDER.mkdir(parents=True, exist_ok=True)
        official = onnx.load(hf_hub_download(OFFICIAL, "onnx/model.onnx", revision=REVISION))
        config = DefaultWeightOnlyQuantConfig(block_size=32, is_symmetric=False, accuracy_level=4, bits=8)
        quantizer = MatMulNBitsQuantizer(official, algo_config=config)
        quantizer.process()
        model = quantizer.model.model
        shrink_words(model.graph)
        onnx.save_model(
            model,
            str(FOLDER / "model.onnx"),
            save_as_external_data=True,
            location="model.onnx_data",
            size_threshold=1024,
        )
        shutil.copyfile(
            hf_hub_download(OFFICIAL, "tokenizer.json", revision=REVISION), FOLDER / "tokenizer.json"
        )
    for file in FILES:
        check(FOLDER / file)
    print("nli-large", f"{sum((FOLDER / f).stat().st_size for f in FILES) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
