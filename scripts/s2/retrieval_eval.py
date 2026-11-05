"""S2: R1 retrieval acceptance on the production passage search (offline, no provider calls).

    python scripts/s2/retrieval_eval.py [--items 6000]      # prints JSON metrics

Builds a scratch SQLite database with the real 0005/0008 index tables, indexes the invented R1 library with the
production chunker and ``index.embed_text``, embeds with the pinned bge-small model exactly as the app does, and
ranks every R1 question with ``chitragupta.knowledge.retrieve.search`` (the code Home search, Learn and Ask use).
``--items N`` adds invented filler posts (deterministic word salad) up to N items to time search at scale.
Metrics are item-level, as in S0 (plan 16.3): recall@10, precision@5 (capped), nDCG@5.
"""
import argparse
import json
import math
from pathlib import Path
import random
import sqlite3
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
EVAL = ROOT / "tests" / "eval"
MIGRATIONS = ROOT / "src" / "chitragupta" / "migrations"


class Repo:
    """The two methods retrieve.search uses."""

    def __init__(self, connection):
        self.connection = connection

    def _batch(self, steps):
        return [self.connection.execute(sql, args).fetchall() for sql, args in steps]


def schema(db):
    db.executescript("CREATE TABLE items (owner_id TEXT, id TEXT, PRIMARY KEY(owner_id, id));")
    db.executescript("CREATE TABLE item_vectors (owner_id TEXT NOT NULL, item_id TEXT NOT NULL, revision_id TEXT, "
                     "model TEXT, dim INTEGER, vector BLOB, created_at TEXT, PRIMARY KEY(owner_id, item_id));")
    db.executescript((MIGRATIONS / "0008_knowledge_index.sql").read_text())


def cached(embed, texts):
    """Embeddings are deterministic for the pinned model: cache them (ignored tmp/) so reruns take seconds."""
    import hashlib
    import numpy as np
    from chitragupta.organize.embedder import TAG
    key = hashlib.sha256((TAG + "|" + "|".join(texts)).encode()).hexdigest()[:24]
    path = ROOT / "tmp" / "s2" / f"vectors-{key}.npy"
    if path.is_file():
        return np.load(path)
    vectors = embed(texts)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, vectors)
    return vectors


def metrics(ranked, q):
    grades = {r["item"]: r["grade"] for r in q["relevant"]}
    top5, top10 = ranked[:5], ranked[:10]
    dcg = sum((2 ** grades.get(i, 0) - 1) / math.log2(n + 2) for n, i in enumerate(top5))
    ideal = sum((2 ** g - 1) / math.log2(n + 2) for n, g in enumerate(sorted(grades.values(), reverse=True)[:5]))
    return {"recall10": sum(i in grades for i in top10) / len(grades),
            "precision5_capped": sum(i in grades for i in top5) / min(5, len(grades)),
            "ndcg5": dcg / ideal if ideal else 0.0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--items", type=int, default=0)
    args = parser.parse_args()
    import numpy as np
    from chitragupta.knowledge import chunker, index, retrieve
    from chitragupta.organize.embedder import TAG, Embedder, to_blob
    items = {i["id"]: i for i in json.loads((EVAL / "r1_library.json").read_text(encoding="utf-8"))["items"]}
    questions = json.loads((EVAL / "r1_questions.json").read_text(encoding="utf-8"))["questions"]
    embedder = Embedder()
    if embedder.issue():
        raise SystemExit(f"embedder unavailable: {embedder.issue()}")
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    schema(db)
    owner = "owner-eval"
    live = {i: v for i, v in items.items() if v["text"]}
    started = time.perf_counter()
    rows, pieces = [], []
    for item_id, item in live.items():
        title = item.get("author") if item["kind"] == "post" else item.get("name") or item_id
        for ordinal, passage in enumerate(chunker.chunk(item["text"])):
            rows.append((item_id, item["kind"] if item["kind"] == "readme" else "post", ordinal, passage, title))
            pieces.append(index.embed_text(title, passage.heading, passage.text))
    item_vectors = cached(embedder.posts, [v["text"] for v in live.values()])
    passage_vectors = cached(embedder.posts, pieces)
    embed_seconds = time.perf_counter() - started
    for item_id, vector in zip(live, item_vectors):
        db.execute("INSERT INTO item_vectors VALUES (?,?,?,?,?,?,?)", (owner, item_id, "r", TAG, 384, to_blob(vector), ""))
    for (item_id, kind, ordinal, passage, title), vector, body in zip(rows, passage_vectors, pieces):
        if ordinal == 0:
            db.execute("INSERT INTO knowledge_sources VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (owner, kind, item_id, "r", item_id, None, title, 0, TAG, ""))
        pid = index.new_id()
        rowid = db.execute("INSERT INTO knowledge_fts(body, owner_id, passage_id) VALUES (?,?,?)", (body, owner, pid)).lastrowid
        db.execute("INSERT INTO knowledge_passages VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (owner, pid, kind, item_id, ordinal, passage.start, passage.end, passage.heading, passage.text,
                    rowid, item_id, None))
        db.execute("INSERT INTO passage_vectors VALUES (?,?,?,?,?)", (owner, pid, TAG, 384, to_blob(vector)))
    if args.items > len(live):          # invented filler for timing only (word salad from the R1 vocabulary)
        rng = random.Random(7)
        vocab = sorted({w for v in live.values() for w in v["text"].split()})
        for n in range(args.items - len(live)):
            item_id = f"filler-{n:05d}"
            text = " ".join(rng.choice(vocab) for _ in range(rng.randint(20, 120)))
            vector = rng.choice(list(item_vectors)) + np.float32(0.01) * np.asarray(
                [rng.uniform(-1, 1) for _ in range(384)], dtype=np.float32)
            vector = vector / np.linalg.norm(vector)
            db.execute("INSERT INTO item_vectors VALUES (?,?,?,?,?,?,?)", (owner, item_id, "r", TAG, 384, to_blob(vector), ""))
            db.execute("INSERT INTO knowledge_sources VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (owner, "post", item_id, "r", item_id, None, "filler", 1, TAG, ""))
            pid = index.new_id()
            rowid = db.execute("INSERT INTO knowledge_fts(body, owner_id, passage_id) VALUES (?,?,?)", (text, owner, pid)).lastrowid
            db.execute("INSERT INTO knowledge_passages VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (owner, pid, "post", item_id, 0, 0, len(text), None, text, rowid, item_id, None))
            db.execute("INSERT INTO passage_vectors VALUES (?,?,?,?,?)", (owner, pid, TAG, 384, to_blob(vector)))
    db.commit()
    repo = Repo(db)
    all_items = {r[0] for r in db.execute("SELECT item_id FROM item_vectors")}
    results, timings, unanswerable_top = [], [], []
    for q in questions:
        query = q["question"]
        if q["anchor"]:
            query += " " + items[q["anchor"]]["text"][:300]
        qv = embedder.query(query)
        t0 = time.perf_counter()
        hits = retrieve.search(repo, owner, query, query_vector=qv, model=TAG, live=all_items,
                               exclude_items={q["anchor"]} if q["anchor"] else ())
        timings.append((time.perf_counter() - t0) * 1000)
        ranked = [item for item, _, _ in retrieve.by_item([(h.passage_id, h.score) for h in hits],
                                                         {h.passage_id: h.item_id for h in hits})]
        if q["answerable"]:
            results.append(metrics(ranked, q))
        else:
            unanswerable_top.append(round(hits[0].score, 4) if hits else None)
    summary = {m: round(statistics.mean(r[m] for r in results), 3) for m in results[0]}
    timings.sort()
    summary |= {"questions_answerable": len(results), "items": len(all_items),
                "passages": db.execute("SELECT count(*) FROM knowledge_passages").fetchone()[0],
                "search_ms_p50": round(timings[len(timings) // 2], 1),
                "search_ms_p95": round(timings[int(len(timings) * 0.95) - 1], 1),
                "embed_seconds_r1": round(embed_seconds, 1)}
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
