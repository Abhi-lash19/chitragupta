"""Local, application-maintained FTS5 projection; never indexes private notes."""
import json
import unicodedata

from .contracts import SafeError, evidence_content
from .planning import contains


def literal_query(value: str, *, topic=False) -> str:
    if not isinstance(value, str):
        raise SafeError("invalid_search_query")
    value = unicodedata.normalize("NFC", value)
    if not value.strip() or len(value) > (40 if topic else 256) or any(unicodedata.category(c) == "Cc" for c in value):
        raise SafeError("invalid_search_query")
    terms = [value] if topic else value.split()
    if len(terms) > 8:
        raise SafeError("invalid_search_query")
    expression = " AND ".join('"' + term.replace('"', '""') + '"' for term in terms)
    return "topics : (" + expression + ")" if topic else expression


def selected(connection, owner, item_id):
    row = connection.execute(
        "SELECT i.*,r.content_json,r.quality_json,r.created_at revision_created_at,"
        "o.normalized_json,u.envelope_json FROM items i JOIN item_revisions r "
        "ON r.owner_id=i.owner_id AND r.item_id=i.id AND r.id=i.current_revision_id "
        "JOIN current_item_observations c ON c.owner_id=i.owner_id AND c.item_id=i.id "
        "AND c.revision_id=i.current_revision_id JOIN import_records o "
        "ON o.owner_id=c.owner_id AND o.id=c.import_record_id "
        "JOIN import_runs u ON u.owner_id=o.owner_id AND u.id=o.run_id AND u.status='completed' "
        "WHERE i.owner_id=? AND i.id=?", (owner, item_id)).fetchone()
    if row is None:
        raise SafeError("not_found")
    return row, json.loads(row["normalized_json"])


def conflict_count(connection, owner, item_id, current):
    """Count evidence alternatives, not revisions superseded by enrichment.

    A pin still flags a strictly richer alternative that cannot auto-promote
    under O6. Equal or poorer compatible history never becomes a conflict.
    """
    current = evidence_content(current)
    pinned = connection.execute("SELECT 1 FROM revision_selections WHERE owner_id=? AND item_id=? LIMIT 1",
                                (owner, item_id)).fetchone() is not None
    count = 0
    for row in connection.execute("SELECT content_json FROM item_revisions WHERE owner_id=? AND item_id=?", (owner, item_id)):
        alternative = evidence_content(json.loads(row[0]))
        if not contains(alternative, current) and (pinned or not contains(current, alternative)):
            count += 1
    return count


def has_effective_labels(connection) -> bool:
    """True once 0003a exists (the 0002 follow-up rebuild runs earlier in the same migration chain)."""
    return connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='item_topic_memberships'"
                              ).fetchone() is not None


def projected(connection, owner, item_id):
    row, observed = selected(connection, owner, item_id)
    content = observed["content"]
    annotation = connection.execute("SELECT * FROM item_annotations WHERE owner_id=? AND item_id=?",
                                    (owner, item_id)).fetchone()
    conflicts = conflict_count(connection, owner, item_id, content)
    title = annotation["user_title"] if annotation else None
    if has_effective_labels(connection):
        # Phase 3: index the effective topics (manual wins; else the current card's suggestion).
        topics = [r[0] for r in connection.execute(
            "SELECT t.display_name FROM item_topic_memberships m JOIN topics t ON t.owner_id=m.owner_id "
            "AND t.id=m.topic_id WHERE m.owner_id=? AND m.item_id=? AND t.state='active' ORDER BY t.name_key",
            (owner, item_id))]
    else:
        topics = json.loads(annotation["topics_json"]) if annotation and annotation["topics_override_set"] else []
    return (row["current_revision_id"], content["published_at"], observed["quality"]["body_state"], conflicts,
            content["original_text"], content["author"].get("authorName") or content["author"].get("author"),
            title, " ".join(topics))


def sync_item(connection, owner, item_id):
    if not connection.in_transaction:
        raise SafeError("index_requires_transaction")
    values = projected(connection, owner, item_id)
    existing = connection.execute("SELECT fts_rowid FROM library_entries WHERE owner_id=? AND item_id=?",
                                  (owner, item_id)).fetchone()
    rowid = existing[0] if existing else connection.execute("SELECT coalesce(max(fts_rowid),0)+1 FROM library_entries").fetchone()[0]
    connection.execute("DELETE FROM items_fts WHERE owner_id=? AND item_id=?", (owner, item_id))
    connection.execute("INSERT INTO library_entries VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner_id,item_id) "
                       "DO UPDATE SET revision_id=excluded.revision_id,published_at=excluded.published_at,"
                       "body_state=excluded.body_state,conflict_count=excluded.conflict_count",
                       (owner, item_id, values[0], rowid, *values[1:4]))
    connection.execute("INSERT INTO items_fts(rowid,owner_id,item_id,revision_id,body,author_label,user_title,topics) "
                       "VALUES (?,?,?,?,?,?,?,?)", (rowid, owner, item_id, values[0], *values[4:]))


def rebuild(connection):
    if not connection.in_transaction:
        raise SafeError("index_requires_transaction")
    connection.execute("DELETE FROM items_fts")
    connection.execute("DELETE FROM library_entries")
    for row in connection.execute("SELECT owner_id,id FROM items WHERE current_revision_id IS NOT NULL ORDER BY owner_id,id").fetchall():
        sync_item(connection, row[0], row[1])


def check(connection):
    expected = {}
    for row in connection.execute("SELECT owner_id,id FROM items WHERE current_revision_id IS NOT NULL"):
        expected[(row[0], row[1])] = projected(connection, row[0], row[1])
    actual, duplicates = {}, 0
    for row in connection.execute(
        "SELECT e.owner_id,e.item_id,e.revision_id,e.published_at,e.body_state,e.conflict_count,"
        "f.body,f.author_label,f.user_title,f.topics FROM library_entries e LEFT JOIN items_fts f "
        "ON f.rowid=e.fts_rowid AND f.owner_id=e.owner_id AND f.item_id=e.item_id AND f.revision_id=e.revision_id"):
        key = (row[0], row[1])
        duplicates += int(key in actual)
        actual[key] = tuple(row)[2:]
    mismatches = sum(expected.get(key) != actual.get(key) for key in expected.keys() | actual.keys())
    extra_fts = connection.execute("SELECT count(*) FROM items_fts f WHERE NOT EXISTS (SELECT 1 FROM library_entries e "
                                   "WHERE e.fts_rowid=f.rowid AND e.owner_id=f.owner_id AND e.item_id=f.item_id "
                                   "AND e.revision_id=f.revision_id)").fetchone()[0]
    return {"items": len(expected), "mismatches": mismatches + duplicates + extra_fts}
