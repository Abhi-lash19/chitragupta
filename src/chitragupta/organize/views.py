"""Read views for the topic-first Home: the tree with counts, node pages, the review inbox and hybrid search.

``summaries(ids)`` returns visible item summaries keyed by id (ids outside the collection are omitted).
"""
from __future__ import annotations

import json

from ..contracts import SafeError
from ..search import literal_query
from . import store

PAGE = 25
SORTS = ("newest", "oldest", "best_match", "a_z", "z_a")
RRF_K = 60                 # standard reciprocal-rank-fusion constant
SEARCH_ITEMS = 20
SEARCH_POOL = 50


def _accepted(repo, owner, live, active_ids):
    by_node: dict[str, set[str]] = {}
    rows = repo._batch([("SELECT item_id, node_id FROM item_placements WHERE owner_id=? AND state='accepted'",
                         (owner,))])[0]
    for item, node in rows:
        if item in live and node in active_ids:
            by_node.setdefault(node, set()).add(item)
    return by_node


def _rolled(all_nodes, by_node):
    children: dict[str | None, list[dict]] = {}
    for n in all_nodes:
        children.setdefault(n["parent_id"], []).append(n)
    totals: dict[str, set[str]] = {}

    def walk(node):
        items = set(by_node.get(node["id"], ()))
        for child in children.get(node["id"], ()):
            items |= walk(child)
        totals[node["id"]] = items
        return items

    for root in children.get(None, ()):
        walk(root)
    return children, totals


def _statuses(repo, owner, live):
    counts = {"placed": 0, "review": 0, "unsorted": 0}
    for item, status in repo._batch([("SELECT item_id, status FROM item_organize_state WHERE owner_id=?",
                                      (owner,))])[0]:
        if item in live:
            counts[status] += 1
    return counts


def tree(repo, owner) -> dict:
    all_nodes = store.nodes(repo, owner)
    live = store.visible(repo, owner)
    by_node = _accepted(repo, owner, live, {n["id"] for n in all_nodes})
    children, totals = _rolled(all_nodes, by_node)

    def view(node):
        return {"id": node["id"], "name": node["name"], "description": node["description"], "depth": node["depth"],
                "origin": node["origin"], "version": node["version"], "keywords": node["keywords"],
                "github": node["github"], "item_count": len(totals.get(node["id"], ())),
                "children": [view(c) for c in children.get(node["id"], ())]}

    counts = _statuses(repo, owner, live)
    flat = repo._batch([(
        "SELECT t.id, t.display_name, count(DISTINCT m.item_id) n FROM topics t JOIN item_topic_memberships m "
        "ON m.owner_id=t.owner_id AND m.topic_id=t.id WHERE t.owner_id=? AND t.state='active' GROUP BY t.id "
        "ORDER BY n DESC, t.name_key LIMIT 200", (owner,))])[0]
    members = {}
    if flat:
        for topic, item in repo._batch([("SELECT topic_id, item_id FROM item_topic_memberships WHERE owner_id=?",
                                         (owner,))])[0]:
            if item in live:
                members.setdefault(topic, set()).add(item)
    your_topics = [{"id": r[0], "name": r[1], "item_count": len(members.get(r[0], ()))} for r in flat
                   if members.get(r[0])]
    return {"seeded": bool(all_nodes), "total_items": len(live), "organized_items": sum(counts.values()),
            "placed_items": counts["placed"], "review_count": counts["review"], "unsorted_count": counts["unsorted"],
            "categories": [view(c) for c in children.get(None, ())], "your_topics": your_topics[:24]}


def _path(by_id, node_id) -> list[dict]:
    path = []
    node = by_id.get(node_id)
    while node is not None:
        path.append({"id": node["id"], "name": node["name"]})
        node = by_id.get(node["parent_id"]) if node["parent_id"] else None
    return path[::-1]


def _offset(cursor) -> int:
    if cursor is None:
        return 0
    if not cursor.isdigit() or len(cursor) > 6:
        raise SafeError("invalid_request")
    return int(cursor)


def _titles(repo, owner, live, ids) -> dict[str, str]:
    """Alphabetical sort key: what a post card shows as its heading (your title, else the author), then its text."""
    out = {}
    for start in range(0, len(ids), 200):
        part = ids[start:start + 200]
        marks = ",".join("?" * len(part))
        for r in repo._batch([(
                f"SELECT r.item_id, r.id, a.user_title, json_extract(r.content_json, '$.author.authorName'), "
                f"json_extract(r.content_json, '$.author.author'), substr(json_extract(r.content_json, "
                f"'$.original_text'), 1, 200) FROM item_revisions r LEFT JOIN item_annotations a ON a.owner_id=r.owner_id "
                f"AND a.item_id=r.item_id WHERE r.owner_id=? AND r.item_id IN ({marks})", (owner, *part))])[0]:
            if live.get(r[0]) == r[1]:
                heading = r[2] or r[3] or r[4] or ""
                out[r[0]] = " ".join(f"{heading} {r[5] or ''}".split()).casefold()
    from ..github import store as github
    for item_id in store.github_items(repo, owner, ids):     # a repository card's heading is its full name
        title = repo.annotation(owner, item_id)["user_title"]
        out[item_id] = (title.casefold() + " ") if title else ""
        out[item_id] += github.sort_key(repo, owner, item_id)[1]
    return out


def node_page(repo, owner, node_id, *, sort, cursor, summaries) -> dict:
    if sort not in SORTS:
        raise SafeError("invalid_request")
    all_nodes = store.nodes(repo, owner)
    by_id = {n["id"]: n for n in all_nodes}
    if node_id not in by_id:
        raise SafeError("not_found")
    live = store.visible(repo, owner)
    by_node = _accepted(repo, owner, live, set(by_id))
    children, totals = _rolled(all_nodes, by_node)
    members = totals.get(node_id, set())
    ids = sorted(members)
    best: dict[str, float] = {}
    why: dict[str, list[dict]] = {}
    subtree = {node_id} | {n for n in by_id if node_id in [p["id"] for p in _path(by_id, n)]}
    if ids:
        for r in repo._batch([("SELECT item_id, node_id, origin, reason, score FROM item_placements WHERE owner_id=? "
                               "AND state='accepted'", (owner,))])[0]:
            if r["item_id"] in members and r["node_id"] in subtree:
                best[r["item_id"]] = max(best.get(r["item_id"], -1.0), r["score"] if r["score"] is not None else 1.0)
                why.setdefault(r["item_id"], []).append({"node_id": r["node_id"], "name": by_id[r["node_id"]]["name"],
                                                         "origin": r["origin"], "reason": r["reason"]})
        seen = {r[0]: r[1] or "" for r in repo._batch([(
            "SELECT c.item_id, c.first_seen_at FROM collection_items c WHERE c.owner_id=? AND c.collection_id=?",
            (owner, repo._collection_id(owner)))])[0]}
        from ..github import store as github
        for item_id in store.github_items(repo, owner, ids):    # a repository was saved when it was starred
            seen[item_id] = github.sort_key(repo, owner, item_id)[0]
        if sort == "best_match":
            ids.sort(key=lambda i: (-best.get(i, 0.0), i))
        elif sort in ("a_z", "z_a"):
            titles = _titles(repo, owner, live, ids)
            ids.sort(key=lambda i: (titles.get(i, ""), i), reverse=sort == "z_a")
        else:
            ids.sort(key=lambda i: (seen.get(i, ""), i), reverse=sort == "newest")
    start = _offset(cursor)
    window = ids[start:start + PAGE]
    found = summaries(window)
    node = by_id[node_id]
    return {"node": {"id": node["id"], "name": node["name"], "description": node["description"],
                     "depth": node["depth"], "origin": node["origin"], "version": node["version"],
                     "keywords": node["keywords"], "github": node["github"], "item_count": len(members)},
            "path": _path(by_id, node_id),
            "children": [{"id": c["id"], "name": c["name"], "item_count": len(totals.get(c["id"], ())),
                          "depth": c["depth"]} for c in children.get(node_id, ())],
            "items": [{"item": found[i], "placements": why.get(i, [])} for i in window if i in found],
            "total": len(ids), "next_cursor": str(start + PAGE) if start + PAGE < len(ids) else None}


def review_page(repo, owner, *, status, cursor, summaries) -> dict:
    if status not in ("review", "unsorted"):
        raise SafeError("invalid_request")
    live = store.visible(repo, owner)
    by_id = {n["id"]: n for n in store.nodes(repo, owner)}
    rows = [r for r in repo._batch([("SELECT item_id, best_score, updated_at FROM item_organize_state WHERE owner_id=? "
                                     "AND status=? ORDER BY updated_at DESC, item_id", (owner, status))])[0]
            if r["item_id"] in live]
    start = _offset(cursor)
    window = [r["item_id"] for r in rows[start:start + PAGE]]
    found = summaries(window)
    held = store.placements(repo, owner, window)
    entries = []
    for item in window:
        if item not in found:
            continue
        suggestions = sorted((p for p in held[item] if p["state"] == "suggested" and p["node_id"] in by_id),
                             key=lambda p: -(p["score"] or 0))
        placed = [p for p in held[item] if p["state"] == "accepted" and p["node_id"] in by_id]
        entries.append({"item": found[item],
                        "suggestions": [{"node_id": p["node_id"], "path": _path(by_id, p["node_id"]),
                                         "score": p["score"]} for p in suggestions],
                        "placed": [{"node_id": p["node_id"], "path": _path(by_id, p["node_id"]), "origin": p["origin"],
                                    "reason": p["reason"]} for p in placed]})
    return {"status": status, "items": entries, "total": len(rows),
            "next_cursor": str(start + PAGE) if start + PAGE < len(rows) else None}


def item_view(repo, owner, item_id) -> dict:
    if item_id not in store.visible(repo, owner):
        raise SafeError("not_found")
    by_id = {n["id"]: n for n in store.nodes(repo, owner)}
    state = repo._batch([("SELECT status, decided_by FROM item_organize_state WHERE owner_id=? AND item_id=?",
                          (owner, item_id))])[0]
    rows = store.placements(repo, owner, [item_id])[item_id]

    def entry(p):
        return {"node_id": p["node_id"], "path": _path(by_id, p["node_id"]), "origin": p["origin"],
                "reason": p["reason"], "score": p["score"]}

    active = [p for p in rows if p["node_id"] in by_id]
    return {"status": state[0]["status"] if state else "not_organized",
            "decided_by": state[0]["decided_by"] if state else None,
            "placed": [entry(p) for p in active if p["state"] == "accepted"],
            "suggested": sorted((entry(p) for p in active if p["state"] == "suggested"), key=lambda e: -(e["score"] or 0)),
            "rejected": [entry(p) for p in active if p["state"] == "rejected"]}


def _repo_words(repo, owner, q) -> list[str]:
    """GitHub repositories containing every word of ``q`` (they are not in the post index): matches in the
    name, description or topics first, then README-only matches."""
    from ..github import store as github
    terms = [t.casefold() for t in q.split()]
    strong, weak = [], []
    for r in repo._batch([("SELECT g.item_id, v.metadata_json, v.readme_text FROM github_repos g JOIN "
                           "github_repo_revisions v ON v.owner_id=g.owner_id AND v.id=g.current_revision_id "
                           "WHERE g.owner_id=? ORDER BY g.starred_at DESC, g.item_id", (owner,))])[0]:
        metadata = json.loads(r[1])
        head = " ".join([metadata["full_name"], metadata.get("description") or "", " ".join(metadata.get("topics", []))]).casefold()
        if all(t in head for t in terms):
            strong.append(r[0])
        elif all(t in head or t in github.readme_plain(r[2][:20_000]).casefold() for t in terms):
            weak.append(r[0])
    return (strong + weak)[:SEARCH_POOL]


def search(repo, owner, q, *, embed_query, model, summaries) -> dict:
    """Topics whose name or keywords match, and posts ranked by fusing exact words (FTS5) with meaning."""
    # Validates the query (length, control characters). Exact all-words matching is used for up to 8 words; a
    # longer, natural-language question is answered by the any-word passage index and meaning instead.
    if not isinstance(q, str) or len(q) > 256:
        raise SafeError("invalid_search_query")
    expression = literal_query(q) if len(q.split()) <= 8 else (literal_query(" ".join(q.split()[:8])) and None)
    needle = " ".join(q.split()).casefold()
    tree_view = tree(repo, owner)
    flat = []

    def walk(node, path):
        here = path + [node["name"]]
        if needle in node["name"].casefold() or any(needle in k for k in node["keywords"]):
            flat.append({"id": node["id"], "path": here, "item_count": node["item_count"], "depth": node["depth"]})
        for child in node["children"]:
            walk(child, here)

    for category in tree_view["categories"]:
        walk(category, [])
    live = store.visible(repo, owner)
    words = [r[0] for r in repo._batch([(
        "SELECT e.item_id FROM items_fts f JOIN library_entries e ON e.fts_rowid=f.rowid AND e.owner_id=f.owner_id "
        "AND e.item_id=f.item_id WHERE f.owner_id=? AND items_fts MATCH ? ORDER BY bm25(items_fts) LIMIT ?",
        (owner, expression, SEARCH_POOL))])[0] if r[0] in live] if expression else []
    words = (_repo_words(repo, owner, q) if expression else []) + words
    meaning: list[str] = []
    meaning_used = False
    query_vector = embed_query(q) if embed_query else None
    if query_vector is not None:
        import numpy as np
        from .classifier import FLOOR
        meaning_used = True
        from ..knowledge.retrieve import item_matrix
        ids, matrix = item_matrix(repo, owner, model)          # cached until the organizer writes a vector
        if matrix is not None:
            sims = matrix @ query_vector
            order = np.argsort(-sims)[:SEARCH_POOL * 2]
            meaning = [ids[i] for i in order if sims[i] >= FLOOR and ids[i] in live][:SEARCH_POOL]
    # Passages (S2): any-word and meaning hits inside posts, READMEs, earlier answers and research.
    from ..knowledge import retrieve
    hits = retrieve.search(repo, owner, q, query_vector=query_vector, model=model if query_vector is not None else None,
                           live=set(live), item_ranking=meaning)
    best: dict[str, retrieve.Hit] = {}
    passage_items: list[str] = []
    research: list[dict] = []
    for hit in hits:
        if hit.item_id is not None:
            if hit.item_id not in best:
                best[hit.item_id] = hit
                passage_items.append(hit.item_id)
        elif hit.session_id is not None and len(research) < 6 and all(r["session_id"] != hit.session_id for r in research):
            research.append({"session_id": hit.session_id, "kind": hit.kind, "title": hit.title,
                             "excerpt": retrieve.excerpt(hit.text, q)})
    fused: dict[str, float] = {}
    for ranking in (words, meaning, passage_items):
        for rank, item in enumerate(ranking):
            fused[item] = fused.get(item, 0.0) + 1.0 / (RRF_K + rank + 1)
    ranked = sorted(fused, key=lambda i: (-fused[i], i))[:SEARCH_ITEMS]
    found = summaries(ranked)
    word_set, meaning_set = set(words), set(meaning)

    def passage(item_id):
        hit = best.get(item_id)
        if hit is None or (hit.kind in ("post",) and hit.start == 0 and hit.end >= len(hit.text) and len(hit.text) <= 280):
            return None              # a short post's excerpt already shows the whole text
        return {"kind": hit.kind, "heading": hit.heading, "excerpt": retrieve.excerpt(hit.text, q)}

    return {"query": " ".join(q.split()), "topics": flat[:12], "meaning_used": meaning_used,
            "items": [{"item": found[i], "passage": passage(i),
                       "matched": [m for m, s in (("words", word_set | {k for k, h in best.items() if "words" in h.legs}),
                                                  ("meaning", meaning_set)) if i in s]}
                      for i in ranked if i in found],
            "research": research}


def candidates_of(row) -> list[tuple[str, float]]:
    return [(n, s) for n, s in json.loads(row["candidates_json"])]
