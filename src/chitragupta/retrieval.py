"""Reasoned related items and the knowledge dashboard (Phase 3 M2; lexical/topic baseline for E2).

Every related suggestion names the exact shared evidence: an effective topic or the
same source author of current revisions. Nothing here infers semantic similarity;
empty shelves are omitted rather than padded. Only current, non-removed, same-owner
items are ever returned.
"""
from __future__ import annotations

import json

from .contracts import SafeError

_LIVE = ("EXISTS (SELECT 1 FROM collection_items m WHERE m.owner_id={a}.owner_id AND m.item_id={a}.item_id "
         "AND m.user_removed_at IS NULL)")


def _author(repo, owner, item_id):
    rows = repo._batch([("SELECT r.content_json FROM items i JOIN item_revisions r ON r.owner_id=i.owner_id "
                         "AND r.item_id=i.id AND r.id=i.current_revision_id WHERE i.owner_id=? AND i.id=?",
                         (owner, item_id))])[0]
    if not rows:
        raise SafeError("not_found")
    return (json.loads(rows[0][0]).get("author") or {}).get("author")


def related(repo, owner, item_id, *, limit=10) -> list[dict]:
    """At most ``limit`` (<= 10) other items with their exact shared reasons, strongest first."""
    limit = min(max(int(limit), 1), 10)
    author = _author(repo, owner, item_id)
    shared_topics = repo._batch([(
        "SELECT o.item_id, t.display_name FROM item_topic_memberships s JOIN item_topic_memberships o "
        "ON o.owner_id=s.owner_id AND o.topic_id=s.topic_id AND o.item_id<>s.item_id JOIN topics t "
        "ON t.owner_id=s.owner_id AND t.id=s.topic_id AND t.state='active' JOIN library_entries e "
        f"ON e.owner_id=o.owner_id AND e.item_id=o.item_id WHERE s.owner_id=? AND s.item_id=? AND {_LIVE.format(a='o')} "
        "ORDER BY o.item_id, t.name_key LIMIT 500", (owner, item_id))])[0]
    reasons: dict[str, list[dict]] = {}
    for row in shared_topics:
        reasons.setdefault(row["item_id"], []).append({"kind": "shared_topic", "topic": row["display_name"]})
    if author:
        same = repo._batch([(
            "SELECT i.id FROM items i JOIN item_revisions r ON r.owner_id=i.owner_id AND r.item_id=i.id "
            "AND r.id=i.current_revision_id JOIN library_entries e ON e.owner_id=i.owner_id AND e.item_id=i.id "
            f"WHERE i.owner_id=? AND i.id<>? AND json_extract(r.content_json,'$.author.author')=? "
            f"AND {_LIVE.format(a='e')} ORDER BY i.id LIMIT 50", (owner, item_id, author))])[0]
        for row in same:
            reasons.setdefault(row["id"], []).append({"kind": "same_author", "author_handle": author})
    ranked = sorted(reasons.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:limit]
    return [{"item_id": item, "reasons": why} for item, why in ranked]


def dashboard(repo, owner) -> dict:
    """Shelves with real data only: recent, categories, topics, in-progress (resume)."""
    recent, categories, topics, resume = repo._batch([
        ("SELECT e.item_id FROM library_entries e JOIN collection_items m ON m.owner_id=e.owner_id "
         "AND m.item_id=e.item_id AND m.user_removed_at IS NULL WHERE e.owner_id=? "
         "ORDER BY m.first_seen_at DESC, e.item_id LIMIT 8", (owner,)),
        ("SELECT d.id, d.label, count(DISTINCT x.item_id) n FROM category_definitions d JOIN item_effective_categories x "
         f"ON x.category_id=d.id AND x.owner_id=? WHERE {_LIVE.format(a='x')} GROUP BY d.id ORDER BY n DESC, d.ordinal",
         (owner,)),
        ("SELECT t.id, t.display_name, count(DISTINCT x.item_id) n FROM topics t JOIN item_topic_memberships x "
         f"ON x.owner_id=t.owner_id AND x.topic_id=t.id WHERE t.owner_id=? AND t.state='active' AND {_LIVE.format(a='x')} "
         "GROUP BY t.id ORDER BY n DESC, t.name_key LIMIT 12", (owner,)),
        ("SELECT a.item_id FROM item_annotations a JOIN library_entries e ON e.owner_id=a.owner_id "
         f"AND e.item_id=a.item_id WHERE a.owner_id=? AND a.workflow_state='in_progress' AND {_LIVE.format(a='a')} "
         "ORDER BY a.updated_at DESC, a.item_id LIMIT 8", (owner,))])
    shelves = []
    if recent:
        shelves.append({"kind": "recent", "item_ids": [r[0] for r in recent]})
    if resume:
        shelves.append({"kind": "resume", "item_ids": [r[0] for r in resume]})
    if categories:
        shelves.append({"kind": "categories",
                        "categories": [dict(id=r["id"], label=r["label"], item_count=r["n"]) for r in categories]})
    if topics:
        shelves.append({"kind": "topics",
                        "topics": [dict(id=r["id"], name=r["display_name"], item_count=r["n"]) for r in topics]})
    return {"shelves": shelves}
