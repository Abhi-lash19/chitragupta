"""Narrow JSON boundary to the local D-82 dependency worker; API pins stay untouched."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from ..contracts import SafeError
from .chunker import chunk

WORKER = Path(__file__).with_name("engine_worker.py")
GROUP = Path(sys.prefix) / "d82-packages"


def ready():
    return (GROUP / "bertopic").is_dir() and (GROUP / "graphrag").is_dir()


def run(payload, *, timeout=120):
    if not ready():
        raise SafeError("embeddings_unavailable")
    data = json.dumps(payload, ensure_ascii=True)
    if len(data) > 16_000_000:
        raise SafeError("context_too_large")
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", ORT_DISABLE_TELEMETRY="1",
               LITELLM_LOCAL_MODEL_COST_MAP="True", DO_NOT_TRACK="1", TOKENIZERS_PARALLELISM="false")
    try:
        # BERTopic imports Numba-backed library functions even with precomputed
        # embeddings. Their compiled-code cache cannot live beside read-only
        # installed packages. Source text/vectors stay on stdin, never in this
        # private, per-call cache; cleanup also runs after failure or timeout.
        with tempfile.TemporaryDirectory(prefix="chitragupta-knowledge-") as cache:
            env["NUMBA_CACHE_DIR"] = cache
            result = subprocess.run([sys.executable, "-B", str(WORKER), str(GROUP)], input=data, text=True,
                                    encoding="utf-8", capture_output=True, timeout=timeout, env=env,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        if result.returncode or len(result.stdout) > 2_000_000:
            raise SafeError("embeddings_unavailable")
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise SafeError("embeddings_unavailable") from None


def local_context(sources, relations, *, query, anchors):
    docs = []
    for source in sources[:12]:
        units = chunk(source.text)[:4]
        docs.append({"id": source.ref.source_id, "revision": source.ref.revision, "kind": source.ref.kind,
                     "units": [{"start": p.start, "end": p.end, "text": p.text} for p in units]})
    return run({"operation": "context", "query": query[:1000], "anchors": anchors[:4],
                "documents": docs, "relationships": relations[:20]})
