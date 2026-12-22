"""The two open models that run on our own server: one finds passages by meaning, one puts them in order.

Both run on the processor with ONNX Runtime, so there is no charge for each question and no text leaves the server.
"""

import json
import math
import os
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray
from tokenizers import Padding, Tokenizer, Truncation

MODELS = Path(os.environ.get("STET_MODELS", Path(__file__).resolve().parents[3] / "models"))
Floats = NDArray[np.float32]
# Some models expect a fixed sentence in front of a question. The granite model does not.
QUESTION_PREFIX = {"bge-small": "Represent this sentence for searching relevant passages: "}
erf = np.vectorize(math.erf, otypes=[np.float32])


class _Model:
    """Loads a model folder and runs batches of similar length, which wastes less time on padding."""

    def __init__(self, name: str, max_tokens: int, batch: int = 16) -> None:
        folder = MODELS / name
        self.name, self._batch = name, batch
        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.truncation = Truncation(max_tokens)
        self._tokenizer = tokenizer.compile()
        self._padding = Padding(pad_id=self._tokenizer.token_to_id("[PAD]") or 0)
        options = ort.SessionOptions()
        options.intra_op_num_threads = int(os.environ.get("STET_THREADS", "0"))  # 0 lets the runtime choose
        self._session = ort.InferenceSession(
            str(next(folder.glob("*.onnx"))), options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {i.name for i in self._session.get_inputs()}

    def _run(self, texts: Sequence[str | tuple[str, str]], width: int) -> Floats:
        out = np.zeros((len(texts), width), dtype=np.float32)
        order = sorted(range(len(texts)), key=lambda i: len("".join(texts[i])))
        for start in range(0, len(order), self._batch):
            rows = order[start : start + self._batch]
            encoded = self._tokenizer.encode_batch(
                # Markers such as [SEP] inside a document are read as plain words, never as instructions to the model
                [texts[i] for i in rows],
                padding=self._padding,
                encode_special_tokens=True,
            )
            feed = {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
            }
            result = np.asarray(
                self._session.run(None, {k: v for k, v in feed.items() if k in self._inputs})[0]
            )
            # A language model gives one vector for each token. The first token stands for the whole text.
            out[rows] = result[:, 0] if result.ndim == 3 else result
        return out


class Embedder(_Model):
    """Turns text into 384 numbers. Texts with a similar meaning get similar numbers."""

    size = 384

    def __init__(self, name: str = "granite-small", max_tokens: int = 512) -> None:
        super().__init__(name, max_tokens)

    def passages(self, texts: list[str]) -> Floats:
        vectors = self._run(texts, self.size)
        return (vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)).astype(
            np.float32
        )

    def question(self, text: str) -> Floats:
        return self.passages([QUESTION_PREFIX.get(self.name, "") + text])[0]


def _read_weights(path: Path) -> dict[str, Floats]:
    """The safetensors format: the length of a JSON header, the header, then the raw numbers."""
    data = path.read_bytes()
    start = 8 + int.from_bytes(data[:8], "little")
    header = json.loads(data[8:start])
    header.pop("__metadata__", None)
    return {
        name: np.frombuffer(
            data[start + t["data_offsets"][0] : start + t["data_offsets"][1]], dtype=np.float32
        ).reshape(t["shape"])
        for name, t in header.items()
    }


class Reranker(_Model):
    """Reads the question and a passage together and scores how well the passage answers it.

    More accurate than comparing vectors, but far slower. It only sees the best passages from the first search.
    """

    def __init__(self, name: str = "ettin-32m", max_tokens: int = 512) -> None:
        super().__init__(name, max_tokens)
        parts = [MODELS / name / p / "model.safetensors" for p in ("2_Dense", "3_LayerNorm", "4_Dense")]
        self._head = [_read_weights(p) for p in parts] if parts[0].exists() else None

    def score(self, question: str, passages: list[str]) -> Floats:
        pairs = [(question, p) for p in passages]
        if self._head is None:
            return self._run(pairs, 1)[:, 0]
        # The published ONNX file stops before the last three small layers, so they are applied here.
        dense, norm, final = self._head
        x = self._run(pairs, 384) @ dense["linear.weight"].T
        x = 0.5 * x * (1 + erf(x / math.sqrt(2)))
        x = (x - x.mean(axis=1, keepdims=True)) / np.sqrt(x.var(axis=1, keepdims=True) + 1e-5)
        x = x * norm["norm.weight"] + norm["norm.bias"]
        return (x @ final["linear.weight"].T + final["linear.bias"])[:, 0].astype(np.float32)
