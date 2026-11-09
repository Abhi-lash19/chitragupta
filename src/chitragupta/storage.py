"""Repository contract over SQLite. Explicit staging and atomic finalize preserve source observations.

Each transaction reads what it needs, then writes in its original statement
order through ``_batch``: one by one natively, as a few bounded fail-stop
batches remotely (libsql_compat).
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
from urllib.parse import quote
from uuid import uuid4

from .contracts import (READ_COMMANDS, CurrentObservation, ImportEnvelope, ImportSummary, NormalizedItemV1,
                        SafeError, SourceRecord, canonical, sql_command)
from .ingestion import local_path
from .planning import plan, prefer_observation

if os.name == "nt":
    from .windows_security import create_private_directory, create_private_file, private_path_permissions

# Capture rows are read in ordered windows so one remote response stays bounded
# for large runs: by the supplied envelope's expected stored bytes, or by rows
# when no envelope exists (legacy sealing). The last window is unbounded.
CAPTURE_WINDOW_BYTES = 1 << 20
CAPTURE_PAGE = 256
# State reads are grouped by identities whose expected stored state (estimated
# from the incoming items, doubled for JSON escaping) stays under this budget,
# leaving margin below the 4 MiB response cap for richer stored revisions.
STATE_READ_BYTES = 2 << 20
_CAPTURE_PAGE_SQL = ("SELECT * FROM import_records WHERE owner_id=? AND run_id=? "
                     "ORDER BY ordinal, id LIMIT ? OFFSET ?")
_CURRENT_REVISION_SQL = ("SELECT i.external_id, r.content_json FROM items i JOIN item_revisions r "
                         "ON r.owner_id=i.owner_id AND r.item_id=i.id AND r.id=i.current_revision_id "
                         "WHERE i.owner_id=? AND i.namespace=? AND i.external_id=?")
_CURRENT_OBSERVATION_SQL = (
    "SELECT o.id, o.run_id, o.ordinal, o.normalized_json FROM items i "
    "JOIN current_item_observations s ON s.owner_id=i.owner_id AND s.item_id=i.id "
    "AND s.revision_id=i.current_revision_id "
    "JOIN import_records o ON o.owner_id=s.owner_id AND o.id=s.import_record_id "
    "JOIN import_runs r ON r.owner_id=o.owner_id AND r.id=o.run_id "
    "WHERE i.owner_id=? AND i.namespace=? AND i.external_id=? AND r.status='completed'")
_ITEM_ID_SQL = "SELECT id FROM items WHERE owner_id=? AND namespace=? AND external_id=?"
_REVISION_ID_SQL = ("SELECT id FROM item_revisions WHERE owner_id=? AND item_id="
                    "(SELECT id FROM items WHERE owner_id=? AND namespace=? AND external_id=?) "
                    "AND schema_version=? AND content_digest=?")
_CURRENT_REVISION_REQUIRED_SQL = (
    "SELECT 1 FROM items i WHERE i.current_revision_id IS NULL AND EXISTS ("
    "SELECT 1 FROM import_records r WHERE r.owner_id=i.owner_id AND r.item_id=i.id) LIMIT 1")
# Migrations whose backfill, sealing or check needs results before the next one.
_FOLLOW_UP = ("0001a_observation_integrity", "0001b_capture_sealing", "0001g_current_revision_required",
              "0002_library_search", "0003a_organization")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def migration_files(*, library=False) -> list[tuple[str, str]]:
    """One ledger; the Phase 1B compatibility path remains pinned to Phase 1.

    LibraryRepository explicitly opts into the local-only Phase 2 extension.
    Unknown applied migrations still fail verification rather than being ignored.
    """
    # Always UTF-8: the platform code page (cp1252 on Windows) gave non-ASCII migrations a different checksum
    # than Linux/Docker, so a library migrated in one could not be opened by the other (D-80).
    return [(p.stem, p.read_text(encoding="utf-8")) for p in sorted(Path(__file__).with_name("migrations").glob("*.sql"))
            if library or p.name.startswith("0001")]


def legacy_checksums(sql: str) -> set[str]:
    """Checksums a Windows build before D-80 recorded for this migration (read as cp1252). Accepted for an applied
    migration so libraries created on Windows keep opening; anything else still fails as tampering."""
    if sql.isascii():
        return set()
    try:
        return {hashlib.sha256(sql.encode().decode("cp1252").encode()).hexdigest()}
    except UnicodeDecodeError:          # such a file could not have been read as cp1252 at all
        return set()


def statements(script: str):
    pending = ""
    for char in script:
        pending += char
        if char == ";" and sqlite3.complete_statement(pending):
            yield pending
            pending = ""
    if pending.strip():
        raise SafeError("incomplete_migration")


def _capture_windows(envelope: ImportEnvelope) -> list[tuple[int, int]]:
    """(offset, limit) windows over the expected capture, in ordinal order.

    The last window has no limit, so a stored row beyond the expected count is
    still read and refused; windows only bound response sizes, never coverage.
    """
    windows, start, size = [], 0, 0
    for index, record in enumerate(envelope.records):
        expected = (len(canonical(record.raw).encode("utf-8")) + len(canonical(record.issues).encode("utf-8")) + 256
                    + (len(canonical(record.item.to_dict()).encode("utf-8")) if record.item else 0))
        if index > start and size + expected > CAPTURE_WINDOW_BYTES:
            windows.append((start, index - start))
            start, size = index, 0
        size += expected
    return windows + [(start, -1)]


def context_value(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 128 or any(ord(c) < 32 for c in value):
        raise SafeError("invalid_context")
    return value


class Repository:
    library = False
    def __init__(self, path: str | Path, *, readonly: bool = False):
        self.path = local_path(path)
        self.readonly = readonly
        try:
            target_info = self.path.lstat() if self.path.exists() or self.path.is_symlink() else None
            if (self.path.is_symlink()
                    or (os.name == "nt" and target_info is not None
                        and target_info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)):
                raise SafeError("unsafe_database_path")
            if not readonly:
                if os.name == "nt":
                    if not self.path.parent.exists():
                        self.path.parent.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                        create_private_directory(self.path.parent)
                    if not private_path_permissions(self.path.parent):
                        raise SafeError("database_not_private")
                    create_private_file(self.path)
                else:
                    self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    try:
                        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                        os.close(fd)
                    except FileExistsError:
                        pass
            mode = self.path.stat().st_mode
            if (not stat.S_ISREG(mode)
                    or (os.name == "nt" and not private_path_permissions(self.path))
                    or (os.name != "nt" and stat.S_IMODE(mode) & 0o077)):
                raise SafeError("database_not_private")
            uri = "file:" + quote(str(self.path.resolve()), safe="/") + ("?mode=ro" if readonly else "?mode=rw")
            self.connection = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=5)
            self.connection.row_factory = sqlite3.Row
            self.connection.execute("PRAGMA foreign_keys = ON")
            if self.connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
                self.close()
                raise SafeError("foreign_keys_unavailable")
        except (OSError, sqlite3.Error):
            connection = getattr(self, "connection", None)
            if connection is not None:
                connection.close()
            raise SafeError("database_unavailable") from None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def close(self):
        self.connection.close()

    @contextmanager
    def transaction(self):
        if self.readonly:
            raise SafeError("database_readonly")
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.connection.execute("COMMIT")
        except BaseException:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise

    def _batch(self, steps):
        """Run ``(sql, parameters)`` steps in order; return every step's rows.

        Writes are accepted only inside a transaction, so a batch is always part
        of one atomic unit. Native SQLite runs the steps one by one;
        LibsqlRepository sends the same statements as bounded fail-stop Hrana
        batches, so a transaction costs a few round trips, not one per statement.
        """
        steps = list(steps)
        if not self.connection.in_transaction and any(sql_command(sql) not in READ_COMMANDS for sql, _ in steps):
            raise SafeError("batch_requires_transaction")
        return self._execute_batch(steps) if steps else []

    def _execute_batch(self, steps):
        return [self.connection.execute(sql, parameters).fetchall() for sql, parameters in steps]

    def _verify(self, migrations, ledger=None):
        expected = {name: hashlib.sha256(sql.encode()).hexdigest() for name, sql in migrations}
        applied = dict(self.connection.execute("SELECT version, checksum FROM schema_migrations")
                       if ledger is None else ledger)
        names = [name for name, _ in migrations]
        if set(applied) - expected.keys():
            raise SafeError("unknown_schema_version")
        if sorted(applied) != names[:len(applied)]:
            raise SafeError("migration_history_gap")
        texts = dict(migrations)
        if any(applied[name] != expected[name] and applied[name] not in legacy_checksums(texts[name])
               for name in applied):
            raise SafeError("migration_checksum_mismatch")
        return expected, applied

    def verify(self):
        try:
            expected, applied = self._verify(migration_files(library=self.library))
            if expected.keys() != applied.keys():
                raise SafeError("migration_required")
        except sqlite3.Error:
            raise SafeError("invalid_database_schema") from None

    def migrate(self, migrations=None):
        migrations = migration_files(library=self.library) if migrations is None else migrations
        if any(name == "0002_library_search" for name, _ in migrations) and not self.library:
            raise SafeError("library_repository_required")
        try:
            with self.transaction():
                ledger = self._batch([("CREATE TABLE IF NOT EXISTS schema_migrations "
                    "(version TEXT NOT NULL PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)", ()),
                    ("SELECT version, checksum FROM schema_migrations", ())])[1]
                expected, applied = self._verify(migrations, ledger)
                # Consecutive migrations share one batch, in their original order.
                # Any failure, including the 0001g check, rolls the whole chain back.
                pending = []
                for name, sql in migrations:
                    if name in applied:
                        continue
                    pending += [(statement, ()) for statement in statements(sql)]
                    if name == "0001g_current_revision_required":
                        pending.append((_CURRENT_REVISION_REQUIRED_SQL, ()))
                    pending.append(("INSERT INTO schema_migrations VALUES (?, ?, ?)", (name, expected[name], now())))
                    if name in _FOLLOW_UP:
                        results, pending = self._batch(pending), []
                        if name == "0001g_current_revision_required" and results[-2]:
                            raise SafeError("current_revision_required")
                        if name == "0001a_observation_integrity":
                            self._backfill_current_observations()
                        if name == "0001b_capture_sealing":
                            for run in self.connection.execute("SELECT owner_id,id FROM import_runs").fetchall():
                                self._seal_capture(run["owner_id"], run["id"])
                        # Follow-ups use bounded batches: a populated remote upgrade must cost O(items/chunk)
                        # requests, not several dependent round trips per item.
                        if name == "0002_library_search":
                            from .search import rebuild_batched
                            rebuild_batched(self)
                        if name == "0003a_organization":
                            # Backfill manual topic strings into stable identities (annotation bytes unchanged).
                            from .organization import recompute
                            from .search import rebuild_batched
                            for owner, in self.connection.execute(
                                    "SELECT DISTINCT owner_id FROM items ORDER BY owner_id").fetchall():
                                recompute(self, owner, [r[0] for r in self.connection.execute(
                                    "SELECT id FROM items WHERE owner_id=? AND current_revision_id IS NOT NULL",
                                    (owner,)).fetchall()])
                            rebuild_batched(self)
                self._batch(pending)
                if self.connection.execute("PRAGMA foreign_key_check").fetchone():
                    raise SafeError("foreign_key_violation")
        except sqlite3.Error:
            raise SafeError("migration_failed") from None

    def current(self, envelope: ImportEnvelope, owner_id: str):
        return self._state(envelope, owner_id)[0]

    def current_observations(self, envelope: ImportEnvelope, owner_id: str):
        """Current quality/provenance comes from an immutable selected observation.

        item_revisions contains historical evidence snapshots, not mutable quality.
        This private API is owner-scoped and is not part of CLI aggregate output.
        """
        return self._state(envelope, owner_id)[1]

    def _state(self, envelope: ImportEnvelope, owner_id: str, *, for_writes=False):
        """Every identity's current state in one batch: (current, observations, item ids, revision ids).

        The same owner-scoped lookups the per-record code issued, read up front.
        For finalization they also return existing item and revision ids, which
        it extends with the ids it assigns, exactly as SELECTs inside the same
        write transaction would have returned them.
        """
        context_value(owner_id)
        items = [r.item for r in envelope.records if r.item is not None]
        expected = {}
        for item in items:  # A stored revision plus a stored observation of about this size.
            identity = (item.namespace, item.external_id)
            size = 2 * (len(canonical(item.content).encode("utf-8"))
                        + len(canonical(item.to_dict()).encode("utf-8"))) + 512
            expected[identity] = max(expected.get(identity, 0), size)
        identities = list(expected)
        expected = self._state_sizes(owner_id, expected)
        queries = (_CURRENT_REVISION_SQL, _CURRENT_OBSERVATION_SQL) + ((_ITEM_ID_SQL,) if for_writes else ())
        keys = list(dict.fromkeys(((item.namespace, item.external_id), item.schema_version, item.content_digest)
                                  for item in items)) if for_writes else []
        groups, group, size = [], [], 0
        for identity in identities:
            if group and size + expected[identity] > STATE_READ_BYTES:
                groups.append(group)
                group, size = [], 0
            group.append(identity)
            size += expected[identity]
        groups += [group] if group else []
        found, revision_ids = {}, {}
        for group in groups:  # One bounded batch per group, all under the same lock.
            members = set(group)
            group_keys = [key for key in keys if key[0] in members]
            rows = self._batch([(query, (owner_id, *identity)) for identity in group for query in queries]
                               + [(_REVISION_ID_SQL, (owner_id, owner_id, *identity, schema_version, content_digest))
                                  for identity, schema_version, content_digest in group_keys])
            for index, identity in enumerate(group):
                found[identity] = rows[index * len(queries):(index + 1) * len(queries)]
            revision_ids.update({key: hit[0]["id"] for key, hit in zip(group_keys, rows[len(group) * len(queries):])
                                 if hit})
        current, observations, item_ids = {}, {}, {}
        for identity in identities:
            revision, observation, *item_id = found[identity]
            if revision:
                current[(identity[0], revision[0]["external_id"])] = json.loads(revision[0]["content_json"])
            if observation:
                row = observation[0]
                observations[identity] = CurrentObservation(
                    row["id"], row["run_id"], row["ordinal"],
                    NormalizedItemV1.from_dict(json.loads(row["normalized_json"])))
            if item_id and item_id[0]:
                item_ids[identity] = item_id[0][0]["id"]
        for identity, observation in observations.items():
            current[identity] = observation.item.content
        return current, observations, item_ids, revision_ids

    def _state_sizes(self, owner, expected):
        return expected

    def _sync_library(self, owner, item_ids):
        from .search import sync_item
        for item_id in item_ids:
            sync_item(self.connection, owner, item_id)

    def _sync_organization(self, owner, item_ids):
        """Recompute effective labels in the caller's transaction (library schema only)."""
        if any(name.startswith("0003a") for name, _ in migration_files(library=self.library)):
            from .organization import recompute
            recompute(self, owner, item_ids)

    def _sync_learning(self, owner, item_ids):
        """Queue/retire learning work in the caller's transaction (library schema only)."""
        if any(name.startswith("0003") for name, _ in migration_files(library=self.library)):
            from .learning.jobs import sync_learning
            sync_learning(self, owner, item_ids)

    def _backfill_current_observations(self):
        """Select existing compatible snapshots; never rewrite legacy provenance."""
        selected = {}
        rows = self.connection.execute(
            "SELECT o.*, i.current_revision_id FROM items i "
            "JOIN import_records o ON o.owner_id=i.owner_id AND o.item_id=i.id "
            "AND o.revision_id=i.current_revision_id "
            "JOIN import_runs r ON r.owner_id=o.owner_id AND r.id=o.run_id "
            "WHERE r.status='completed' AND o.normalized_json IS NOT NULL "
            "ORDER BY r.completed_at, r.rowid, o.ordinal")
        for row in rows:
            key = (row["owner_id"], row["item_id"])
            item = NormalizedItemV1.from_dict(json.loads(row["normalized_json"]))
            previous = selected.get(key)
            if prefer_observation(previous[1] if previous else None, item):
                selected[key] = (row, item)
        self._batch([("INSERT INTO current_item_observations VALUES (?,?,?,?)",
                      (owner_id, item_id, row["current_revision_id"], row["id"]))
                     for (owner_id, item_id), (row, _item) in selected.items()])

    def preview(self, envelope, *, owner_id="local"):
        context_value(owner_id)
        self.verify()
        current, observations, _item_ids, _revision_ids = self._state(envelope, owner_id)
        return plan(envelope, current, {key: value.item for key, value in observations.items()},
                    pinned=self._pins(owner_id))[0]

    def _pins(self, owner_id):
        if not self.library:
            return frozenset()
        return frozenset((r[0], r[1]) for r in self.connection.execute(
            "SELECT namespace, external_id FROM items i WHERE owner_id=? AND EXISTS "
            "(SELECT 1 FROM revision_selections s WHERE s.owner_id=i.owner_id AND s.item_id=i.id)", (owner_id,)))

    def _after_stage(self):
        """Failure-injection boundary: sealed input is durable, no items are visible."""

    def _after_record(self):
        """Failure-injection boundary inside the all-or-nothing finalize transaction,
        after all of its writes (including completion) have run and before COMMIT."""

    def _capture(self, owner_id, run_id, envelope=None, *, require_seal=True):
        """Refuse incomplete/inconsistent captures; never repair or re-normalize them.

        Recovery and completed replay compare source observations with the supplied
        same-version input. Legacy migration validates structure, not authenticity.
        Call only under the migration/staging/finalization write transaction.
        Run, seal and the first window of records are read in one batch; every
        stored record is still read and checked, in ordinal order.
        """
        windows = _capture_windows(envelope) if envelope is not None else None
        reads = [("SELECT * FROM import_runs WHERE owner_id=? AND id=?", (owner_id, run_id))]
        if require_seal:
            reads.append(("SELECT record_count FROM import_capture_seals WHERE owner_id=? AND run_id=?",
                          (owner_id, run_id)))
        first = windows[0][1] if windows else CAPTURE_PAGE
        found = self._batch(reads + [(_CAPTURE_PAGE_SQL, (owner_id, run_id, first, 0))])
        if not found[0]:
            raise SafeError("staged_capture_missing")
        run, page = found[0][0], found[-1]
        seal = found[1][0] if require_seal and found[1] else None
        rows = list(page)
        if windows:
            for offset, limit in windows[1:]:
                rows += self._batch([(_CAPTURE_PAGE_SQL, (owner_id, run_id, limit, offset))])[0]
        else:
            while len(page) == CAPTURE_PAGE:
                page = self._batch([(_CAPTURE_PAGE_SQL, (owner_id, run_id, CAPTURE_PAGE, len(rows)))])[0]
                rows += page
        try:
            metadata = json.loads(run["envelope_json"], parse_float=Decimal)
            count = metadata.get("count")
            if type(count) is not int or count < 0 or count != len(rows):
                raise SafeError("staged_capture_mismatch")
            if any(row["ordinal"] != i for i, row in enumerate(rows)):
                raise SafeError("staged_capture_mismatch")
            if require_seal:
                if seal is None or seal["record_count"] != count:
                    raise SafeError("staged_capture_mismatch")
            if envelope is not None:
                if (count != len(envelope.records) or canonical(metadata) != canonical(envelope.metadata)
                        or (run["adapter"], run["adapter_version"], run["normalizer_version"], run["file_digest"])
                        != (envelope.adapter, envelope.adapter_version, envelope.normalizer_version, envelope.file_digest)):
                    raise SafeError("staged_capture_mismatch")
                for i, (row, source) in enumerate(zip(rows, envelope.records)):
                    normalized = source.item.to_dict() if source.item else None
                    captured = json.loads(row["normalized_json"], parse_float=Decimal) if row["normalized_json"] is not None else None
                    # Completed result issues can include revision_conflict or
                    # poorer_observation. Initial issues remain in the immutable
                    # normalized snapshot; quarantined rows have only source issues.
                    initial_issues = (captured["quality"]["issues"]
                                      if run["status"] == "completed" and captured is not None
                                      else json.loads(row["issues_json"]))
                    if (type(source.ordinal) is not int or source.ordinal != i
                            or canonical(json.loads(row["raw_json"], parse_float=Decimal)) != canonical(source.raw)
                            or (row["normalized_json"] is None) != (source.item is None)
                            or canonical(captured) != canonical(normalized)
                            or canonical(initial_issues) != canonical(source.issues)):
                        raise SafeError("staged_capture_mismatch")
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError, OverflowError):
            raise SafeError("staged_capture_mismatch") from None
        return run, rows

    def _seal_capture(self, owner_id, run_id, envelope=None):
        _run, rows = self._capture(owner_id, run_id, envelope, require_seal=False)
        self.connection.execute("INSERT INTO import_capture_seals VALUES (?,?,?)", (owner_id, run_id, len(rows)))

    def commit_export(self, envelope, *, owner_id="local", collection="x-bookmarks", allow_partial=False):
        owner_id, collection = context_value(owner_id), context_value(collection)
        self.verify()
        if any(r.item is None for r in envelope.records) and not allow_partial:
            summary = self.preview(envelope, owner_id=owner_id)
            summary.status = "refused"
            return summary
        with self.transaction():
            collection_row = self.connection.execute(
                "SELECT id FROM collections WHERE owner_id=? AND namespace='x' AND collection_key=?",
                (owner_id, collection)).fetchone()
            writes = []
            if collection_row:
                collection_id = collection_row[0]
            else:
                collection_id = uuid4().hex
                writes.append(("INSERT INTO collections VALUES (?, ?, 'x', ?, NULL, ?, ?)",
                               (collection_id, owner_id, collection, collection, now())))
            replay_key = (owner_id, collection_id, envelope.adapter, envelope.adapter_version,
                          envelope.normalizer_version, envelope.file_digest)
            # A collection created just now cannot have a run yet.
            run = self.connection.execute(
                "SELECT * FROM import_runs WHERE owner_id=? AND collection_id=? AND adapter=? "
                "AND adapter_version=? AND normalizer_version=? AND file_digest=?",
                replay_key).fetchone() if collection_row else None
            if run and run["status"] == "completed":
                self._capture(owner_id, run["id"], envelope)
                result = ImportSummary(**json.loads(run["summary_json"]))
                result.status = "replayed"
                return result
            if run:
                run_id = run["id"]
            else:
                run_id = uuid4().hex
                writes.append((
                    "INSERT INTO import_runs (id,owner_id,collection_id,adapter,adapter_version,"
                    "normalizer_version,file_digest,envelope_json,status,created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,'staged',?)",
                    (run_id, *replay_key, canonical(envelope.metadata), now())))
                writes += [(
                    "INSERT INTO import_records (id,owner_id,run_id,ordinal,raw_json,normalized_json,outcome,issues_json) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (uuid4().hex, owner_id, run_id, record.ordinal, canonical(record.raw),
                     canonical(record.item.to_dict()) if record.item else None,
                     "quarantined" if record.item is None else "partial" if record.issues else "accepted",
                     canonical(record.issues))) for record in envelope.records]
                self._batch(writes)
                # The seal is written only after the stored capture is read back and checked.
                self._seal_capture(owner_id, run_id, envelope)
        self._after_stage()
        with self.transaction():
            run, rows = self._capture(owner_id, run_id, envelope)
            if run["status"] == "completed":
                result = ImportSummary(**json.loads(run["summary_json"]))
                result.status = "replayed"
                return result
            records = tuple(SourceRecord(r["ordinal"], json.loads(r["raw_json"], parse_float=Decimal),
                NormalizedItemV1.from_dict(json.loads(r["normalized_json"])) if r["normalized_json"] else None,
                tuple(json.loads(r["issues_json"]))) for r in rows)
            staged = ImportEnvelope(json.loads(run["envelope_json"], parse_float=Decimal), records, run["file_digest"],
                                    envelope.exported_at, run["adapter"], run["adapter_version"], run["normalizer_version"])
            # Read every lookup up front under the write lock, then send all
            # writes in their original order: one atomic finalization.
            current, observations, item_ids, revision_ids = self._state(staged, owner_id, for_writes=True)
            summary, plans = plan(staged, current, {key: value.item for key, value in observations.items()},
                                  pinned=self._pins(owner_id))
            record_ids = {row["ordinal"]: row["id"] for row in rows}
            writes = [("UPDATE import_runs SET status='committing' WHERE owner_id=? AND id=?", (owner_id, run_id))]
            for action in plans:
                writes += self._record_writes(owner_id, collection_id, run_id, action, item_ids, revision_ids, record_ids)
            summary.status = "completed"
            writes.append(("UPDATE import_runs SET status='completed', summary_json=?, completed_at=? WHERE owner_id=? AND id=?",
                           (canonical(summary.to_dict()), now(), owner_id, run_id)))
            self._batch(writes)
            if self.library:
                # Phase 3: learning coverage/enqueue and effective labels join finalization's transaction
                # (never after its commit), before the search projection that indexes effective topics.
                self._sync_learning(owner_id, set(item_ids.values()))
                self._sync_organization(owner_id, set(item_ids.values()))
                self._sync_library(owner_id, set(item_ids.values()))
            self._after_record()
            return summary

    def _record_writes(self, owner_id, collection_id, run_id, action, item_ids, revision_ids, record_ids):
        """One record's finalization statements, in order.

        Lookups resolve against the state read before any write, plus the ids
        this finalization has already assigned, which is what one-by-one
        SELECTs inside the same transaction returned.
        """
        item_id = revision_id = None
        item, writes = action.source.item, []
        if item is not None:
            identity = (item.namespace, item.external_id)
            item_id = item_ids.get(identity)
            if item_id is None:
                item_id = item_ids[identity] = uuid4().hex
                writes.append(("INSERT INTO items VALUES (?,?,?,?,NULL,?)",
                               (item_id, owner_id, item.namespace, item.external_id, now())))
            key = (identity, item.schema_version, item.content_digest)
            revision_id = revision_ids.get(key)
            if revision_id is None:
                revision_id = revision_ids[key] = uuid4().hex
                writes.append(("INSERT INTO item_revisions VALUES (?,?,?,?,?,?,?,?,?)",
                    (revision_id, owner_id, item_id, item.schema_version, item.content_digest, item.original_text,
                     canonical(item.content), canonical(item.quality), now())))
            if action.select_revision:
                writes.append(("UPDATE items SET current_revision_id=? WHERE owner_id=? AND id=?",
                               (revision_id, owner_id, item_id)))
            stamp = now()
            writes.append((
                "INSERT INTO collection_items VALUES (?,?,?,?,?,NULL) "
                "ON CONFLICT(owner_id,collection_id,item_id) DO UPDATE SET last_seen_at=excluded.last_seen_at",
                (owner_id, collection_id, item_id, stamp, stamp)))
        writes.append(("UPDATE import_records SET item_id=?,revision_id=?,outcome=?,effect=?,issues_json=? "
                       "WHERE owner_id=? AND run_id=? AND ordinal=?",
                       (item_id, revision_id, action.outcome, action.effect, canonical(action.issues),
                        owner_id, run_id, action.source.ordinal)))
        if action.select_observation:
            writes.append((
                "INSERT INTO current_item_observations VALUES (?,?,?,?) "
                "ON CONFLICT(owner_id,item_id) DO UPDATE SET revision_id=excluded.revision_id, "
                "import_record_id=excluded.import_record_id",
                (owner_id, item_id, revision_id, record_ids[action.source.ordinal])))
        return writes

    def cleanup_staging(self, *, owner_id="local", commit=False):
        context_value(owner_id)
        self.verify()
        cutoff = (datetime.now(timezone.utc)-timedelta(hours=24)).isoformat(timespec="microseconds").replace("+00:00", "Z")
        query = "FROM import_runs WHERE owner_id=? AND status IN ('staged','failed') AND created_at<?"
        if not commit:
            count = self.connection.execute("SELECT count(*) "+query, (owner_id, cutoff)).fetchone()[0]
            return {"status": "dry_run", "expired_staged_runs": count}
        with self.transaction():
            cursor = self.connection.execute("DELETE "+query, (owner_id, cutoff))
            return {"status": "completed", "expired_staged_runs": cursor.rowcount}
