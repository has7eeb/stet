"""The open models that run on our own server: one finds passages by meaning, one puts them in order, and one says
whether a source proves a sentence.

They run on the processor with ONNX Runtime, so there is no charge for each question and no text leaves the server.
"""

import os
from collections.abc import Sequence
from pathlib import Path
from threading import Lock

import numpy as np
from numpy.typing import NDArray
from tokenizers import Padding, Tokenizer, Truncation

# The library reports usage to Microsoft unless this is set before it is loaded
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
import onnxruntime as ort

MODELS = Path(os.environ.get("STET_MODELS", Path(__file__).resolve().parents[3] / "models"))
Floats = NDArray[np.float32]
# The loader and the live server must use the same model, so the name is written once
EMBEDDING_MODEL = "arctic-m"
# Both models were trained with a fixed sentence in front of each question, and none in front of a passage
SEARCHING = "Represent this sentence for searching relevant passages: "
QUESTION_PREFIX = {"arctic-m": SEARCHING, "bge-small": SEARCHING}


class _Model:
    """Loads a model folder and runs batches of similar length, which wastes less time on padding."""

    def __init__(self, name: str, max_tokens: int, batch: int = 16) -> None:
        folder = MODELS / name
        self.name, self._batch, self._max = name, batch, max_tokens
        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.truncation = Truncation(max_tokens)
        self._tokenizer = tokenizer.compile()
        self._padding = Padding(pad_id=self._tokenizer.token_to_id("[PAD]") or 0)
        options = ort.SessionOptions()
        options.intra_op_num_threads = int(os.environ.get("STET_THREADS", "0"))  # 0 lets the runtime choose
        # A second file would mean that an older model is still there, and nothing says which one is meant
        [file] = folder.glob("*.onnx")
        self._session = ort.InferenceSession(str(file), options, providers=["CPUExecutionProvider"])
        # One question at a time. Together they would share one processor, so both would be slower and use more memory.
        self._turn = Lock()
        self._inputs = {i.name for i in self._session.get_inputs()}

    def _run(self, texts: Sequence[str | tuple[str, str]], width: int) -> Floats:
        with self._turn:
            return self._run_batches(texts, width)

    def _run_batches(self, texts: Sequence[str | tuple[str, str]], width: int) -> Floats:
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
    """Turns text into a vector, 768 numbers long. Texts with a similar meaning get similar numbers."""

    def __init__(self, name: str = EMBEDDING_MODEL, max_tokens: int = 512, batch: int = 1) -> None:
        super().__init__(name, max_tokens, batch)
        self.size: int = self._session.get_outputs()[0].shape[-1]

    def passages(self, texts: list[str]) -> Floats:
        vectors = self._run(texts, self.size)
        return (vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)).astype(
            np.float32
        )

    def question(self, text: str) -> Floats:
        return self.passages([QUESTION_PREFIX.get(self.name, "") + text])[0]


class Reranker(_Model):
    """Reads the question and a passage together and scores how well the passage answers it.

    More accurate than comparing vectors, but far slower. It only sees the best passages from the first search.
    """

    def __init__(self, name: str = "minilm-l6", max_tokens: int = 512) -> None:
        # One at a time. In a group, short texts are filled up to the longest one, and one processor then does useless
        # work: 40 passages took 2.15 seconds in groups of 16 and take 1.57 alone, with the same scores.
        super().__init__(name, max_tokens, batch=1)

    def score(self, question: str, passages: list[str]) -> Floats:
        return self._run([(question, p) for p in passages], 1)[:, 0]


class Entailment(_Model):
    """Says how sure it is, from 0 to 1, that a source proves a sentence.

    It was trained on pairs of texts that were marked as "follows", "does not follow" or "says the opposite".
    """

    def __init__(self, name: str = "nli-large", max_tokens: int = 512) -> None:
        super().__init__(name, max_tokens, batch=1)

    def proves(self, pairs: list[tuple[str, str]]) -> list[float]:
        scores = self._run(pairs, 3)
        sure = np.exp(scores - scores.max(axis=1, keepdims=True))
        # What did not fit was not read, so it proves nothing
        cut = [
            len(e.ids) >= self._max for e in self._tokenizer.encode_batch(pairs, encode_special_tokens=True)
        ]
        return [0.0 if c else float(s) for c, s in zip(cut, sure[:, 0] / sure.sum(axis=1), strict=True)]
