"""S0: offline retrieval baseline on the invented R1 set (no provider calls).

    python scripts/s0/retrieval_eval.py      # writes tmp/s0/r1-candidates.json and prints metrics

Compares, on the same 300 invented items and 40 questions:
- item:    today's app shape: one window-averaged bge-small vector per item + FTS5 (BM25) over item text, RRF;
- passage: the S2 shape: posts are one passage, READMEs one passage per paragraph; same legs, RRF;
- rerank:  passage RRF top 30, reordered by the FastEmbed cross-encoder Xenova/ms-marco-MiniLM-L-6-v2.
The lexical leg ORs the question's words (the app's literal search ANDs them, which returns nothing for most
natural-language questions); stop words are dropped. Metrics are item-level unless stated.
"""
import ctypes
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
EVAL = ROOT / "tests" / "eval"
OUT = ROOT / "tmp" / "s0"
RERANKER = "Xenova/ms-marco-MiniLM-L-6-v2"
POOL, RRF_K = 30, 60
STOP = set("a an and are as at be but by can do does for from how i if in is it its me my of on or should so "
           "that the their them then there these they this to was what when where which who why will with you your "
           "would could i'm im vs about into than just also".split())


def working_set_mib() -> float:
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", ctypes.c_size_t), ("f", ctypes.c_size_t)]
    from ctypes import wintypes
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    # S7 fix: without these types the 64-bit pseudo-handle was truncated and the call failed, reporting 0.
    kernel32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return counters.PeakWorkingSetSize / 2**20


def words(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2]


def fts(rows):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE t USING fts5(pid UNINDEXED, body)")
    db.executemany("INSERT INTO t VALUES (?, ?)", rows)
    return db


def lexical(db, query, n=50):
    terms = sorted(set(words(query)))
    if not terms:
        return []
    expression = " OR ".join('"' + t + '"' for t in terms)
    return [r[0] for r in db.execute("SELECT pid FROM t WHERE t MATCH ? ORDER BY bm25(t) LIMIT ?", (expression, n))]


def rrf(*rankings):
    score = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking):
            score[key] = score.get(key, 0.0) + 1.0 / (RRF_K + rank + 1)
    return sorted(score, key=lambda k: (-score[k], k))


def dedupe_items(passage_ids):
    seen, out = set(), []
    for pid in passage_ids:
        item = pid.split("#")[0]
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def metrics(ranked_items, q):
    grades = {r["item"]: r["grade"] for r in q["relevant"]}
    top5, top10 = ranked_items[:5], ranked_items[:10]
    dcg = sum((2 ** grades.get(i, 0) - 1) / math.log2(rank + 2) for rank, i in enumerate(top5))
    ideal = sum((2 ** g - 1) / math.log2(rank + 2) for rank, g in enumerate(sorted(grades.values(), reverse=True)[:5]))
    return {"recall10": sum(i in grades for i in top10) / len(grades), "precision5": sum(i in grades for i in top5) / 5,
            "ndcg5": dcg / ideal if ideal else 0.0,
            "precision5_capped": sum(i in grades for i in top5) / min(5, len(grades))}


def main():
    import numpy as np
    from chitragupta.organize.embedder import Embedder
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    items = {i["id"]: i for i in json.loads((EVAL / "r1_library.json").read_text(encoding="utf-8"))["items"]}
    questions = json.loads((EVAL / "r1_questions.json").read_text(encoding="utf-8"))["questions"]
    live = [i for i in items.values() if i["text"]]
    passages = {}
    for item in live:
        parts = item["text"].split("\n\n") if item["kind"] == "readme" else [item["text"]]
        for index, part in enumerate(parts):
            if part.strip():
                passages[f"{item['id']}#{index}" if item["kind"] == "readme" else item["id"]] = part
    embedder = Embedder()
    if embedder.issue():
        raise SystemExit(f"embedder unavailable: {embedder.issue()}")
    started = time.perf_counter()
    item_ids = [i["id"] for i in live]
    item_vectors = embedder.posts([i["text"] for i in live])
    passage_ids = list(passages)
    passage_vectors = embedder.posts([passages[p] for p in passage_ids])
    embed_seconds = time.perf_counter() - started
    item_db = fts([(i["id"], i["text"]) for i in live])
    passage_db = fts(list(passages.items()))
    reranker = TextCrossEncoder(model_name=RERANKER, cache_dir=str(OUT / "models"), threads=2)
    results, candidates, rerank_ms = {"item": [], "passage": [], "rerank": []}, [], []
    abstain = {"answerable": [], "unanswerable": []}
    for q in questions:
        query = q["question"]
        anchor = q["anchor"]
        if anchor:
            query = q["question"] + " " + items[anchor]["text"][:300]
        qv = embedder.query(query)
        drop = {anchor} if anchor else set()
        item_rank = rrf([item_ids[k] for k in np.argsort(-(item_vectors @ qv))[:50]], lexical(item_db, query))
        item_rank = [i for i in item_rank if i not in drop]
        passage_rank = rrf([passage_ids[k] for k in np.argsort(-(passage_vectors @ qv))[:50]], lexical(passage_db, query))
        passage_rank = [p for p in passage_rank if p.split("#")[0] not in drop][:POOL]
        t0 = time.perf_counter()
        scores = list(reranker.rerank(q["question"], [passages[p] for p in passage_rank]))
        rerank_ms.append((time.perf_counter() - t0) * 1000)
        order = sorted(range(len(passage_rank)), key=lambda k: -scores[k])
        reranked = [passage_rank[k] for k in order]
        abstain["answerable" if q["answerable"] else "unanswerable"].append(round(float(max(scores)), 3))
        if q["answerable"]:
            results["item"].append(metrics(item_rank, q))
            results["passage"].append(metrics(dedupe_items(passage_rank), q))
            results["rerank"].append(metrics(dedupe_items(reranked), q))
        candidates.append({"id": q["id"], "question": q["question"], "anchor": anchor, "answerable": q["answerable"],
                           "rerank_top15": [{"pid": reranked[k], "item": reranked[k].split("#")[0],
                                             "score": round(float(scores[order[k]]), 4),
                                             "text": passages[reranked[k]][:700]} for k in range(min(15, len(reranked)))]})
    summary = {name: {m: round(sum(r[m] for r in rows) / len(rows), 3) for m in rows[0]} for name, rows in results.items()}
    summary["rerank_ms"] = {"p50": round(sorted(rerank_ms)[len(rerank_ms) // 2], 1), "max": round(max(rerank_ms), 1),
                            "pairs_per_query": POOL}
    summary["embedding_seconds"] = round(embed_seconds, 1)
    summary["passages"] = len(passages)
    summary["max_rerank_score"] = {k: sorted(v) for k, v in abstain.items()}
    summary["peak_working_set_mib"] = round(working_set_mib())
    (OUT / "r1-candidates.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "r1-retrieval.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
