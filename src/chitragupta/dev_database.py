"""Explicit Dev-only configuration and library access; no import-time I/O."""
from pathlib import Path
import json
import stat
from uuid import uuid4

from .contracts import SafeError
from .library import LibraryRepository
from .libsql_compat import LibsqlRepository, Phase1BConfig, REMOTE_OPT_IN
from .storage import context_value
from .planning import contains
from .contracts import evidence_content


DEV_ENV = Path(__file__).resolve().parents[2] / ".env.chitragupta-dev"
ENV_KEYS = frozenset({"CHITRAGUPTA_DB_BACKEND", "CHITRAGUPTA_DB_ENV",
    "CHITRAGUPTA_TURSO_DATABASE_NAME", "CHITRAGUPTA_TURSO_ENGINE",
    "CHITRAGUPTA_TURSO_DATABASE_URL", "CHITRAGUPTA_TURSO_EXPECTED_HOST",
    "CHITRAGUPTA_TURSO_AUTH_TOKEN"})


def load_dev_config(*, max_requests=100, max_seconds=900):
    """Read only the task-approved file. Never interpolate, export or log values."""
    values = {}
    try:
        info = DEV_ENV.lstat()
        if (not stat.S_ISREG(info.st_mode) or DEV_ENV.is_symlink()
                or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                or info.st_size > 16384):
            raise SafeError("invalid_dev_configuration")
        for line in DEV_ENV.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, sep, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if not sep or key not in ENV_KEYS or key in values:
                raise SafeError("invalid_dev_configuration")
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key] = value
    except (OSError, UnicodeError):
        raise SafeError("dev_configuration_unavailable") from None
    if values.get("CHITRAGUPTA_DB_BACKEND") not in {"turso-dev", "turso", "libsql"}:
        raise SafeError("invalid_dev_configuration")
    values.update(CHITRAGUPTA_PHASE1B_ALLOW_REMOTE=REMOTE_OPT_IN,
                  CHITRAGUPTA_PHASE1B_RUN_ID=str(uuid4()),
                  CHITRAGUPTA_PHASE1B_MAX_SECONDS=str(max_seconds),
                  CHITRAGUPTA_PHASE1B_MAX_REQUESTS=str(max_requests))
    return Phase1BConfig.from_mapping(values)


class TursoLibraryRepository(LibraryRepository, LibsqlRepository):
    """Shared library operations on Hrana; remote erasure is deliberately unavailable."""

    def __init__(self, config, *, readonly=False, collection="x-bookmarks", **kwargs):
        self.collection = context_value(collection)
        self._erasure_owner = None
        LibsqlRepository.__init__(self, config, **kwargs)
        self.readonly = readonly

    def _execute_batch(self, steps):
        return self.connection.batch(steps)

    def __exit__(self, *args):
        return LibsqlRepository.__exit__(self, *args)

    def erase_library(self, owner, confirmation):
        raise SafeError("remote_erasure_not_authorized")

    def _state_sizes(self, owner, expected):
        # Incoming metadata can be much smaller than immutable stored evidence (D-42).
        # Measure stored UTF-8 bytes before grouping responses; JSON escaping is at most 2x.
        sql = ("SELECT length(CAST(r.content_json AS BLOB))+length(CAST(o.normalized_json AS BLOB)) "
               "FROM items i JOIN item_revisions r ON r.owner_id=i.owner_id AND r.id=i.current_revision_id "
               "JOIN current_item_observations s ON s.owner_id=i.owner_id AND s.item_id=i.id "
               "JOIN import_records o ON o.owner_id=s.owner_id AND o.id=s.import_record_id "
               "WHERE i.owner_id=? AND i.namespace=? AND i.external_id=?")
        sizes = self._batch([(sql, (owner, *key)) for key in expected])
        return {key: max(value, 2 * rows[0][0] + 2048 if rows else 0)
                for (key, value), rows in zip(expected.items(), sizes)}

    def _sync_library(self, owner, item_ids):
        """Batch the same projection inside finalize's transaction, with bounded reads."""
        ids = sorted(item_ids)
        if not ids:
            return
        size_sql = ("SELECT coalesce(sum(length(CAST(content_json AS BLOB))),0) "
                    "FROM item_revisions WHERE owner_id=? AND item_id=?")
        sizes = self._batch([(size_sql, (owner, item)) for item in ids])
        groups, group, size = [], [], 0
        for item, rows in zip(ids, sizes):
            cost = 4 * rows[0][0] + 8192
            if group and size + cost > 2 << 20:
                groups.append(group)
                group, size = [], 0
            group.append(item)
            size += cost
        groups.append(group)
        next_rowid = self.connection.execute("SELECT coalesce(max(fts_rowid),0)+1 FROM library_entries").fetchone()[0]
        from .search import has_effective_labels
        # Phase 3: index effective topics exactly as the local projection does (ordered by name key).
        effective = has_effective_labels(self.connection)
        topics_sql = ("SELECT t.display_name FROM item_topic_memberships m JOIN topics t ON t.owner_id=m.owner_id "
                      "AND t.id=m.topic_id WHERE m.owner_id=? AND m.item_id=? AND t.state='active' ORDER BY t.name_key")
        selected = ("SELECT i.current_revision_id,o.normalized_json,a.user_title,a.topics_override_set,a.topics_json,"
                    "e.fts_rowid,EXISTS(SELECT 1 FROM revision_selections s WHERE s.owner_id=i.owner_id AND s.item_id=i.id) "
                    "FROM items i JOIN current_item_observations c ON c.owner_id=i.owner_id AND c.item_id=i.id "
                    "AND c.revision_id=i.current_revision_id JOIN import_records o ON o.owner_id=c.owner_id AND o.id=c.import_record_id "
                    "JOIN import_runs u ON u.owner_id=o.owner_id AND u.id=o.run_id AND u.status='completed' "
                    "LEFT JOIN item_annotations a ON a.owner_id=i.owner_id AND a.item_id=i.id "
                    "LEFT JOIN library_entries e ON e.owner_id=i.owner_id AND e.item_id=i.id WHERE i.owner_id=? AND i.id=?")
        for group in groups:
            queries = (selected, "SELECT content_json FROM item_revisions WHERE owner_id=? AND item_id=?") + (
                (topics_sql,) if effective else ())
            width = len(queries)
            rows = self._batch([(sql, (owner, item)) for item in group for sql in queries])
            writes = []
            for index, item in enumerate(group):
                hit, revisions, *named = rows[width * index:width * index + width]
                if not hit:
                    raise SafeError("not_found")
                revision, normalized, title, topics_set, topics, rowid, pinned = hit[0]
                observed = json.loads(normalized)
                content = observed["content"]
                current = evidence_content(content)
                alternatives = [evidence_content(json.loads(r[0])) for r in revisions]
                conflicts = sum(not contains(a, current) and (pinned or not contains(current, a)) for a in alternatives)
                if rowid is None:
                    rowid, next_rowid = next_rowid, next_rowid + 1
                writes.extend([
                    ("DELETE FROM items_fts WHERE owner_id=? AND item_id=?", (owner, item)),
                    ("INSERT INTO library_entries VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner_id,item_id) "
                     "DO UPDATE SET revision_id=excluded.revision_id,published_at=excluded.published_at,"
                     "body_state=excluded.body_state,conflict_count=excluded.conflict_count",
                     (owner, item, revision, rowid, content["published_at"], observed["quality"]["body_state"], int(conflicts))),
                    ("INSERT INTO items_fts(rowid,owner_id,item_id,revision_id,body,author_label,user_title,topics) VALUES (?,?,?,?,?,?,?,?)",
                     (rowid, owner, item, revision, content["original_text"],
                      content["author"].get("authorName") or content["author"].get("author"), title,
                      " ".join(r[0] for r in named[0]) if effective else
                      " ".join(json.loads(topics)) if topics_set else ""))])
            self._batch(writes)

    def _list_details(self, owner, ids, collection):
        # List cards need selected evidence and the already-transactional projection,
        # not seven detail queries and all historical revisions for every card.
        sql = ("SELECT i.id,i.first_seen_at,o.normalized_json,m.first_seen_at,m.user_removed_at,"
               "e.conflict_count,a.intent,a.workflow_state,a.user_title,a.topics_override_set,a.topics_json "
               "FROM items i JOIN current_item_observations c ON c.owner_id=i.owner_id AND c.item_id=i.id "
               "AND c.revision_id=i.current_revision_id JOIN import_records o ON o.owner_id=c.owner_id AND o.id=c.import_record_id "
               "JOIN import_runs u ON u.owner_id=o.owner_id AND u.id=o.run_id AND u.status='completed' "
               "JOIN library_entries e ON e.owner_id=i.owner_id AND e.item_id=i.id AND e.revision_id=i.current_revision_id "
               "JOIN collection_items m ON m.owner_id=i.owner_id AND m.item_id=i.id AND m.collection_id=? "
               "LEFT JOIN item_annotations a ON a.owner_id=i.owner_id AND a.item_id=i.id WHERE i.owner_id=? AND i.id=?")
        # One bounded item per response also handles maximum-body cards without a
        # page-sized response. At most 50 reads, within the existing 200-request cap.
        for item in ids:
            r = self.connection.execute(sql, (collection, owner, item)).fetchone()
            if r is None:
                raise SafeError("not_found")
            observed = json.loads(r[2])
            c, q = observed["content"], observed["quality"]
            yield dict(id=r[0], text=c["original_text"], author_label=c["author"].get("authorName") or c["author"].get("author"),
                author_handle=c["author"].get("author"), published_at=c["published_at"], imported_at=r[3] or r[1],
                quality=q, conflict_count=r[5], annotation=dict(intent=r[6], workflow_state=r[7] or "inbox", user_title=r[8],
                topics=json.loads(r[10]) if r[9] else []), removed=r[4] is not None, links=c["links"], media=c["media"])


def open_library(settings, *, readonly=False):
    if settings.backend == "local":
        return LibraryRepository(settings.database, readonly=readonly, collection=settings.collection)
    return TursoLibraryRepository(settings.remote, readonly=readonly, collection=settings.collection)
