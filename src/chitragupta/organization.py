"""Categories, stable topics and effective labels (Phase 3 M2; invariants I3, P3-05).

Effective values are computed once, here, inside the caller's transaction:
manual choices win (an explicit empty/null override included); otherwise the
suggestion of the item's *current* card applies, and only if that card was made
from the item's current revision. Manual topic strings in annotations are never
rewritten by renames: they resolve through stable topic identities and aliases.
"""
from __future__ import annotations

import json
import unicodedata
from uuid import uuid4

from .contracts import SafeError, canonical
from .storage import now

CATEGORIES = ("technology", "science", "business_economics", "politics_policy", "career_learning", "other")
INTENTS = ("learn", "research", "try", "opportunity", "reference")


def topic_name(value) -> tuple[str, str]:
    """(display, key): NFC, trimmed, single-spaced, 1..40 characters, no control characters."""
    if not isinstance(value, str):
        raise SafeError("invalid_request")
    display = " ".join(unicodedata.normalize("NFC", value).split())
    # Format characters (ZWJ emoji sequences, soft hyphens) are legitimate Phase 2 topic text.
    if not 1 <= len(display) <= 40 or any(unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn") for c in display):
        raise SafeError("invalid_request")
    return display, display.casefold()


def _key_or_none(name):
    try:
        return topic_name(name)[1]
    except SafeError:
        return None


def _lookup(repo, owner, key):
    rows = repo._batch([
        ("SELECT * FROM topics WHERE owner_id=? AND name_key=?", (owner, key)),
        ("SELECT t.* FROM topic_aliases a JOIN topics t ON t.owner_id=a.owner_id AND t.id=a.topic_id "
         "WHERE a.owner_id=? AND a.name_key=?", (owner, key))])
    return (rows[0] or rows[1] or [None])[0]


def _ensure(repo, owner, name, *, manual, at):
    """Topic id for a name. Suggestions never recreate a deleted topic; a manual choice reactivates it."""
    display, key = topic_name(name)
    topic = _lookup(repo, owner, key)
    if topic is None:
        topic_id = uuid4().hex
        repo._batch([("INSERT INTO topics VALUES (?,?,?,?,1,'active',?,?)", (owner, topic_id, display, key, at, at))])
        return topic_id
    if topic["state"] == "deleted":
        if not manual:
            return None
        repo._batch([("UPDATE topics SET state='active', version=version+1, updated_at=? WHERE owner_id=? AND id=?",
                      (at, owner, topic["id"]))])
    return topic["id"]


def recompute(repo, owner, item_ids):
    """Rewrite the effective projection for these items (caller holds the write transaction)."""
    at = now()
    ids = sorted(set(item_ids))
    # Bounded round trips on remote Hrana: one read batch and one write batch per 50 items.
    for start in range(0, len(ids), 50):
        chunk = ids[start:start + 50]
        reads = repo._batch([step for item_id in chunk for step in _label_reads(owner, item_id)])
        writes = []
        for index, item_id in enumerate(chunk):
            writes += _label_writes(repo, owner, item_id, *reads[4 * index:4 * index + 4], at=at)
        repo._batch(writes)


def _label_reads(owner, item_id):
    return [
        ("SELECT * FROM item_annotations WHERE owner_id=? AND item_id=?", (owner, item_id)),
        ("SELECT override_set FROM category_overrides WHERE owner_id=? AND item_id=?", (owner, item_id)),
        ("SELECT category_id FROM item_category_choices WHERE owner_id=? AND item_id=? ORDER BY category_id",
         (owner, item_id)),
        ("SELECT s.intent, s.topics_json, s.categories_json FROM knowledge_cards k JOIN items i "
         "ON i.owner_id=k.owner_id AND i.id=k.item_id AND i.current_revision_id=k.revision_id "
         "JOIN classification_suggestions s ON s.owner_id=k.owner_id AND s.run_id=k.run_id "
         "WHERE k.owner_id=? AND k.item_id=? AND k.state='current'", (owner, item_id))]


def _label_writes(repo, owner, item_id, annotation, override, choices, suggestion, *, at):
    a = annotation[0] if annotation else None
    s = suggestion[0] if suggestion else None
    intent = None
    if a is not None and a["intent_override_set"]:
        intent = (a["intent"], "manual") if a["intent"] else None
    elif s is not None and s["intent"]:
        intent = (s["intent"], "suggested")
    topics = {}
    if a is not None and a["topics_override_set"]:
        for name in json.loads(a["topics_json"]):
            if _key_or_none(name) is None:
                continue  # a legacy string with no usable key (e.g. blank) keeps its bytes, gets no identity
            topic_id = _ensure(repo, owner, name, manual=True, at=at)
            topics.setdefault(topic_id, "manual")
    elif s is not None:
        for name in json.loads(s["topics_json"]):
            try:
                topic_id = _ensure(repo, owner, name, manual=False, at=at)
            except SafeError:
                continue  # a malformed suggested name never blocks the user's projection
            if topic_id:
                topics.setdefault(topic_id, "suggested")
    if override and override[0]["override_set"]:
        categories = [(c["category_id"], "manual") for c in choices]
    elif s is not None:
        categories = [(c, "suggested") for c in json.loads(s["categories_json"]) if c in CATEGORIES]
    else:
        categories = []
    steps = [(f"DELETE FROM {table} WHERE owner_id=? AND item_id=?", (owner, item_id))
             for table in ("item_effective_categories", "item_topic_memberships", "item_effective_intent")]
    steps += [("INSERT INTO item_effective_categories VALUES (?,?,?,?)", (owner, item_id, c, o))
              for c, o in categories]
    steps += [("INSERT INTO item_topic_memberships VALUES (?,?,?,?)", (owner, item_id, t, o))
              for t, o in topics.items()]
    if intent:
        steps.append(("INSERT INTO item_effective_intent VALUES (?,?,?,?)", (owner, item_id, *intent)))
    return steps


def effective(repo, owner, item_id) -> dict:
    intent, topics, categories = repo._batch([
        ("SELECT intent, origin FROM item_effective_intent WHERE owner_id=? AND item_id=?", (owner, item_id)),
        ("SELECT t.id, t.display_name, m.origin FROM item_topic_memberships m JOIN topics t "
         "ON t.owner_id=m.owner_id AND t.id=m.topic_id WHERE m.owner_id=? AND m.item_id=? AND t.state='active' "
         "ORDER BY m.origin, t.name_key", (owner, item_id)),
        ("SELECT e.category_id, e.origin FROM item_effective_categories e JOIN category_definitions d "
         "ON d.id=e.category_id WHERE e.owner_id=? AND e.item_id=? ORDER BY d.ordinal", (owner, item_id))])
    return {"intent": dict(value=intent[0]["intent"], origin=intent[0]["origin"]) if intent else None,
            "topics": [dict(id=t["id"], name=t["display_name"], origin=t["origin"]) for t in topics],
            "categories": [dict(id=c["category_id"], origin=c["origin"]) for c in categories]}


def topic_names(repo, owner, item_id) -> list[str]:
    """Effective topic display names for the search projection."""
    return [t["name"] for t in effective(repo, owner, item_id)["topics"]]


def set_categories(repo, owner, item_id, override_set: bool, categories: list[str]):
    """Manual category authority (caller validates the annotation version and holds the transaction)."""
    if type(override_set) is not bool or not isinstance(categories, list) or len(categories) > len(CATEGORIES) \
            or len(set(categories)) != len(categories) or any(c not in CATEGORIES for c in categories) \
            or (not override_set and categories):
        raise SafeError("invalid_request")
    repo._batch([("DELETE FROM item_category_choices WHERE owner_id=? AND item_id=?", (owner, item_id)),
                 ("INSERT INTO category_overrides VALUES (?,?,?,?) ON CONFLICT(owner_id,item_id) DO UPDATE SET "
                  "override_set=excluded.override_set, updated_at=excluded.updated_at",
                  (owner, item_id, int(override_set), now()))]
                + [("INSERT INTO item_category_choices VALUES (?,?,?)", (owner, item_id, c)) for c in categories])


def category_override(repo, owner, item_id) -> tuple[bool, list[str]]:
    override, choices = repo._batch([
        ("SELECT override_set FROM category_overrides WHERE owner_id=? AND item_id=?", (owner, item_id)),
        ("SELECT category_id FROM item_category_choices WHERE owner_id=? AND item_id=? ORDER BY category_id",
         (owner, item_id))])
    return (bool(override[0]["override_set"]) if override else False), [c["category_id"] for c in choices]


# --- Category and topic directories ------------------------------------------

def list_categories(repo, owner) -> list[dict]:
    rows = repo._batch([(
        "SELECT d.id, d.label, d.ordinal, "
        "(SELECT count(*) FROM item_effective_categories e JOIN library_entries l ON l.owner_id=e.owner_id "
        "AND l.item_id=e.item_id WHERE e.owner_id=? AND e.category_id=d.id AND EXISTS (SELECT 1 FROM "
        "collection_items m WHERE m.owner_id=e.owner_id AND m.item_id=e.item_id AND m.user_removed_at IS NULL)) n "
        "FROM category_definitions d ORDER BY d.ordinal", (owner,))])[0]
    return [dict(id=r["id"], label=r["label"], item_count=r["n"]) for r in rows]


def _topic_dict(row, counts=None):
    result = dict(id=row["id"], name=row["display_name"], version=row["version"])
    if counts is not None:
        result.update(manual_count=counts.get("manual", 0), suggested_count=counts.get("suggested", 0))
    return result


def list_topics(repo, owner, *, limit=50, after=None) -> dict:
    limit = min(max(int(limit), 1), 50)
    rows = repo._batch([("SELECT * FROM topics WHERE owner_id=? AND state='active' AND name_key>? "
                         "ORDER BY name_key LIMIT ?", (owner, after or "", limit + 1))])[0]
    page = rows[:limit]
    counts = {}
    if page:
        marks = ",".join("?" * len(page))
        for r in repo._batch([(f"SELECT topic_id, origin, count(*) n FROM item_topic_memberships WHERE owner_id=? "
                               f"AND topic_id IN ({marks}) GROUP BY topic_id, origin",
                               (owner, *[p["id"] for p in page]))])[0]:
            counts.setdefault(r["topic_id"], {})[r["origin"]] = r["n"]
    return {"topics": [_topic_dict(r, counts.get(r["id"], {})) for r in page],
            "next_after": page[-1]["name_key"] if len(rows) > limit else None}


def _topic(repo, owner, topic_id):
    rows = repo._batch([("SELECT * FROM topics WHERE owner_id=? AND id=? AND state='active'", (owner, topic_id))])[0]
    if not rows:
        raise SafeError("not_found")
    return rows[0]


def _members(repo, owner, topic_id) -> list[str]:
    return [r[0] for r in repo._batch([("SELECT item_id FROM item_topic_memberships WHERE owner_id=? AND topic_id=?",
                                        (owner, topic_id))])[0]]


def create_topic(repo, owner, name):
    display, key = topic_name(name)
    with repo.transaction():
        existing = _lookup(repo, owner, key)
        if existing is not None and existing["state"] == "active":
            raise SafeError("topic_exists")
        topic_id = _ensure(repo, owner, display, manual=True, at=now())
        return _topic_dict(_topic(repo, owner, topic_id))


def rename_topic(repo, owner, topic_id, name, expected_version, *, reindex):
    """Display change plus alias: annotation strings keep their bytes and still resolve."""
    display, key = topic_name(name)
    with repo.transaction():
        topic = _topic(repo, owner, topic_id)
        if topic["version"] != expected_version:
            raise SafeError("version_mismatch")
        other = _lookup(repo, owner, key)
        if other is not None and other["id"] != topic_id:
            raise SafeError("topic_exists")  # combining two topics is an explicit merge
        at = now()
        steps = [("UPDATE topics SET display_name=?, name_key=?, version=version+1, updated_at=? "
                  "WHERE owner_id=? AND id=?", (display, key, at, owner, topic_id))]
        if key != topic["name_key"]:
            steps += [("DELETE FROM topic_aliases WHERE owner_id=? AND name_key=?", (owner, key)),
                      ("INSERT INTO topic_aliases VALUES (?,?,?,?)", (owner, topic["name_key"], topic_id, at))]
        repo._batch(steps)
        reindex(_members(repo, owner, topic_id))
        return _topic_dict(_topic(repo, owner, topic_id))


def merge_topic(repo, owner, source_id, target_id, expected_version, *, reindex, preview=False):
    """Map every name of ``source`` onto ``target`` (memberships follow; no source data changes)."""
    with repo.transaction():
        source, target = _topic(repo, owner, source_id), _topic(repo, owner, target_id)
        if source_id == target_id:
            raise SafeError("invalid_request")
        if source["version"] != expected_version:
            raise SafeError("version_mismatch")
        affected = _members(repo, owner, source_id)
        if preview:
            return {"affected_items": len(affected)}
        at = now()
        repo._batch([
            ("UPDATE topic_aliases SET topic_id=? WHERE owner_id=? AND topic_id=?", (target_id, owner, source_id)),
            ("INSERT INTO topic_aliases VALUES (?,?,?,?)", (owner, source["name_key"], target_id, at)),
            ("DELETE FROM item_topic_memberships WHERE owner_id=? AND topic_id=?", (owner, source_id)),
            # The source identity is retired; its key now lives only as an alias of the target.
            ("UPDATE topics SET state='deleted', name_key=?, version=version+1, updated_at=? WHERE owner_id=? AND id=?",
             ("merged:" + source_id[:30], at, owner, source_id))])
        recompute(repo, owner, affected)
        reindex(affected)
        return {"affected_items": len(affected), "target": _topic_dict(target)}


def delete_topic(repo, owner, topic_id, expected_version, *, reindex, preview=False):
    """Membership-only removal: drop it from manual lists (versioned edits) and stop suggestions recreating it."""
    with repo.transaction():
        topic = _topic(repo, owner, topic_id)
        if topic["version"] != expected_version:
            raise SafeError("version_mismatch")
        affected = _members(repo, owner, topic_id)
        if preview:
            return {"affected_items": len(affected)}
        keys = {topic["name_key"]} | {r[0] for r in repo._batch([(
            "SELECT name_key FROM topic_aliases WHERE owner_id=? AND topic_id=?", (owner, topic_id))])[0]}
        at = now()
        for row in repo._batch([("SELECT item_id, topics_json FROM item_annotations WHERE owner_id=? "
                                 "AND topics_override_set=1", (owner,))])[0]:
            names = json.loads(row["topics_json"])
            kept = [n for n in names if _key_or_none(n) not in keys]
            if kept != names:
                repo._batch([("UPDATE item_annotations SET topics_json=?, version=version+1, updated_at=? "
                              "WHERE owner_id=? AND item_id=?",
                              (canonical(kept), at, owner,
                               row["item_id"]))])
        repo._batch([("DELETE FROM item_topic_memberships WHERE owner_id=? AND topic_id=?", (owner, topic_id)),
                     ("UPDATE topics SET state='deleted', version=version+1, updated_at=? WHERE owner_id=? AND id=?",
                      (at, owner, topic_id))])
        recompute(repo, owner, affected)
        reindex(affected)
        return {"affected_items": len(affected)}


def erase(repo, owner) -> tuple[str, ...]:
    """Owner erasure of every organization row (inside the erasure transaction)."""
    tables = ("item_effective_intent", "item_effective_categories", "item_topic_memberships", "item_category_choices",
              "category_overrides", "topic_aliases", "topics")
    repo._batch([(f"DELETE FROM {table} WHERE owner_id=?", (owner,)) for table in tables])
    return tables


def topic_items(repo, owner, topic_id) -> list[str]:
    _topic(repo, owner, topic_id)
    return _members(repo, owner, topic_id)
