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


def selected_units(repo, owner, source, others, query):
    """Rank current indexed passages, mapping cleaned README hits back to raw Markdown."""
    from .retrieve import terms
    from .index import clean_readme
    import numpy as np

    passages = chunk(source.text)
    if len(passages) <= 1:
        return passages
    words = set(terms(query))
    for other in others:
        words.update(terms(other.text))
    vectors = {}
    if repo is not None:
        for other in others:
            rows = repo._batch([("SELECT model,vector FROM item_vectors WHERE owner_id=? AND item_id=? AND revision_id=?",
                                 (owner, other.ref.source_id, other.ref.revision))])[0]
            for model, blob in rows:
                vectors.setdefault(model, []).append(np.frombuffer(blob, dtype="<f4"))
        rows = repo._batch([("SELECT p.text,v.model,v.vector FROM knowledge_passages p "
                             "JOIN knowledge_sources s USING(owner_id,kind,source_id) "
                             "LEFT JOIN passage_vectors v ON v.owner_id=p.owner_id AND v.passage_id=p.id "
                             "WHERE p.owner_id=? AND p.kind=? AND p.source_id=? AND s.revision=? "
                             "ORDER BY p.ordinal LIMIT 256", (owner, source.ref.kind, source.ref.source_id, source.ref.revision))])[0]
    else:
        rows = []
    def overlap(text):
        return len(words.intersection(text.casefold().split()))
    hits = []
    for text, model, blob in rows:
        vector = np.frombuffer(blob, dtype="<f4") if blob else []
        similarity = max((float(v @ vector) for v in vectors.get(model, []) if len(v) == len(vector)), default=0)
        hits.append((overlap(text) + similarity * 5, text))
    best = sorted(hits, key=lambda hit: -hit[0])[:4]
    def score(p):
        clean = clean_readme(p.text).strip()
        indexed = max((value for value, text in best if clean and (clean in text or text.strip() in clean)), default=0)
        usage = any(w in (p.heading or "").casefold() for w in ("example","usage","mechanism","transaction"))
        return (-(overlap(clean) + indexed + usage), p.start)
    return sorted(passages, key=score)[:3]


def local_context(sources, relations, *, query, anchors, repo=None, owner=None):
    docs = []
    for source in sources[:12]:
        others = [s for s in sources if s is not source and s.ref.source_id in anchors]
        units = selected_units(repo, owner, source, others, query)
        docs.append({"id": source.ref.source_id, "revision": source.ref.revision, "kind": source.ref.kind,
                     "units": [{"start": p.start, "end": p.end, "text": p.text} for p in units]})
    result = run({"operation": "context", "query": query[:1000], "anchors": anchors[:4],
                  "documents": docs, "relationships": relations[:20]})
    return result | {"documents": docs}
