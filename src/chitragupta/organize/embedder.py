"""Local CPU sentence embeddings for organizing the library (never sent anywhere).

Model choice (measured 2026-11-01, docs/library-map.md): BAAI/bge-small-en-v1.5 through FastEmbed's quantized
ONNX export. Posts are embedded with the model's query instruction; topic descriptions without it. Long posts
(the model reads 512 tokens) are embedded as the mean of word windows. Files are loaded only from the ignored
``tmp/phase3-models`` cache, offline, after their SHA-256 matches the pinned values.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import threading

from ..config_paths import MODELS_VARIABLE, REPO_ROOT, configured
from ..contracts import SafeError

# onnxruntime (imported through fastembed) starts Microsoft's 1DS telemetry, with HTTPS uploads, as soon as it
# is imported on Linux. Nothing about the library may leave this computer, so it is switched off before any
# import can happen; this module is the only path to fastembed/onnxruntime.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

NAME = "BAAI/bge-small-en-v1.5"
TAG = "bge-small-en-v1.5@aa8f8b06"            # stored with every vector: a model change re-embeds
DIM = 384
REPO = "models--Qdrant--bge-small-en-v1.5-onnx-Q"
REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
FILES = {
    "model_optimized.onnx": "51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    "config.json": "13582bcf2effc85b7bf3d3f5532e686bc1c9ce86bb009d10f0ec33cbe92299dd",
    "special_tokens_map.json": "5d5b662e421ea9fac075174bb0688ee0d9431699900b90662acd44b2a350503a",
    "tokenizer_config.json": "0b29c7bfc889e53b36d9dd3e686dd4300f6525110eaa98c76a5dafceb2029f53",
}
QUERY = "Represent this sentence for searching relevant passages: "
MODELS_DIR = configured(MODELS_VARIABLE, REPO_ROOT / "tmp" / "phase3-models")
# Measured: 95% of posts are ≤ 217 tokens and 10 of 620 exceed the model's 512; ~1.3 tokens per word.
WINDOW_WORDS = 350
MAX_WINDOWS = 4
BATCH = 8                 # bounded peak memory on a laptop CPU
THREADS = 2               # background work leaves the other cores to the app and the browser


class Embedder:
    """Lazily loads the pinned model once per process; thread-safe; ``issue()`` names a missing prerequisite."""

    def __init__(self, models_dir: Path = MODELS_DIR):
        self.models_dir = Path(models_dir)
        self._model = None
        self._lock = threading.Lock()

    @property
    def snapshot(self) -> Path:
        return self.models_dir / REPO / "snapshots" / REVISION

    def issue(self) -> str | None:
        try:
            import fastembed  # noqa: F401
            import numpy  # noqa: F401
        except ImportError:
            return "embeddings_unavailable"
        if not all((self.snapshot / name).is_file() for name in FILES):
            return "embedding_model_missing"
        return None

    def _verify(self):
        for name, digest in FILES.items():
            h = hashlib.sha256()
            with open(self.snapshot / name, "rb") as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    h.update(block)
            if h.hexdigest() != digest:
                raise SafeError("embedding_model_mismatch")

    def _load(self):
        with self._lock:
            if self._model is None:
                issue = self.issue()
                if issue:
                    raise SafeError(issue)
                self._verify()
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
                os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
                from fastembed import TextEmbedding
                try:
                    self._model = TextEmbedding(NAME, cache_dir=str(self.models_dir), local_files_only=True,
                                                specific_model_path=str(self.snapshot), threads=THREADS)
                except Exception:
                    raise SafeError("embedding_model_missing") from None
            return self._model

    def _raw(self, texts: list[str]):
        import numpy as np
        model = self._load()
        vectors = np.asarray(list(model.embed(texts, batch_size=BATCH)), dtype=np.float32)
        return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)

    def posts(self, texts: list[str]):
        """One unit vector per post (query-instructed); posts longer than one window are window-averaged."""
        import numpy as np
        pieces, owners = [], []
        for index, text in enumerate(texts):
            words = (text or "").split() or ["(no text)"]
            for start in range(0, min(len(words), WINDOW_WORDS * MAX_WINDOWS), WINDOW_WORDS):
                pieces.append(QUERY + " ".join(words[start:start + WINDOW_WORDS]))
                owners.append(index)
        raw = self._raw(pieces)
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        np.add.at(out, np.asarray(owners), raw)
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)

    def passages(self, texts: list[str]):
        """Topic descriptions (no instruction)."""
        return self._raw([t or " " for t in texts])

    def query(self, text: str):
        """A search box query, embedded like a post so it compares with stored post vectors."""
        return self._raw([QUERY + text])[0]


def to_blob(vector) -> bytes:
    import numpy as np
    return np.asarray(vector, dtype="<f4").tobytes()


def from_blob(blob: bytes):
    import numpy as np
    return np.frombuffer(blob, dtype="<f4")
