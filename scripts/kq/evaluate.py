"""Knowledge-quality evaluation on a private library copy (owner-approved D-80; offline, no provider calls).

    python scripts/kq/evaluate.py <library copy> <label> [--exclude-run <import run id prefix>]
                                  [--learning "<concept label>"]... [--samples 40]

- Copies the given library (never opened for writing) to ``tmp/kq/<label>/work.sqlite3``. In that work copy only,
  ``--exclude-run`` soft-removes the items one import run created (``user_removed_at``), and every graph table is
  emptied and rebuilt by the *current* code with the stored item vectors (no embedding, no provider).
- Writes ``tmp/kq/<label>/metrics.json`` (aggregates) and ``tmp/kq/<label>/samples.json`` (seeded random edges,
  every discovery and the recommendations, with short quotes for manual judgement). Both stay in ignored ``tmp/``:
  they contain private library text and must never be copied into docs, fixtures or chats beyond short examples.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import shutil
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

GRAPH_TABLES = ("graph_discoveries", "graph_edges", "graph_mentions", "graph_concepts", "graph_sources")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("label")
    parser.add_argument("--exclude-run", default=None)
    parser.add_argument("--learning", action="append", default=[])
    parser.add_argument("--samples", type=int, default=40)
    args = parser.parse_args()

    from chitragupta.knowledge import graph, learning_path
    from chitragupta.library import LibraryRepository
    from chitragupta.organize import store
    from chitragupta.organize.embedder import TAG

    folder = ROOT / "tmp" / "kq" / args.label
    folder.mkdir(parents=True, exist_ok=True)
    work = folder / "work.sqlite3"
    shutil.copyfile(args.source, work)
    if sys.platform == "win32":
        from chitragupta.windows_security import protect_private_path
        protect_private_path(folder)
        protect_private_path(work)
    repo = LibraryRepository(work)
    repo.migrate()                         # the work copy only (0014 clears the derived graph rows anyway)
    owner = repo._batch([("SELECT DISTINCT owner_id FROM items", ())])[0][0][0]
    excluded = 0
    with repo.transaction():
        if args.exclude_run:
            rows = repo._batch([("SELECT DISTINCT item_id FROM import_records WHERE owner_id=? AND run_id LIKE ? "
                                 "AND item_id IS NOT NULL", (owner, args.exclude_run + "%"))])[0]
            for r in rows:
                repo._batch([("UPDATE collection_items SET user_removed_at='2026-11-09T00:00:00Z' WHERE owner_id=? "
                              "AND item_id=?", (owner, r[0]))])
            excluded = len(rows)
        for table in GRAPH_TABLES:
            repo._batch([(f"DELETE FROM {table} WHERE owner_id=?", (owner,))])
        # Feedback, progress and corrections stay: the rebuild must respect them, as in the app.

    def read(fn):
        with repo.snapshot():
            return fn(repo)

    def write_txn(fn):
        with repo.transaction():
            return fn(repo)

    started = time.monotonic()
    result = graph.run_pending(read, write_txn, owner, lambda: False, model=TAG)
    seconds = round(time.monotonic() - started, 1)

    with repo.transaction():
        for label in args.learning:
            found = repo._batch([("SELECT id FROM graph_concepts WHERE owner_id=? AND lower(label)=lower(?) "
                                  "ORDER BY sources DESC LIMIT 1", (owner, label))])[0]
            if found:
                learning_path.set_progress(repo, owner, found[0][0], "learning")

    with repo.snapshot():
        live = store.visible(repo, owner)
        active = graph.active_concepts(repo, owner)
        edges = [dict(r) for r in repo._batch([("SELECT * FROM graph_edges WHERE owner_id=?", (owner,))])[0]]
        per_item: dict[str, int] = {}
        for e in edges:
            per_item[e["item_a"]] = per_item.get(e["item_a"], 0) + 1
            per_item[e["item_b"]] = per_item.get(e["item_b"], 0) + 1
        repeated = total_evidence = 0
        no_concept = 0
        for e in edges:
            shared = json.loads(e["shared_json"])["shared"]
            if not shared:
                no_concept += 1
            quotes = [s.get("quote_a") for s in shared] + [s.get("quote_b") for s in shared]
            total_evidence += len(quotes)
            repeated += len(quotes) - len(set(quotes))
        texts = _texts(repo, owner, live)
        path = learning_path.recommendations(repo, owner)
        discoveries = [dict(r) for r in repo._batch([("SELECT * FROM graph_discoveries WHERE owner_id=?", (owner,))])[0]]
        top = sorted(active.values(), key=lambda c: (-c["sources"], c["label"]))
        metrics = {
            "label": args.label, "excluded_items": excluded, "live_items": len(live), "build_seconds": seconds,
            "processed": result["processed"], "sources": graph.total_sources(repo, owner),
            "active_concepts": len(active),
            "top_concepts": [f"{c['label']} ({c['sources']})" for c in top[:60]],
            "edges": len(edges), "items_with_edges": len(per_item),
            "edges_per_item_median": statistics.median(per_item.values()) if per_item else 0,
            "edges_similarity_only": no_concept,
            "repeated_quote_share": round(repeated / total_evidence, 3) if total_evidence else 0.0,
            "discoveries": len(discoveries),
            "recommendation_basis": path["basis"],
            "recommendations": [r["label"] for r in path["next"]],
        }
        rng = random.Random(20261109)
        sample = rng.sample(edges, min(args.samples, len(edges)))
        samples = {
            "edges": [_edge(e, texts) for e in sorted(sample, key=lambda e: -e["score"])],
            "discoveries": [_edge({**d, "shared_json": d["evidence_json"]}, texts) for d in discoveries],
            "recommendations": [{"label": r["label"], "score": r["score"], **{k: r[k] for k in r if k not in
                                 ("id", "label", "score", "items")},
                                 "items": [texts.get(i["item_id"], "")[:160] for i in r["items"]]}
                                for r in path["next"]],
        }
    repo.close()
    (folder / "metrics.json").write_text(json.dumps(metrics, indent=1, ensure_ascii=False), encoding="utf-8")
    (folder / "samples.json").write_text(json.dumps(samples, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in metrics.items() if k not in ("top_concepts",)}, ensure_ascii=False))


def _texts(repo, owner, live) -> dict[str, str]:
    from chitragupta.knowledge import index
    refs = [r for k, r in index.current_sources(repo, owner).items() if k[0] in ("post", "readme")]
    return {t.ref.item_id: f"[{t.title}] " + " ".join(t.text.split()) for t in index.read_texts(repo, owner, refs)}


def _edge(e: dict, texts: dict) -> dict:
    data = json.loads(e["shared_json"])
    out = {"score": e["score"], "similarity": e.get("similarity") if e.get("similarity") is not None
           else data.get("similarity"),
           "concepts": [s["label"] for s in data["shared"]],
           "a": texts.get(e["item_a"], "")[:240], "b": texts.get(e["item_b"], "")[:240]}
    for key in ("why", "kind", "strength"):
        if key in data:
            out[key] = data[key]
    return out


if __name__ == "__main__":
    main()
