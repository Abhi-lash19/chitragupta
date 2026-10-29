"""E2 retrieval evaluation (plan section 8, M8): frozen synthetic queries, labels and lexical baselines.

Offline and deterministic: the invented ``synthetic-620`` corpus is imported into a throwaway SQLite
library; nothing is read from a real export or sent anywhere. Relevance labels are frozen *rules* over
the generator's invented topic phrases (rationale beside each group), not judgements of private data.

Methods measured here: the production search (``fts_and``: every term, bm25) and a relaxed lexical
baseline (``fts_any``: any term, bm25). Embedding candidates are not installed in this environment, so
no hybrid run exists; the recorded conceptual-query baseline is what a later candidate must beat by
>= 0.05 nDCG@5 (E2 threshold) before ``0003e_semantic_cache.sql`` could be justified.

    python scripts/phase3_evaluate.py [--scale 5000]
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from chitragupta.ingestion import parse_export_bytes  # noqa: E402
from chitragupta.library import LibraryRepository  # noqa: E402
from chitragupta.retrieval import related  # noqa: E402
from tests import synthetic620  # noqa: E402

OWNER = "e2-synthetic"
# Declared neighbours earn label 1 (partially relevant): same problem area, different technique.
NEIGHBOURS = {
    "SQLite full-text search": ("retrieval evaluation", "vector indexes"),
    "vector indexes": ("SQLite full-text search", "retrieval evaluation"),
    "prompt caching": ("edge caching",),
    "edge caching": ("prompt caching",),
    "property-based testing": ("fuzzing parsers",),
    "fuzzing parsers": ("property-based testing",),
    "zero-downtime migrations": ("Postgres logical replication",),
    "local-first sync": ("Postgres logical replication",),
}
# (group, query, gold phrase). Exact: the topic name or a planted token as typed (lexical should win).
# Conceptual: a paraphrase sharing no content word with its gold topic (what embeddings would add).
# Sparse/conflicting: few or contested matches (planted rare tokens, disputed/unverified claims).
QUERIES = (
    *(("exact", t, t) for t in ("SQLite full-text search", "Rust async runtimes", "prompt caching",
                                "TypeScript generics", "CSS container queries", "WebAssembly sandboxes",
                                "property-based testing", "terminal UIs")),
    ("exact", "zephyrquill", "zephyrquill"), ("exact", "quokkadb", "quokkadb"),
    ("conceptual", "searching text stored inside an embedded database", "SQLite full-text search"),
    ("conceptual", "reusing model context to cut repeated cost", "prompt caching"),
    ("conceptual", "layouts that adapt to the size of their parent box", "CSS container queries"),
    ("conceptual", "running untrusted code safely in the browser", "WebAssembly sandboxes"),
    ("conceptual", "random generated inputs that check invariants", "property-based testing"),
    ("conceptual", "changing a schema while users stay online", "zero-downtime migrations"),
    ("conceptual", "making pages usable with screen readers", "accessibility audits"),
    ("conceptual", "reproducible artifacts from identical sources", "deterministic builds"),
    ("conceptual", "apps that keep working offline and merge later", "local-first sync"),
    ("conceptual", "nearest neighbour lookup over embeddings", "vector indexes"),
    ("sparse", "zephyrquill quokkadb", "zephyrquill"),
    ("sparse", "unverified result", "the result is unverified"),
    ("sparse", "disputes the conclusion", "disputes the conclusion"),
    ("sparse", "fails on very large inputs", "fails on very large inputs"),
    ("sparse", "opinion rather than measured evidence", "opinion rather than measured evidence"),
    ("sparse", "speed-up setup not described", "the setup is not described"),
    ("sparse", "quokkadb benchmark", "quokkadb"),
    ("sparse", "observability budgets rollback plan", "observability budgets"),
    ("sparse", "Postgres logical replication caveats", "Postgres logical replication"),
    ("sparse", "compiler error messages fuzzing", "compiler error messages"),
)


def label(text: str, gold: str) -> int:
    low = text.casefold()
    if gold.casefold() in low:
        return 2
    return 1 if any(n.casefold() in low for n in NEIGHBOURS.get(gold, ())) else 0


def ndcg_at(ranked: list[int], all_labels: list[int], k: int = 5) -> float:
    """nDCG@k with gains 2^rel - 1; the ideal ranking uses every labelled item in the corpus."""
    dcg = sum((2 ** rel - 1) / math.log2(i + 2) for i, rel in enumerate(ranked[:k]))
    ideal = sorted(all_labels, reverse=True)[:k]
    best = sum((2 ** rel - 1) / math.log2(i + 2) for i, rel in enumerate(ideal))
    return dcg / best if best else 0.0


def fts(repo, query: str, mode: str, limit: int = 20) -> list[str]:
    terms = ['"' + t.replace('"', '""') + '"' for t in query.split()]
    expression = (" AND " if mode == "fts_and" else " OR ").join(terms)
    rows = repo.connection.execute(
        "SELECT f.item_id FROM items_fts f JOIN items i ON i.owner_id=f.owner_id AND i.id=f.item_id "
        "AND i.current_revision_id=f.revision_id WHERE items_fts MATCH ? AND f.owner_id=? "
        # Ties (e.g. the corpus's duplicate body) break on the generator's stable external ID, not the
        # per-import item ID, so the frozen numbers are reproducible.
        "ORDER BY bm25(items_fts), i.external_id LIMIT ?", (expression, OWNER, limit)).fetchall()
    return [r[0] for r in rows]


def corpus(repo) -> dict[str, str]:
    rows = repo.connection.execute(
        "SELECT i.id, r.content_json FROM items i JOIN item_revisions r ON r.owner_id=i.owner_id "
        "AND r.id=i.current_revision_id WHERE i.owner_id=? ORDER BY i.external_id", (OWNER,)).fetchall()
    return {r[0]: json.loads(r[1]).get("original_text") or "" for r in rows}


def load(repo, scale: int) -> None:
    seeds = range(synthetic620.SEED, synthetic620.SEED + max(1, math.ceil(scale / 620)))
    for seed in seeds:
        payload = synthetic620.export_payload(seed)
        repo.commit_export(parse_export_bytes(json.dumps(payload).encode()), owner_id=OWNER)


def pairs(texts: dict[str, str]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """15 related (same single topic) and 15 unrelated (no topic in common) short-body pairs."""
    # ``texts`` is in stable external-ID order; item IDs differ per import, so they never decide the order.
    topics = {i: {t for t in synthetic620.TOPICS if t.casefold() in s.casefold()} for i, s in texts.items()}
    single = [i for i, t in topics.items() if len(t) == 1]
    position = {i: n for n, i in enumerate(single)}
    by_topic: dict[str, list[str]] = {}
    for i in single:
        by_topic.setdefault(next(iter(topics[i])), []).append(i)
    rel = [(ids[0], ids[1]) for _, ids in sorted(by_topic.items()) if len(ids) >= 2][:15]
    unrel, used = [], set()
    for a in single:
        for b in single:
            if len(unrel) == 15:
                break
            if position[a] < position[b] and not topics[a] & topics[b] and a not in used and b not in used:
                unrel.append((a, b))
                used |= {a, b}
    return rel, unrel


def evaluate(scale: int = 620, repeats: int = 5) -> dict:
    with tempfile.TemporaryDirectory() as temp:
        if os.name == "nt":
            from chitragupta.windows_security import protect_private_path
            protect_private_path(Path(temp))
        repo = LibraryRepository(Path(temp) / "e2.sqlite3")
        try:
            repo.migrate()
            load(repo, scale)
            texts = corpus(repo)
            result = {"items": len(texts), "queries": len(QUERIES), "methods": {}}
            for method in ("fts_and", "fts_any"):
                per_group: dict[str, list[float]] = {}
                exact_top1, latencies = [], []
                for group, query, gold in QUERIES:
                    labels = {i: label(t, gold) for i, t in texts.items()}
                    for _ in range(repeats):
                        start = time.perf_counter()
                        ranked = fts(repo, query, method)
                        latencies.append(time.perf_counter() - start)
                    score = ndcg_at([labels[i] for i in ranked], list(labels.values()))
                    per_group.setdefault(group, []).append(score)
                    if group == "exact":
                        exact_top1.append(bool(ranked) and labels[ranked[0]] == 2)
                latencies.sort()
                result["methods"][method] = {
                    **{f"ndcg5_{g}": round(sum(v) / len(v), 4) for g, v in per_group.items()},
                    "exact_top1": round(sum(exact_top1) / len(exact_top1), 4),
                    "p95_ms": round(latencies[int(0.95 * (len(latencies) - 1))] * 1000, 2)}
            rel, unrel = pairs(texts)
            suggested = lambda a, b: b in {r["item_id"] for r in related(repo, OWNER, a, limit=10)}
            result["pairs"] = {"related": len(rel), "unrelated": len(unrel),
                               "related_found": sum(suggested(a, b) for a, b in rel),
                               "unrelated_false_suggestions": sum(suggested(a, b) for a, b in unrel)}
            return result
        finally:
            repo.close()


if __name__ == "__main__":
    size = int(sys.argv[sys.argv.index("--scale") + 1]) if "--scale" in sys.argv else 620
    print(json.dumps(evaluate(size), indent=2, sort_keys=True))
