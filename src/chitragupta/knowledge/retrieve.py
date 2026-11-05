"""Passage hybrid retrieval: words (FTS5, any word, BM25) + meaning (passage vectors) + item meaning, fused by RRF.

The item-meaning leg reuses the organizer's one-vector-per-item index, which measured best on the R1 set
(recall@10 0.805); passages add paragraph-level hits inside long READMEs, research extracts, reports and
earlier answers. Each item-vector rank is credited to that item's best passage by meaning. No reranker: S0
measured no gain from MiniLM at 1.4 s per query (plan 16.3). Relevance gating for model context is Prism's job
(``chitragupta.ai.prism``), not this module's.

Isolation: every read is owner-scoped; callers pass the set of live items (current, non-removed) and passages
of any other item are dropped, so removed items and other owners never appear. Notes are never indexed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import threading

from . import index

RRF_K = 60
POOL = 60
FLOOR = 0.50          # the organizer's meaning floor (bge-small, query-instructed): below it is noise
MAX_TERMS = 16
STOP = frozenset((
    "a an and are as at be but by can do does did for from how i if in is it its me my of on or should so that the "
    "their them then there these they this to was what when where which who why will with you your would could "
    "i'm im vs about into than just also has have had been being not no yes our we us he she his her any all some "
    "more most other such only own same too very s t don't dont tell explain please give show").split())
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass
class Hit:
    passage_id: str
    kind: str
    source_id: str
    item_id: str | None
    session_id: str | None
    title: str | None
    heading: str | None
    text: str
    start: int
    end: int
    score: float = 0.0
    legs: set = field(default_factory=set)


def terms(query: str) -> list[str]:
    """Content words of a natural-language query (typo-tolerant search relies on the meaning leg)."""
    seen: dict[str, None] = {}
    for word in _WORD.findall(query.casefold()):
        if len(word) > 2 and word not in STOP:
            seen.setdefault(word, None)
    return list(seen)[:MAX_TERMS]


def fts_expression(query: str) -> str | None:
    words = terms(query)
    return " OR ".join('"' + w.replace('"', '') + '"' for w in words) if words else None


def rrf(rankings: list[list[str]]) -> dict[str, float]:
    score: dict[str, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking):
            score[key] = score.get(key, 0.0) + 1.0 / (RRF_K + rank + 1)
    return score


def _first_items(passages: list[str], passage_item: dict[str, str | None]) -> list[str]:
    seen: dict[str, None] = {}
    for pid in passages:
        item = passage_item.get(pid)
        if item is not None:
            seen.setdefault(item, None)
    return list(seen)


def fuse(lexical: list[str], meaning: list[str], item_meaning: list[str], best_passage: dict[str, str],
         passage_item: dict[str, str | None]) -> list[tuple[str, float]]:
    """Passage ids by fused score, best first.

    Items are ranked by RRF over three item-level legs: the order in which their passages appear by words, by
    passage meaning, and the item-meaning ranking (measured on R1: recall@10 0.803 vs 0.784 for passage-level
    fusion; scripts/s2/retrieval_eval.py). A passage of an item scores its item's score plus a small
    passage-level tiebreak, so an item's best passage comes first. Passages without an item (research evidence
    and reports, Ask answers) score by passage-level RRF of words and meaning."""
    passage_score = rrf([lexical, meaning])
    item_score = rrf([_first_items(lexical, passage_item), _first_items(meaning, passage_item), item_meaning])
    scored: dict[str, float] = {}
    for pid in {*lexical, *meaning, *(best_passage[i] for i in item_meaning if i in best_passage)}:
        item = passage_item.get(pid)
        if item is None:
            scored[pid] = passage_score.get(pid, 0.0)
        else:
            scored[pid] = item_score.get(item, 0.0) + 0.001 * passage_score.get(pid, 0.0)
    return sorted(scored.items(), key=lambda kv: (-kv[1], kv[0]))


def by_item(ranked: list[tuple[str, float]], passage_item: dict[str, str | None]) -> list[tuple[str, str, float]]:
    """(item_id, best passage, score) per item in rank order; passages without an item are skipped."""
    seen, out = set(), []
    for passage_id, score in ranked:
        item = passage_item.get(passage_id)
        if item is None or item in seen:
            continue
        seen.add(item)
        out.append((item, passage_id, score))
    return out


# --- vectors: one matrix per (database, owner, model), rebuilt when the index changes in this process -------------

class _Cache:
    def __init__(self):
        self.lock = threading.Lock()
        self.entries: dict[tuple, tuple[int, list[str], object]] = {}

    def get(self, key, load):
        generation = index.generation()
        with self.lock:
            found = self.entries.get(key)
            if found is not None and found[0] == generation:
                return found[1], found[2]
        ids, matrix = load()
        with self.lock:
            self.entries[key] = (generation, ids, matrix)
        return ids, matrix


_vectors = _Cache()
_items = _Cache()


def _database_key(repo) -> str:
    try:
        return str(repo.connection.execute("PRAGMA database_list").fetchone()[2])
    except Exception:
        return str(id(repo))


def passage_matrix(repo, owner, model):
    import numpy as np
    from ..organize.embedder import from_blob

    def load():
        rows = repo._batch([("SELECT passage_id, vector FROM passage_vectors WHERE owner_id=? AND model=?",
                             (owner, model))])[0]
        if not rows:
            return [], None
        return [r[0] for r in rows], np.stack([from_blob(r[1]) for r in rows])
    return _vectors.get((_database_key(repo), owner, model, "passages"), load)


def item_matrix(repo, owner, model):
    """The organizer's one-vector-per-item index as a matrix, cached until a vector is added or replaced (the
    organizer writes it, so the cache key is a cheap count/latest-write stamp rather than the index generation)."""
    import numpy as np
    from ..organize.embedder import from_blob
    stamp = tuple(repo._batch([("SELECT count(*), max(created_at) FROM item_vectors WHERE owner_id=? AND model=?",
                                (owner, model))])[0][0])

    def load():
        rows = repo._batch([("SELECT item_id, vector FROM item_vectors WHERE owner_id=? AND model=?", (owner, model))])[0]
        if not rows:
            return [], None
        return [r[0] for r in rows], np.stack([from_blob(r[1]) for r in rows])
    return _items.get((_database_key(repo), owner, model, stamp), load)


def search(repo, owner, query: str, *, query_vector=None, model: str | None = None, live: set[str] | None = None,
           exclude_items=(), kinds=None, pool: int = POOL, item_ranking: list[str] | None = None,
           floor: float = FLOOR) -> list[Hit]:
    """Fused passage hits (best first). ``live``: visible item ids (passages of other items are dropped);
    ``kinds``: restrict source kinds; ``item_ranking``: an item-meaning ranking already computed by the caller."""
    import numpy as np
    exclude = set(exclude_items)
    lexical: list[str] = []
    expression = fts_expression(query)
    if expression:
        lexical = [r[0] for r in repo._batch([(
            "SELECT passage_id FROM knowledge_fts WHERE knowledge_fts MATCH ? AND owner_id=? "
            "ORDER BY bm25(knowledge_fts) LIMIT ?", (expression, owner, pool * 2))])[0]]
    meaning: list[str] = []
    if query_vector is not None and model is not None:
        ids, matrix = passage_matrix(repo, owner, model)
        if matrix is not None:
            sims = matrix @ query_vector
            order = np.argsort(-sims)[:pool * 2]
            meaning = [ids[k] for k in order if sims[k] >= floor]
    items_ranked = item_ranking or []
    if query_vector is not None and model is not None and item_ranking is None:
        ids, matrix = item_matrix(repo, owner, model)
        if matrix is not None:
            sims = matrix @ query_vector
            items_ranked = [ids[k] for k in np.argsort(-sims)[:pool * 2]
                            if sims[k] >= floor and (live is None or ids[k] in live)][:pool]
    candidates = set(lexical) | set(meaning)
    rows = _passages(repo, owner, candidates)
    best = _best_passages(repo, owner, items_ranked, meaning)
    rows.update(_passages(repo, owner, set(best.values()) - set(rows)))

    def allowed(p) -> bool:
        if kinds is not None and p["kind"] not in kinds:
            return False
        item = p["item_id"]
        if item is not None and (item in exclude or (live is not None and item not in live)):
            return False
        return True

    keep = {pid for pid, p in rows.items() if allowed(p)}
    ranked = fuse([p for p in lexical if p in keep], [p for p in meaning if p in keep],
                  [i for i in items_ranked if best.get(i) in keep], best,
                  {pid: rows[pid]["item_id"] for pid in keep})
    hits = []
    lexical_set, meaning_set, items_set = set(lexical), set(meaning), set(items_ranked)
    for passage_id, score in ranked[:pool]:
        p = rows[passage_id]
        legs = {name for name, found in (("words", lexical_set), ("meaning", meaning_set)) if passage_id in found}
        if p["item_id"] is not None and best.get(p["item_id"]) == passage_id and p["item_id"] in items_set:
            legs.add("meaning")
        hits.append(Hit(passage_id, p["kind"], p["source_id"], p["item_id"], p["session_id"], p["title"], p["heading"],
                        p["text"], p["start"], p["end"], score, legs))
    return hits


def _passages(repo, owner, ids) -> dict[str, dict]:
    ids = list(ids)
    out = {}
    for start in range(0, len(ids), 200):
        part = ids[start:start + 200]
        marks = ",".join("?" * len(part))
        for r in repo._batch([(
                f"SELECT p.id, p.kind, p.source_id, p.item_id, p.session_id, p.heading, p.text, p.start, p.\"end\", "
                f"s.title FROM knowledge_passages p JOIN knowledge_sources s ON s.owner_id=p.owner_id AND s.kind=p.kind "
                f"AND s.source_id=p.source_id WHERE p.owner_id=? AND p.id IN ({marks})", (owner, *part))])[0]:
            out[r["id"]] = {k: r[k] for k in ("kind", "source_id", "item_id", "session_id", "heading", "text", "start",
                                              "end", "title")}
    return out


def _best_passages(repo, owner, item_ids: list[str], meaning: list[str]) -> dict[str, str]:
    """For each item: its passage ranked highest by meaning, else its first passage of its own text."""
    if not item_ids:
        return {}
    position = {pid: n for n, pid in enumerate(meaning)}
    best: dict[str, tuple[int, str]] = {}
    for start in range(0, len(item_ids), 200):
        part = item_ids[start:start + 200]
        marks = ",".join("?" * len(part))
        for r in repo._batch([(f"SELECT id, item_id, kind, ordinal FROM knowledge_passages WHERE owner_id=? "
                               f"AND kind IN ('post','readme') AND item_id IN ({marks})", (owner, *part))])[0]:
            rank = position.get(r["id"], 10**6 + r["ordinal"])
            if r["item_id"] not in best or rank < best[r["item_id"]][0]:
                best[r["item_id"]] = (rank, r["id"])
    return {item: pid for item, (_, pid) in best.items()}


def excerpt(text: str, query: str, limit: int = 240) -> str:
    """A short window of ``text`` around the first query word it contains (for result snippets)."""
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    lowered = flat.casefold()
    at = min((lowered.find(w) for w in terms(query) if lowered.find(w) >= 0), default=0)
    start = max(0, min(at - limit // 3, len(flat) - limit))
    piece = flat[start:start + limit].strip()
    return ("…" if start else "") + piece + ("…" if start + limit < len(flat) else "")
