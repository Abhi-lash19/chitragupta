"""Standalone local library worker. stdin/stdout JSON only; never configures a provider."""
import contextlib
import importlib.abc
import json
import os
import socket
import sys
import time


def no_network(*args, **kwargs):
    raise RuntimeError("offline_engine")


def fit(data):
    class DisabledProviders(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path, target=None):
            if fullname.split(".")[0] in {"litellm", "sentence_transformers", "transformers", "openai", "torch", "fastembed", "huggingface_hub", "spacy"}:
                raise ModuleNotFoundError("Unused optional model backend disabled in the local topic worker")
    # BERTopic discovers these optional representations during import. They are never
    # used with precomputed embeddings; their imports can download tokenizer assets.
    sys.meta_path.insert(0, DisabledProviders())
    import numpy as np
    from bertopic import BERTopic
    from bertopic.dimensionality import BaseDimensionalityReduction
    from bertopic.cluster import BaseCluster
    from hdbscan import HDBSCAN
    from sklearn.feature_extraction.text import CountVectorizer
    vectors = np.asarray(data["vectors"], dtype=np.float32)
    docs = data["documents"]
    if data["operation"] == "assign":
        model = BERTopic(embedding_model=None, umap_model=BaseDimensionalityReduction(), hdbscan_model=BaseCluster())
        model.topics_ = list(range(len(data["centroids"])))
        model.topic_sizes_ = {i: 3 for i in model.topics_}
        model.topic_embeddings_ = np.asarray(data["centroids"], dtype=np.float32)
        labels, probabilities = model.transform(docs, embeddings=vectors)
        return {"assignments": [{"topic": int(t), "similarity": float(p)} for t, p in zip(labels, probabilities)]}
    model = BERTopic(embedding_model=None, umap_model=BaseDimensionalityReduction(),
                    hdbscan_model=HDBSCAN(min_cluster_size=3, min_samples=2, metric="euclidean",
                                          prediction_data=True, core_dist_n_jobs=1),
                    vectorizer_model=CountVectorizer(stop_words="english", ngram_range=(1, 2)),
                    calculate_probabilities=False, verbose=False)
    labels, _ = model.fit_transform(docs, embeddings=vectors)
    topics = []
    for label in sorted(set(labels) - {-1}):
        positions = [i for i, v in enumerate(labels) if v == label]
        centroid = vectors[positions].mean(axis=0)
        centroid /= max(float(np.linalg.norm(centroid)), 1e-12)
        terms = [t for t, _ in (model.get_topic(label) or [])[:4]]
        topics.append({"label": " · ".join(terms), "positions": positions, "centroid": centroid.tolist()})
    return {"topics": topics, "outliers": [i for i, v in enumerate(labels) if v == -1]}


def context(data):
    from graphrag.data_model.entity import Entity
    from graphrag.data_model.relationship import Relationship
    from graphrag.data_model.text_unit import TextUnit
    from graphrag.query.structured_search.local_search.mixed_context import LocalSearchMixedContext

    class LocalTokenizer:
        # Conservative byte budget, no tokenizer downloads or external providers.
        def encode(self, text):
            return list(text.encode("utf-8"))
        def num_tokens(self, text):
            return len(text.encode("utf-8"))

    entities, units, relations = [], [], []
    for i, doc in enumerate(data["documents"]):
        ids = []
        for j, p in enumerate(doc["units"]):
            uid = f"{doc['id']}:{doc['revision']}:{p['start']}:{p['end']}"
            ids.append(uid)
            units.append(TextUnit(id=uid, short_id=str(len(units) + 1), text=p["text"],
                         entity_ids=[doc["id"]], document_id=doc["id"],
                         attributes={"revision": doc["revision"], "kind": doc["kind"],
                                     "item_id": doc["id"], "text_unit_id": uid,
                                     "start": p["start"], "end": p["end"]}))
        entities.append(Entity(id=doc["id"], short_id=str(i+1), title=doc["id"],
                               type=doc["kind"], description="Saved source", text_unit_ids=ids))
    for i, r in enumerate(data["relationships"]):
        refs = [u.id for u in units if u.document_id in (r["a"], r["b"])]
        relations.append(Relationship(id=f"r{i}", short_id=str(i+1), source=r["a"], target=r["b"],
                                      description=r["sentence"], text_unit_ids=refs))
    # Explicit entity selection: a graph neighborhood starts with known saved-source IDs.
    # No hosted embeddings, vector service, community summaries or model indexing is configured.
    builder = LocalSearchMixedContext(entities=entities, text_units=units, relationships=relations,
                                     entity_text_embeddings=None, text_embedder=None, tokenizer=LocalTokenizer())
    # Passage selection already used the question and counterpart vectors locally.
    # GraphRAG uses the explicit entities here; nonempty search invokes its hosted embedder.
    result = builder.build_context(query="", include_entity_names=data["anchors"],
                                   top_k_mapped_entities=min(12, len(entities)), top_k_relationships=12,
                                   max_context_tokens=14000, community_prop=0, text_unit_prop=0.7,
                                   return_candidate_context=False)
    return {"query": data["query"], "context": result.context_chunks,
            "records": {k: v.fillna("").to_dict(orient="records") for k, v in result.context_records.items()},
            "engine": "Microsoft GraphRAG 3.3.0 LocalSearchMixedContext"}


def main():
    sys.path.insert(0, sys.argv[1])
    # Defense against accidental library downloads/telemetry. No OS isolation claim.
    socket.socket.connect = no_network
    socket.create_connection = no_network
    socket.getaddrinfo = no_network
    started = time.monotonic()
    data = json.loads(sys.stdin.read(16_000_001))
    with contextlib.redirect_stdout(sys.stderr):
        out = fit(data) if data["operation"] in ("fit", "assign") else context(data)
    out["seconds"] = round(time.monotonic() - started, 3)
    if data.get("measure"):
        from importlib.metadata import packages_distributions
        distributions = packages_distributions()
        out["imported_distributions"] = sorted({d for name in sys.modules for d in distributions.get(name.split(".")[0], [])})
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            class Memory(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in
                    ("peak", "working", "peak_page", "page", "peak_nonpage", "nonpage", "pagefile", "peak_pagefile")]
            memory = Memory(); memory.cb = ctypes.sizeof(memory)
            ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            read_memory = ctypes.windll.psapi.GetProcessMemoryInfo
            read_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD]
            read_memory.restype = wintypes.BOOL
            read_memory(handle, ctypes.byref(memory), memory.cb)
            out["peak_rss_bytes"] = memory.peak
        else:
            import resource
            out["peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    print(json.dumps(out, ensure_ascii=True))


if __name__ == "__main__":
    main()
