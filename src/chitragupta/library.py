"""Persistent library operations over the single checksummed migration ledger.

Every write uses the existing repository transaction; reads use one snapshot.
The Phase 1 compatibility repository deliberately does not opt into this schema.
"""
from contextlib import contextmanager
import base64
import hashlib
import json
import math
import re
import unicodedata
from uuid import uuid4

from .contracts import NormalizedItemV1, SafeError, canonical
from .ingestion import parse_export_bytes, timestamp
from .planning import plan, prefer_observation
from .storage import Repository, context_value, now
from . import search

INTENTS = {"learn", "research", "try", "opportunity", "reference"}
CATEGORIES = {"technology", "science", "business_economics", "politics_policy", "career_learning", "other"}
WORKFLOWS = {"inbox", "in_progress", "archived"}
PHRASE = "erase my library"
# Tables of retired features (Plans, Brainstorms, lexical connection dismissals; 2026-11-05 cleanup).
# Children before parents. Kept with their history; only owner erasure deletes their rows.
RETIRED_TABLES = ("plan_versions", "action_plans", "brainstorm_versions", "brainstorms", "connection_dismissals")
ID = re.compile(r"[0-9a-f]{32}\Z")


def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise SafeError("invalid_request")
    return value


def annotation_body(body):
    defaults = dict(user_title=None, intent_override_set=False, intent=None, topics_override_set=False,
                    topics=[], workflow_state="inbox", note="")
    if not isinstance(body, dict) or body.keys() - defaults.keys():
        raise SafeError("invalid_request")
    body = defaults | body
    title, note, topics = body["user_title"], body["note"], body["topics"]
    if (title is not None and (not isinstance(title, str) or not 1 <= len(title) <= 120)
            or not isinstance(note, str) or len(note) > 4000
            or not isinstance(topics, list) or len(topics) > 10
            or any(not isinstance(t, str) or not 1 <= len(t) <= 40 for t in topics)
            or type(body["intent_override_set"]) is not bool or type(body["topics_override_set"]) is not bool
            or body["intent"] is not None and (not isinstance(body["intent"], str) or body["intent"] not in INTENTS)
            or not isinstance(body["workflow_state"], str) or body["workflow_state"] not in WORKFLOWS
            or not body["intent_override_set"] and body["intent"] is not None
            or not body["topics_override_set"] and topics):
        raise SafeError("invalid_request")
    # Reject lone surrogates before SQLite receives them; no request values in errors.
    try:
        canonical(body).encode("utf-8")
    except UnicodeError:
        raise SafeError("invalid_request") from None
    return body


def links(content):
    return [dict(url=v["url"], origin=v["origin"], transport="https" if v["url"].lower().startswith("https:") else "http")
            for v in content["links"]]


def cursor_key(owner, operation, filters):
    return hashlib.sha256(canonical([owner, operation, filters]).encode()).hexdigest()


def encode_cursor(key, values):
    return base64.urlsafe_b64encode(canonical([key, values]).encode()).decode().rstrip("=")


def decode_cursor(cursor, key):
    if cursor is None:
        return None
    try:
        if not isinstance(cursor, str) or not 1 <= len(cursor) <= 512 or not re.fullmatch(r"[A-Za-z0-9_-]+", cursor):
            raise ValueError()
        value = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(value, list) or len(value) != 2 or value[0] != key or not isinstance(value[1], list):
            raise ValueError()
        return value[1]
    except (ValueError, TypeError, UnicodeError):
        raise SafeError("invalid_request") from None


class LibraryRepository(Repository):
    """Local SQLite implementation, also shared by the explicit Dev Hrana subclass."""
    library = True

    def __init__(self, path, *, readonly=False, collection="x-bookmarks"):
        self.collection = context_value(collection)
        self._erasure_owner = None
        super().__init__(path, readonly=readonly)
        self.connection.create_function("chitragupta_erasure_authorized", 1,
                                        lambda owner: int(self._erasure_owner is not None and owner == self._erasure_owner))

    @contextmanager
    def snapshot(self):
        if self.connection.in_transaction:
            yield
            return
        self.verify()
        self.connection.execute("BEGIN")
        try:
            yield
        finally:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")

    def _item(self, owner, item_id):
        context_value(owner)
        identifier(item_id)
        return search.selected(self.connection, owner, item_id)

    def annotation(self, owner, item_id):
        row = self.connection.execute("SELECT * FROM item_annotations WHERE owner_id=? AND item_id=?", (owner, item_id)).fetchone()
        if not row:
            return dict(user_title=None, intent_override_set=False, intent=None, topics_override_set=False,
                        topics=[], workflow_state="inbox", note="", version=0, updated_at=None)
        return dict(user_title=row["user_title"], intent_override_set=bool(row["intent_override_set"]), intent=row["intent"],
                    topics_override_set=bool(row["topics_override_set"]), topics=json.loads(row["topics_json"]),
                    workflow_state=row["workflow_state"], note=row["note"], version=row["version"], updated_at=row["updated_at"])

    def _collection_id(self, owner, collection=None):
        if collection is None:
            row = self.connection.execute("SELECT id FROM collections WHERE owner_id=? AND namespace='x' AND collection_key=?",
                                          (owner, self.collection)).fetchone()
        else:
            identifier(collection)
            row = self.connection.execute("SELECT id FROM collections WHERE owner_id=? AND id=?", (owner, collection)).fetchone()
        return row[0] if row else None

    def get_item(self, owner, item_id, *, collection=None):
        with self.snapshot():
            row, observed = self._item(owner, item_id)
            c, q = observed["content"], observed["quality"]
            membership = self.connection.execute("SELECT first_seen_at,user_removed_at IS NOT NULL FROM collection_items "
                "WHERE owner_id=? AND item_id=? AND collection_id=?", (owner, item_id, self._collection_id(owner, collection))).fetchone()
            if membership is None:
                raise SafeError("not_found")
            conflicts = search.conflict_count(self.connection, owner, item_id, c)
            return dict(id=item_id, canonical_url=c["canonical_url"], text=c["original_text"],
                author_label=c["author"].get("authorName") or c["author"].get("author"), author_handle=c["author"].get("author"),
                published_at=c["published_at"], exported_at=timestamp(json.loads(row["envelope_json"]).get("generatedAt")),
                imported_at=membership[0] or row["first_seen_at"], language=c["language"], links=links(c), media=c["media"],
                hashtags=c["hashtags"], mentions=c["mentions"],
                relationships={target: c["relationships"].get(source) for target, source in
                    (("is_reply", "isReply"), ("is_quote", "isQuote"), ("is_retweet", "isRetweet"),
                     ("in_reply_to_user", "inReplyToUser"), ("quoted_url", "quotedUrl"))},
                quality={key: q[key] for key in ("body_state", "possible_truncation", "enriched_reported", "issues")},
                metrics=observed["metrics"], annotation=self.annotation(owner, item_id),
                current_revision_id=row["current_revision_id"], conflict_count=conflicts,
                removed=bool(membership[1]), learning={"state": "not_enabled"})

    def list_revisions(self, owner, item_id):
        with self.snapshot():
            item, _ = self._item(owner, item_id)
            selected = self.connection.execute("SELECT selected_revision_id FROM revision_selections WHERE owner_id=? AND item_id=? "
                                               "ORDER BY rowid DESC LIMIT 1", (owner, item_id)).fetchone()
            return {"revisions": [dict(id=r["id"], created_at=r["created_at"], schema_version=r["schema_version"],
                is_current=r["id"] == item["current_revision_id"], is_selected_by_user=bool(selected and selected[0] == r["id"]))
                for r in self.connection.execute("SELECT * FROM item_revisions WHERE owner_id=? AND item_id=? ORDER BY created_at,id",
                                                 (owner, item_id))]}

    def get_revision(self, owner, item_id, revision_id):
        with self.snapshot():
            self._item(owner, item_id)
            identifier(revision_id)
            row = self.connection.execute("SELECT * FROM item_revisions WHERE owner_id=? AND item_id=? AND id=?",
                                          (owner, item_id, revision_id)).fetchone()
            if not row:
                raise SafeError("not_found")
            c = json.loads(row["content_json"])
            return dict(id=row["id"], created_at=row["created_at"], schema_version=row["schema_version"], text=c["original_text"],
                        author_label=c["author"].get("authorName") or c["author"].get("author"),
                        published_at=c["published_at"], links=links(c), media=c["media"])

    def get_provenance(self, owner, item_id):
        with self.snapshot():
            self._item(owner, item_id)
            values = []
            for r in self.connection.execute("SELECT o.*,u.adapter,u.adapter_version,u.normalizer_version,u.completed_at "
                "FROM import_records o JOIN import_runs u ON u.owner_id=o.owner_id AND u.id=o.run_id "
                "WHERE o.owner_id=? AND o.item_id=? AND u.status='completed' ORDER BY u.completed_at,o.ordinal,o.id", (owner, item_id)):
                observed = json.loads(r["normalized_json"])
                values.append(dict(run_id=r["run_id"], ordinal=r["ordinal"], adapter=r["adapter"], adapter_version=r["adapter_version"],
                    normalizer_version=r["normalizer_version"], run_completed_at=r["completed_at"], outcome=r["outcome"],
                    effect=r["effect"], issues=json.loads(r["issues_json"]),
                    link_origins=sorted({v["origin"] for v in observed["content"]["links"]}), metrics=observed["metrics"]))
            return {"observations": values}

    def update_annotation(self, owner, item_id, body, expected_version):
        self.verify()
        body = annotation_body(body)
        if type(expected_version) is not int or expected_version < 0:
            raise SafeError("invalid_request")
        with self.transaction():
            self._item(owner, item_id)
            if self.annotation(owner, item_id)["version"] != expected_version:
                raise SafeError("version_mismatch")
            self.connection.execute("INSERT INTO item_annotations VALUES (?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(owner_id,item_id) DO UPDATE SET user_title=excluded.user_title,"
                "intent_override_set=excluded.intent_override_set,intent=excluded.intent,topics_override_set=excluded.topics_override_set,"
                "topics_json=excluded.topics_json,workflow_state=excluded.workflow_state,note=excluded.note,"
                "version=excluded.version,updated_at=excluded.updated_at", (owner, item_id, body["user_title"],
                int(body["intent_override_set"]), body["intent"], int(body["topics_override_set"]), canonical(body["topics"]),
                body["workflow_state"], body["note"], expected_version + 1, now()))
            self._sync_organization(owner, {item_id})
            search.sync_item(self.connection, owner, item_id)
            return self.annotation(owner, item_id)

    def set_item_categories(self, owner, item_id, override_set, categories, expected_version):
        """Manual category authority, versioned with the item's annotation (explicit empty allowed)."""
        from .organization import set_categories
        self.verify()
        if type(expected_version) is not int or expected_version < 0:
            raise SafeError("invalid_request")
        with self.transaction():
            self._item(owner, item_id)
            current = self.annotation(owner, item_id)
            if current["version"] != expected_version:
                raise SafeError("version_mismatch")
            set_categories(self, owner, item_id, override_set, categories)
            self.connection.execute("INSERT INTO item_annotations VALUES (?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(owner_id,item_id) DO UPDATE SET version=excluded.version,updated_at=excluded.updated_at",
                (owner, item_id, current["user_title"], int(current["intent_override_set"]), current["intent"],
                 int(current["topics_override_set"]), canonical(current["topics"]), current["workflow_state"],
                 current["note"], expected_version + 1, now()))
            self._sync_organization(owner, {item_id})
            search.sync_item(self.connection, owner, item_id)
            return self.annotation(owner, item_id)

    def select_current_revision(self, owner, item_id, revision_id, expected_current_revision_id):
        self.verify()
        identifier(revision_id)
        identifier(expected_current_revision_id)
        with self.transaction():
            item, _ = self._item(owner, item_id)
            self.get_revision(owner, item_id, revision_id)
            if item["current_revision_id"] != expected_current_revision_id:
                raise SafeError("revision_changed")
            best = None
            for r in self.connection.execute("SELECT o.* FROM import_records o JOIN import_runs u "
                "ON u.owner_id=o.owner_id AND u.id=o.run_id WHERE o.owner_id=? AND o.item_id=? AND o.revision_id=? "
                "AND u.status='completed' ORDER BY u.completed_at,u.rowid,o.ordinal", (owner, item_id, revision_id)):
                observed = NormalizedItemV1.from_dict(json.loads(r["normalized_json"]))
                if prefer_observation(best[1] if best else None, observed):
                    best = (r["id"], observed)
            if best is None:
                raise SafeError("not_found")
            self.connection.execute("UPDATE items SET current_revision_id=? WHERE owner_id=? AND id=?", (revision_id, owner, item_id))
            self.connection.execute("UPDATE current_item_observations SET revision_id=?,import_record_id=? WHERE owner_id=? AND item_id=?",
                                    (revision_id, best[0], owner, item_id))
            self.connection.execute("INSERT INTO revision_selections VALUES (?,?,?,?,?,?)",
                                    (uuid4().hex, owner, item_id, expected_current_revision_id, revision_id, now()))
            self._sync_learning(owner, {item_id})
            self._sync_organization(owner, {item_id})
            search.sync_item(self.connection, owner, item_id)
            return self.get_item(owner, item_id)

    def set_removed(self, owner, item_id, removed, *, collection=None):
        self.verify()
        collection = self.collection if collection is None else collection
        context_value(collection)
        if type(removed) is not bool:
            raise SafeError("invalid_request")
        with self.transaction():
            self._item(owner, item_id)
            cursor = self.connection.execute("UPDATE collection_items SET user_removed_at=? WHERE owner_id=? AND item_id=? "
                "AND collection_id IN (SELECT id FROM collections WHERE owner_id=? AND collection_key=? AND namespace='x')",
                (now() if removed else None, owner, item_id, owner, collection))
            if not cursor.rowcount:
                raise SafeError("not_found")
            self._sync_learning(owner, {item_id})
            self._sync_organization(owner, {item_id})
            search.sync_item(self.connection, owner, item_id)
            return {"removed": removed}

    def list_items(self, owner, *, q=None, **filters):
        context_value(owner)
        defaults = dict(collection=None, workflow=None, intent=None, body_state=None, has_conflict=None, topic=None,
                        include_removed=False, sort="imported_desc", cursor=None, limit=25, category=None,
                        label_origin=None)
        if filters.keys() - defaults.keys():
            raise SafeError("invalid_request")
        f = defaults | filters
        if (f["workflow"] is not None and f["workflow"] not in WORKFLOWS
            or f["intent"] is not None and f["intent"] not in INTENTS | {"unset"}
            or f["body_state"] not in (None, "metadata_only", "text_present")
            or f["sort"] not in ("imported_desc", "published_desc")
            or type(f["limit"]) is not int or not 1 <= f["limit"] <= 50
            or type(f["include_removed"]) is not bool or f["has_conflict"] is not None and type(f["has_conflict"]) is not bool
            or f["category"] is not None and f["category"] not in CATEGORIES
            or f["label_origin"] not in (None, "manual", "suggested")):
            raise SafeError("invalid_request")
        if f["collection"] is not None:
            identifier(f["collection"])
        match = []
        if q is not None:
            match.append(search.literal_query(q))
        topic_key = None
        if f["topic"] is not None:
            # Validate exactly as before, then filter by exact effective-topic membership (case-insensitive key).
            # An FTS phrase match would also find "Idempotency Keys" for "Idempotency".
            phrase = search.literal_query(f["topic"], topic=True)
            if search.has_effective_labels(self.connection):
                topic_key = " ".join(unicodedata.normalize("NFC", f["topic"]).split()).casefold()
            else:
                match.append(phrase)
        key = cursor_key(owner, "search" if q is not None else "list",
                         {k: v for k, v in (f | {"q": q, "collection_key": self.collection}).items() if k != "cursor"})
        after = decode_cursor(f["cursor"], key)
        if after is not None and (len(after) != 2 or not isinstance(after[1], str) or not ID.fullmatch(after[1])
            or (q is None and not isinstance(after[0], str)) or (q is not None and
            (type(after[0]) not in (int, float) or not math.isfinite(after[0])))):
            raise SafeError("invalid_request")
        with self.snapshot():
            collection_id = self._collection_id(owner, f["collection"])
            parameters = [owner]
            sql = (" FROM items i JOIN library_entries e ON e.owner_id=i.owner_id AND e.item_id=i.id "
                   "AND e.revision_id=i.current_revision_id LEFT JOIN item_annotations a ON a.owner_id=i.owner_id AND a.item_id=i.id ")
            if match:
                sql += ("JOIN items_fts ON items_fts.rowid=e.fts_rowid AND items_fts.owner_id=i.owner_id "
                        "AND items_fts.item_id=i.id AND items_fts.revision_id=i.current_revision_id ")
            sql += "WHERE i.owner_id=? "
            membership = "c.owner_id=i.owner_id AND c.item_id=i.id"
            if not f["include_removed"]:
                membership += " AND c.user_removed_at IS NULL"
            membership += " AND c.collection_id=?"
            parameters.append(collection_id)
            sql += "AND EXISTS(SELECT 1 FROM collection_items c WHERE " + membership + ") "
            for name, expression in (("workflow", "coalesce(a.workflow_state,'inbox')"), ("body_state", "e.body_state")):
                if f[name] is not None:
                    sql += "AND " + expression + "=? "
                    parameters.append(f[name])
            # Phase 3: filters use effective labels (manual wins; else the current card's suggestion).
            effective = "x.owner_id=i.owner_id AND x.item_id=i.id"
            origin = "" if f["label_origin"] is None else " AND x.origin=?"
            origin_args = [] if f["label_origin"] is None else [f["label_origin"]]
            if f["intent"] == "unset":
                sql += "AND NOT EXISTS(SELECT 1 FROM item_effective_intent x WHERE " + effective + ") "
            elif f["intent"] is not None:
                sql += "AND EXISTS(SELECT 1 FROM item_effective_intent x WHERE " + effective + " AND x.intent=?" + origin + ") "
                parameters += [f["intent"], *origin_args]
            if f["category"] is not None:
                sql += "AND EXISTS(SELECT 1 FROM item_effective_categories x WHERE " + effective + " AND x.category_id=?" + origin + ") "
                parameters += [f["category"], *origin_args]
            elif f["label_origin"] is not None and f["intent"] in (None, "unset"):
                sql += ("AND (" + " OR ".join("EXISTS(SELECT 1 FROM " + table + " x WHERE " + effective + origin + ")"
                        for table in ("item_effective_categories", "item_topic_memberships", "item_effective_intent")) + ") ")
                parameters += origin_args * 3
            if f["has_conflict"] is not None:
                sql += "AND (e.conflict_count>0)=? "
                parameters.append(int(f["has_conflict"]))
            if topic_key is not None:
                sql += ("AND EXISTS(SELECT 1 FROM item_topic_memberships x JOIN topics t ON t.owner_id=x.owner_id "
                        "AND t.id=x.topic_id WHERE x.owner_id=i.owner_id AND x.item_id=i.id AND t.state='active' "
                        "AND t.name_key=?) ")
                parameters.append(topic_key)
            if match:
                sql += "AND items_fts MATCH ? "
                parameters.append(" AND ".join(match))
            order = "bm25(items_fts)" if q is not None else ("coalesce(e.published_at,'')" if f["sort"] == "published_desc" else
                "(SELECT c.first_seen_at FROM collection_items c WHERE c.owner_id=i.owner_id AND c.item_id=i.id AND c.collection_id=?)")
            order_parameters = [collection_id] if q is None and f["sort"] == "imported_desc" else []
            if q is not None:
                rows = self.connection.execute("SELECT i.id," + order + " k" + sql + "ORDER BY k,i.id LIMIT 500", parameters).fetchall()
                total = len(rows)
                rows = [r for r in rows if after is None or (r["k"], r["id"]) > tuple(after)][:f["limit"] + 1]
            else:
                total = self.connection.execute("SELECT count(*)" + sql, parameters).fetchone()[0]
                query = "SELECT i.id," + order + " k" + sql
                args = order_parameters + parameters
                if after is not None:
                    query = "SELECT * FROM (" + query + ") WHERE k<? OR (k=? AND id>?)"
                    args += [after[0], after[0], after[1]]
                query += " ORDER BY k DESC,id LIMIT ?"
                rows = self.connection.execute(query, [*args, f["limit"] + 1]).fetchall()
            visible = rows[:f["limit"]]
            next_cursor = encode_cursor(key, [visible[-1]["k"], visible[-1]["id"]]) if len(rows) > f["limit"] else None
            items = []
            for d in self._list_details(owner, [r["id"] for r in visible], collection_id):
                text = " ".join(d["text"].split())
                items.append(dict(id=d["id"], author_label=d["author_label"], author_handle=d["author_handle"],
                    published_at=d["published_at"], imported_at=d["imported_at"], excerpt=text if len(text) <= 280 else text[:279].rstrip() + "…",
                    body_state=d["quality"]["body_state"], possible_truncation=d["quality"]["possible_truncation"],
                    conflict_count=d["conflict_count"], intent=d["annotation"]["intent"],
                    workflow_state=d["annotation"]["workflow_state"], user_title=d["annotation"]["user_title"], topics=d["annotation"]["topics"],
                    removed=d["removed"], link_count=len(d["links"]), media_count=len(d["media"]), media=d["media"][:4]))
            return dict(items=items, total=total, next_cursor=next_cursor)

    def _list_details(self, owner, ids, collection):
        return [self.get_item(owner, item, collection=collection) for item in ids]

    def preview_import(self, owner, raw):
        source = parse_export_bytes(raw)
        with self.snapshot():
            current, observations, ids, _ = self._state(source, owner, for_writes=True)
            summary, actions = plan(source, current, {k: v.item for k, v in observations.items()}, pinned=self._pins(owner))
            return dict(file_digest=source.file_digest, total=summary.total, outcomes=summary.outcomes, effects=summary.effects,
                quality={k: summary.quality[k] for k in ("text_bearing", "metadata_only", "enriched", "not_enriched", "enrichment_unknown")},
                records=[dict(ordinal=a.source.ordinal, outcome=a.outcome, effect=a.effect, issues=list(a.issues),
                    item_id=ids.get((a.source.item.namespace, a.source.item.external_id)) if a.source.item else None) for a in actions])

    def commit_import(self, owner, raw, expected_digest, allow_partial=False, *, collection="x-bookmarks"):
        source = parse_export_bytes(raw)
        if source.file_digest != expected_digest:
            raise SafeError("upload_changed")
        summary = self.commit_export(source, owner_id=owner, collection=collection, allow_partial=allow_partial)
        if summary.status == "refused":
            return dict(id=uuid4().hex, status="refused", created_at=now(), completed_at=None, total=summary.total,
                        outcomes=summary.outcomes, effects=summary.effects)
        row = self.connection.execute("SELECT r.* FROM import_runs r JOIN collections c ON c.owner_id=r.owner_id AND c.id=r.collection_id "
            "WHERE r.owner_id=? AND c.collection_key=? AND c.namespace='x' AND r.file_digest=? AND r.adapter=? AND r.adapter_version=? "
            "AND r.normalizer_version=?", (owner, collection, source.file_digest, source.adapter, source.adapter_version, source.normalizer_version)).fetchone()
        if row is None:
            raise SafeError("database_unavailable")
        return self._run(row)

    def _run(self, row):
        summary = json.loads(row["summary_json"]) if row["summary_json"] else None
        if summary is None:
            records = self.connection.execute("SELECT outcome,effect FROM import_records WHERE owner_id=? AND run_id=?", (row["owner_id"], row["id"])).fetchall()
            from .contracts import ImportSummary
            summary = ImportSummary(row["status"], len(records)).to_dict()
            for r in records:
                summary["outcomes"][r["outcome"]] += 1
                if r["effect"]:
                    summary["effects"][r["effect"]] += 1
        return dict(id=row["id"], status=row["status"], created_at=row["created_at"], completed_at=row["completed_at"],
                    total=summary["total"], outcomes=summary["outcomes"], effects=summary["effects"])

    def list_imports(self, owner, cursor=None, limit=25):
        context_value(owner)
        if type(limit) is not int or not 1 <= limit <= 50:
            raise SafeError("invalid_request")
        key = cursor_key(owner, "imports", {})
        after = decode_cursor(cursor, key)
        if after is not None and (len(after) != 2 or not all(isinstance(v, str) for v in after) or not ID.fullmatch(after[1])):
            raise SafeError("invalid_request")
        with self.snapshot():
            query, args = "SELECT * FROM import_runs WHERE owner_id=?", [owner]
            if after:
                query += " AND (created_at<? OR (created_at=? AND id>?))"
                args += [after[0], *after]
            rows = self.connection.execute(query + " ORDER BY created_at DESC,id LIMIT ?", [*args, limit + 1]).fetchall()
            visible = rows[:limit]
            return dict(runs=[self._run(r) for r in visible], next_cursor=encode_cursor(key, [visible[-1]["created_at"], visible[-1]["id"]]) if len(rows) > limit else None)

    def get_import(self, owner, run_id, cursor=None, limit=25):
        context_value(owner)
        identifier(run_id)
        if type(limit) is not int or not 1 <= limit <= 50:
            raise SafeError("invalid_request")
        key = cursor_key(owner, "records", {"run": run_id})
        after = decode_cursor(cursor, key)
        if after is not None and (len(after) != 1 or type(after[0]) is not int or after[0] < 0):
            raise SafeError("invalid_request")
        with self.snapshot():
            run = self.connection.execute("SELECT * FROM import_runs WHERE owner_id=? AND id=?", (owner, run_id)).fetchone()
            if run is None:
                raise SafeError("not_found")
            rows = self.connection.execute("SELECT ordinal,outcome,effect,issues_json,item_id FROM import_records WHERE owner_id=? AND run_id=? "
                "AND ordinal>? ORDER BY ordinal LIMIT ?", (owner, run_id, after[0] if after else -1, limit + 1)).fetchall()
            return dict(run=self._run(run), records=[dict(ordinal=r[0], outcome=r[1], effect=r[2], issues=json.loads(r[3]), item_id=r[4]) for r in rows[:limit]],
                        next_cursor=encode_cursor(key, [rows[limit - 1][0]]) if len(rows) > limit else None)

    def preview_erasure(self, owner):
        context_value(owner)
        with self.snapshot():
            counts = {name: self.connection.execute("SELECT count(*) FROM " + table + " WHERE owner_id=?", (owner,)).fetchone()[0]
                for name, table in (("items", "items"), ("revisions", "item_revisions"), ("collections", "collections"),
                                    ("import_runs", "import_runs"), ("annotations", "item_annotations"))}
            return counts | {"confirmation_phrase": PHRASE}

    def _erase_retired(self, owner) -> tuple[str, ...]:
        """Owner rows of retired features (Plans, Brainstorms, lexical connection dismissals; 2026-11-05).

        Their tables and history stay (no data-removal decision); erasure must still clear them.
        """
        self._batch([("DELETE FROM " + table + " WHERE owner_id=?", (owner,)) for table in RETIRED_TABLES])
        return RETIRED_TABLES

    def erase_library(self, owner, confirmation):
        self.verify()
        context_value(owner)
        if confirmation != PHRASE:
            raise SafeError("confirmation_mismatch")
        tables = ("items_fts", "library_entries", "item_annotations", "revision_selections", "import_runs")
        with self.transaction():
            result = self.preview_erasure(owner)
            del result["confirmation_phrase"]
            # Phase 3 derived work first (it references revisions); budgets/fence survive as non-content.
            from .learning.jobs import erase_learning_steps
            from .organization import erase as erase_organization
            self._erasure_owner = owner
            try:
                from .learning.lessons import erase as erase_lessons
                from .research.sessions import erase as erase_research
                from .learning.assist import erase as erase_assist
                from .learn.conversations import erase as erase_learn
                from .organize.store import erase as erase_library_map
                from .github.store import erase as erase_github
                from .knowledge.index import erase as erase_knowledge
                from .knowledge.graph import erase as erase_graph
                from .knowledge.experience import erase as erase_experience
                learning_tables = erase_experience(self, owner)
                learning_tables += erase_graph(self, owner)            # graph, feedback, progress, discoveries
                learning_tables += erase_knowledge(self, owner)       # derived passages of every source first
                learning_tables += erase_library_map(self, owner)     # placements/vectors reference items
                learning_tables += erase_learn(self, owner)           # Learn conversations reference items
                from .ask.store import erase as erase_ask
                learning_tables += erase_ask(self, owner)             # Ask conversations and connection judgements
                learning_tables += erase_github(self, owner)          # after Learn (answer sources name its files)
                learning_tables += erase_assist(self, owner)          # drafts reference policies and budgets
                learning_tables += self._erase_retired(owner)         # retired 3D rows reference items by ID
                learning_tables += erase_research(self, owner)        # 3C rows reference items/revisions
                learning_tables += erase_lessons(self, owner)         # 3B rows reference policies: first
                learning_tables += erase_learning_steps(self, owner)
                learning_tables += erase_organization(self, owner)
            finally:
                self._erasure_owner = None
            for table in tables:
                # SQL cannot arm this capability. Limit it to this owner's history
                # deletion and clear it even if a trigger or later erasure step fails.
                if table == "revision_selections":
                    self._erasure_owner = owner
                try:
                    self.connection.execute("DELETE FROM " + table + " WHERE owner_id=?", (owner,))
                finally:
                    self._erasure_owner = None
            self.connection.execute("UPDATE items SET current_revision_id=NULL WHERE owner_id=?", (owner,))
            for table in ("collection_items", "item_revisions", "items", "collections"):
                self.connection.execute("DELETE FROM " + table + " WHERE owner_id=?", (owner,))
            # FTS5 deletes only add tombstones: erased terms and positions stay in live index segments, which
            # VACUUM keeps. Merging every segment drops them before the post-commit checkpoint and VACUUM.
            self.connection.execute("INSERT INTO items_fts(items_fts) VALUES('optimize')")
            for table in (*tables, *learning_tables, "collection_items", "item_revisions", "items", "collections", "import_records", "import_capture_seals", "current_item_observations"):
                if self.connection.execute("SELECT 1 FROM " + table + " WHERE owner_id=? LIMIT 1", (owner,)).fetchone():
                    raise SafeError("erasure_incomplete")
            if self.connection.execute("PRAGMA foreign_key_check").fetchone():
                raise SafeError("foreign_key_violation")
        # SQLite free-page reclamation is local only. Failure is reported, never silently
        # represented as successful physical sanitization. Backups remain outside this operation.
        if self.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
            raise SafeError("database_unavailable")
        self.connection.execute("VACUUM")
        return result

    def reindex(self, *, check_only=False):
        self.verify()
        if check_only:
            with self.snapshot():
                return search.check(self.connection)
        with self.transaction():
            search.rebuild(self.connection)
            return search.check(self.connection)
