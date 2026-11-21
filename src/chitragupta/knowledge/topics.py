"""Atomic BERTopic generations stored as JSON/centroids, never executable pickle files."""
from __future__ import annotations

import hashlib
import json
import math
import uuid

from ..storage import now
from ..organize import store
from ..organize.embedder import from_blob, TAG
from . import engines, index
from .chunker import chunk

CONFIG = {"engine": "BERTopic", "version": "0.17.4", "embedding": TAG,
          "reduction": "identity", "min_cluster_size": 3, "min_samples": 2,
          "refit_additions": 12, "refit_fraction": 0.2, "assignment_cosine": 0.65}
MAX_DOCUMENTS = 2000
MIN_DOCUMENTS = 12  # smaller libraries remain searchable and usable without forcing clusters


def published(repo, owner):
    rows = repo._batch([("SELECT g.* FROM knowledge_generations g JOIN knowledge_publication p "
                        "ON p.owner_id=g.owner_id AND p.generation_id=g.id WHERE g.owner_id=?", (owner,))])[0]
    if not rows:
        return None
    r = rows[0]
    return {"id": r["id"], "fingerprint": r["fingerprint"], "config": json.loads(r["config_json"]),
            "topics": json.loads(r["topics_json"]), "created_at": r["created_at"]}


def inputs(repo, owner):
    live = store.visible(repo, owner)
    vectors = {r["item_id"]: from_blob(r["vector"]).tolist() for r in repo._batch([
        ("SELECT item_id, revision_id, vector FROM item_vectors WHERE owner_id=? AND model=? ORDER BY item_id",
         (owner, TAG))])[0] if live.get(r["item_id"]) == r["revision_id"]}
    refs = [r for r in index.current_sources(repo, owner).values()
            if r.kind in ("post", "readme") and r.source_id in vectors]
    refs.sort(key=lambda r: r.source_id)
    refs = refs[:MAX_DOCUMENTS]
    docs = []
    for s in index.read_texts(repo, owner, refs):
        passages = chunk(s.text)
        selected = passages[:1]
        selected += [p for p in passages[1:] if any(k in (p.heading or "").lower()
                     for k in ("usage", "example", "quick", "getting started"))][:2]
        text = "\n".join(p.text for p in selected)[:5000]
        if len(text.strip()) < 24:
            continue
        docs.append({"item_id": s.ref.source_id, "revision": s.ref.revision, "text": text,
                     "spans": [{"start": p.start, "end": p.end} for p in selected],
                     "vector": vectors[s.ref.source_id]})
    return docs


def fingerprint(docs):
    return hashlib.sha256(json.dumps([(d["item_id"], d["revision"]) for d in docs]).encode()).hexdigest()


def fit(docs, previous):
    result = engines.run({"operation": "fit", "documents": [d["text"] for d in docs],
                          "vectors": [d["vector"] for d in docs]}, timeout=180)
    out, used = [], set()
    for topic in result["topics"]:
        members = [{k: docs[i][k] for k in ("item_id", "revision", "spans")} for i in topic.pop("positions")]
        ids = {m["item_id"] for m in members}
        matches = []
        for old in (previous or {}).get("topics", []):
            old_ids = {m["item_id"] for m in old["members"]}
            overlap = len(ids & old_ids) / max(1, len(ids | old_ids))
            if old["id"] not in used and overlap >= 0.5:
                matches.append((overlap, old["id"]))
        stable = max(matches)[1] if matches else uuid.uuid4().hex
        used.add(stable)
        out.append(topic | {"id": stable, "members": members, "representatives": sorted(ids)[:3]})
    return out


def refresh(read, write, owner, cancelled):
    if not engines.ready() or cancelled():
        return False
    docs, previous = read(lambda repo: (inputs(repo, owner), published(repo, owner)))
    config_changed = previous and any(previous["config"].get(k) != v for k, v in CONFIG.items())
    if len(docs) < MIN_DOCUMENTS or (previous and previous["fingerprint"] == fingerprint(docs) and not config_changed):
        return False
    old = {m["item_id"]: m["revision"] for m in (previous or {}).get("config", {}).get("fit_documents", [])}
    changed = sum(old.get(d["item_id"]) != d["revision"] for d in docs)
    refit = not previous or config_changed or changed >= min(CONFIG["refit_additions"], max(1, math.ceil(len(old) * CONFIG["refit_fraction"])))
    descriptors = [{k: d[k] for k in ("item_id", "revision", "spans")} for d in docs]
    if refit:
        topics = fit(docs, previous)  # outside the write lock; previous generation still serves
    else:
        topics = json.loads(json.dumps(previous["topics"]))
        current = {d["item_id"]: d["revision"] for d in docs}
        for t in topics:
            t["members"] = [m for m in t["members"] if current.get(m["item_id"]) == m["revision"]]
        assigned = {m["item_id"] for t in topics for m in t["members"]}
        pending = [d for d in docs if d["item_id"] not in assigned]
        if pending and topics:
            result = engines.run({"operation": "assign", "documents": [d["text"] for d in pending],
                                  "vectors": [d["vector"] for d in pending], "centroids": [t["centroid"] for t in topics]})
            for d, assignment in zip(pending, result["assignments"]):
                if assignment["similarity"] >= CONFIG["assignment_cosine"]:
                    topics[assignment["topic"]]["members"].append({k: d[k] for k in ("item_id", "revision", "spans")})
    config = CONFIG | {"documents": descriptors, "fit_documents": descriptors if refit else previous["config"]["fit_documents"]}
    if cancelled():
        return False
    def publish(repo):
        if fingerprint(inputs(repo, owner)) != fingerprint(docs):
            return False
        generation = uuid.uuid4().hex
        repo._batch([("INSERT INTO knowledge_generations VALUES (?,?,?,?,?,?)",
                      (owner, generation, fingerprint(docs), json.dumps(config), json.dumps(topics), now())),
                     ("INSERT INTO knowledge_publication VALUES (?,?) ON CONFLICT(owner_id) "
                      "DO UPDATE SET generation_id=excluded.generation_id", (owner, generation))])
        # All derivatives live in SQLite, so erasure and backup include them. Keep one prior generation for recovery.
        repo._batch([("DELETE FROM knowledge_generations WHERE owner_id=? AND id NOT IN (?,?)",
                      (owner, generation, previous["id"] if previous else generation))])
        return True
    return write(publish)


def view(repo, owner):
    generation = published(repo, owner)
    live = store.visible(repo, owner)
    out = []
    for t in (generation or {}).get("topics", []):
        members = [m for m in t["members"] if live.get(m["item_id"]) == m["revision"]]
        if members:
            out.append({"id": t["id"], "label": t["label"], "items": [m["item_id"] for m in members]})
    return {"generation": generation["id"] if generation else None, "topics": out}
