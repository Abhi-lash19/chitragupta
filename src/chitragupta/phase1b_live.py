"""Owner-executed Phase 1B live compatibility harness for ``chitragupta-dev``.

``python -m chitragupta.phase1b_live plan|fingerprint|run|reconcile|cleanup``.
Only the owner runs ``run``/``reconcile``/``cleanup``, and only under explicit
live approval. After an uncertain or interrupted write, ``cleanup`` refuses
until a read-only ``reconcile`` session has proven the target state. Every
session is one fresh bounded Hrana stream (``LibsqlRepository``) with its own
request cap; the whole run has a work budget plus a cleanup reserve, charged
before connecting and reconciled with exact HTTP counts afterwards.

Nothing here prints, logs, persists or raises the URL, host or token. The
private manifest (run ID, hashed target identity, budgets, inventory counts,
planned scratch objects, per-session codes/counts) is written before the first
write. The report is aggregate-only, for the independent D1-06 reviewer.
All content is invented in this module; no real export data is used.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, replace
from datetime import datetime
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import tempfile
import time
from uuid import UUID, uuid4

from .contracts import SafeError, canonical
from .ingestion import local_path, read_export
from .libsql_compat import LibsqlRepository, Phase1BConfig
from .storage import Repository, migration_files, now, statements

if os.name == "nt":
    from .windows_security import create_private_directory, create_private_file, private_path_permissions

SETTINGS = (
    "CHITRAGUPTA_DB_ENV", "CHITRAGUPTA_TURSO_DATABASE_NAME", "CHITRAGUPTA_TURSO_ENGINE",
    "CHITRAGUPTA_TURSO_DATABASE_URL", "CHITRAGUPTA_TURSO_EXPECTED_HOST", "CHITRAGUPTA_TURSO_AUTH_TOKEN",
    "CHITRAGUPTA_PHASE1B_ALLOW_REMOTE", "CHITRAGUPTA_PHASE1B_RUN_ID",
    "CHITRAGUPTA_PHASE1B_MAX_SECONDS", "CHITRAGUPTA_PHASE1B_MAX_REQUESTS",
)
# The reviewed chain, as Repository.migrate records it in the ledger (SHA-256
# of the newline-normalized text). 0001g matches docs/phase1a-closure.md.
APPROVED_MIGRATIONS = (
    ("0001_import_foundation", "6f71fa63c199335ba89d5c73aa6058debbb77ae99c75161d89949815e784e3b4"),
    ("0001a_observation_integrity", "54344222858e214450375d4b5bd14c2ec5581f82b1898d490a8a4280aebfa630"),
    ("0001b_capture_sealing", "c0da298c6c7ec1c7c6545291c152a9c4c975910e5b90ac10d0d7c240a06ef672"),
    ("0001c_run_status_transitions", "1e4c56626f798f7f1f19284e0e07a3ceeafabb7704c1a117aeb9de57f1fabbe8"),
    ("0001d_run_completion_evidence", "473f803c800941840acac0a1e7a236cabe5641391cdba8d38d0933b791bca69c"),
    ("0001e_current_selection_binding", "2da043daaa06f0ad9f39a047426270ff8485873cfc8c300ef1db2c64d0cfe145"),
    ("0001f_insert_delete_guards", "1122cd3b81fc24036df8e785862b79cb7af9d23ca00b76894cb582f58873ece4"),
    ("0001g_current_revision_required", "301301940dbe786547e357652d12a1d7cbc743250f26ae6288035dc6a31c9275"),
)
LAST_MIGRATION = APPROVED_MIGRATIONS[-1][0]
# Wall-clock wait after the last uncertain client activity before reconcile
# may read the target. An owner-reviewable assumption about server stream and
# request expiry, not live-verified; cleanup also re-checks the state digest.
RECONCILE_SETTLE_SECONDS = 120
APPLICATION_TABLES = ("collections", "items", "item_revisions", "import_runs", "import_records",
                      "collection_items", "current_item_observations", "import_capture_seals")
FTS_SHADOWS = ("data", "idx", "content", "docsize", "config")
# Run-first owner erasure, exactly as proven offline (test_staged_integrity).
ERASURE = (
    ("import_runs", "DELETE FROM import_runs WHERE owner_id=?"),
    ("collection_items", "DELETE FROM collection_items WHERE owner_id=?"),
    ("items", "UPDATE items SET current_revision_id=NULL WHERE owner_id=?"),
    ("item_revisions", "DELETE FROM item_revisions WHERE owner_id=?"),
    ("items", "DELETE FROM items WHERE owner_id=?"),
    ("collections", "DELETE FROM collections WHERE owner_id=?"),
)
LIMITATIONS = (
    "Server error text is not visible through the transport; guard and rollback probes compare state only.",
    "A deferred-FK violation at COMMIT is not probed: any COMMIT failure is terminal commit-unknown by design.",
    "Session timeout and unknown-commit are offline-proven on loopback and are not induced live.",
    "Migrated empty application tables and the ledger remain; removing them needs separate destructive approval.",
    "Reconcile waits a fixed settle allowance after the last uncertain write; server stream expiry is assumed, "
    "not live-verified. Cleanup re-reads the reconciled state digest before any DELETE or DROP.",
    "Transactions send fail-stop Hrana batches guarded by is_autocommit; preflight proves batch support "
    "read-only, but the is_autocommit condition is first exercised inside the first write transaction.",
    "A server may close a stream (null baton) outside a transaction; the next request opens a new one. Each "
    "BEGIN sets and verifies foreign_keys on its own stream; autocommit statements (the FTS probe and scratch "
    "drops) carry no foreign-key guarantee and touch only FK-free scratch objects. Closure inside a "
    "transaction stays terminal.",
)


@dataclass(frozen=True)
class Session:
    name: str
    gate: str
    cap: int
    kind: str  # "work" draws from the work budget; "cleanup" may also use the reserve.
    writes: bool


@dataclass(frozen=True)
class Plan:
    sessions: tuple[Session, ...]
    work_budget: int
    cleanup_reserve: int
    work_seconds: int

    def __post_init__(self):
        attempt = sum(s.cap for s in self.sessions if s.kind == "cleanup")
        if (len({s.name for s in self.sessions}) != len(self.sessions)
                or any(type(s.cap) is not int or not 1 <= s.cap <= 200 or s.kind not in ("work", "cleanup")
                       for s in self.sessions)
                or type(self.work_budget) is not int or self.work_budget < 1
                or type(self.cleanup_reserve) is not int or self.cleanup_reserve < 2 * attempt
                or "reconcile" not in {s.name for s in self.sessions}
                or type(self.work_seconds) is not int or self.work_seconds < 1):
            raise SafeError("invalid_run_plan")

    @property
    def total(self) -> int:
        return self.work_budget + self.cleanup_reserve

    def session(self, name: str) -> Session:
        return next(s for s in self.sessions if s.name == name)

    def to_dict(self) -> dict:
        return {"sessions": [asdict(s) for s in self.sessions], "work_budget": self.work_budget,
                "cleanup_reserve": self.cleanup_reserve, "total_budget": self.total,
                "work_seconds": self.work_seconds}


# Caps are about 1.5x the HTTP requests measured on loopback with fail-stop
# batching (D-40) and the one-request session check (D-43); counts are
# deterministic for an empty target, see tests/test_phase1b_live.py. Measured:
# 5, 12, 23, 20, 20, 33, 25, 15, 3; reconcile 9; cleanup 12 (14 with FTS
# objects present, 19 after reconcile, which re-reads the state first),
# residue 7. A server that closes idle streams only removes close requests.
# The longest transaction is 9 requests (45 before batching). W is the sum of
# work caps; R covers two complete reconcile + cleanup + residue attempts
# (2 x (15 + 40 + 12)).
PLAN = Plan(
    sessions=(
        Session("preflight", "D1-01", 10, "work", False),
        Session("legacy_schema", "D1-03", 20, "work", True),
        Session("upgrade_and_checksum", "D1-03", 40, "work", True),
        Session("owner_a_commit_replay", "D1-02", 35, "work", True),
        Session("owner_b_commit_replay", "D1-02", 35, "work", True),
        Session("overlap_preview_legacy", "D1-02", 55, "work", True),
        Session("rollback_and_guards", "D1-02", 40, "work", True),
        Session("fts5_probe", "D1-03", 25, "work", True),
        Session("request_cap_probe", "D1-04", 3, "work", False),
        Session("reconcile", "D1-05", 15, "cleanup", False),
        Session("cleanup", "D1-05", 40, "cleanup", True),
        Session("residue", "D1-05", 12, "cleanup", False),
    ),
    work_budget=263,
    cleanup_reserve=134,
    work_seconds=1800,
)


def load_config(environ=None) -> Phase1BConfig:
    environ = os.environ if environ is None else environ
    return Phase1BConfig.from_mapping({name: environ[name] for name in SETTINGS if name in environ})


def scratch(run_id: str) -> dict:
    """Every synthetic identity and scratch object a run may create."""
    tag = UUID(run_id).hex
    fts = f"cg_p1b_{tag}_fts"
    return {
        "owners": [f"phase1b:{run_id}:a", f"phase1b:{run_id}:b", f"phase1b:{run_id}:legacy"],
        "collection_keys": [f"phase1b-{run_id}", f"phase1b-{run_id}-legacy", f"phase1b-{run_id}-rollback"],
        "row_ids": {
            "legacy_collection": f"p1b-{tag}-legacy-collection",
            "legacy_run": f"p1b-{tag}-legacy-run",
            "legacy_records": [f"p1b-{tag}-legacy-record-{i}" for i in range(len(LEGACY_ROWS))],
            "rollback_collection": f"p1b-{tag}-rollback-collection",
            "guard_run": f"p1b-{tag}-guard-run",
        },
        "fts_objects": [fts] + [f"{fts}_{suffix}" for suffix in FTS_SHADOWS],
    }


# -- invented content ----------------------------------------------------------

def _row(number: int, **changes) -> dict:
    post_id = str(10 ** 24 + number)  # Decimal string well beyond int64.
    row = {"id": post_id, "url": f"https://x.com/synthetic_author/status/{post_id}",
           "author": "synthetic_author", "authorName": "Synthetic Example ✓", "authorAvatar": None,
           "createdAt": "2025-01-01T12:00:00Z", "text": f"Invented note {number}: नमस्ते 𝄞 ünïcödé",
           "replies": 0, "retweets": 0, "likes": None, "bookmarks": 1, "views": 2,
           "isRetweet": False, "isReply": False, "promoted": False, "media": [],
           "source": "synthetic", "enriched": False}
    row.update(changes)
    return row


SOURCE_ROWS = (
    _row(1),
    _row(2, text=""),  # Metadata-only.
    _row(3, id="not-a-decimal-identity"),  # Quarantined.
    _row(4, enriched=True, authorId="1000000000000000000000100", lang="hi", quotes=0, isQuote=False,
         conversationId=str(10 ** 24 + 4), mediaTypes=[], hashtags=["invented"], mentions=[],
         links=["https://example.invalid/invented"]),
)
LATER_ROWS = (_row(1), _row(5))  # Partial overlap with SOURCE_ROWS.
LEGACY_ROWS = (_row(1), _row(2, text=""))
FTS_ROWS = ("cgprobe नमस्ते alpha", "cgprobe beta 𝄞", "cgprobe gamma")


def synthetic_envelopes(directory: Path) -> dict:
    """Build every envelope through the real bounded ingestion path."""
    result = {}
    for name, rows in (("source", SOURCE_ROWS), ("later", LATER_ROWS), ("legacy", LEGACY_ROWS)):
        payload = {"generatedAt": "2025-02-01T00:00:00Z", "owner": "synthetic", "folder": None,
                   "count": len(rows), "tweets": list(rows)}
        path = directory / f"{name}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        result[name] = read_export(path)
    return result


def guard_probes(names: dict) -> tuple:
    """(probe, SQL, parameters, guard expected to refuse it); each must be refused."""
    owner, key = names["owners"][0], names["collection_keys"][0]
    stamp = "2025-01-01T00:00:00.000000Z"
    return (
        ("revision_update", "UPDATE item_revisions SET quality_json=quality_json WHERE owner_id=?",
         (owner,), "immutable_revision"),
        ("sealed_record_delete", "DELETE FROM import_records WHERE owner_id=? AND run_id IN "
         "(SELECT id FROM import_runs WHERE owner_id=? AND status='completed')",
         (owner, owner), "sealed_capture"),
        ("current_revision_clear", "UPDATE items SET current_revision_id=NULL "
         "WHERE owner_id=? AND current_revision_id IS NOT NULL", (owner,), "current_revision_required"),
        ("completed_run_insert", "INSERT INTO import_runs (id,owner_id,collection_id,adapter,adapter_version,"
         "normalizer_version,file_digest,envelope_json,status,summary_json,created_at,completed_at) "
         "SELECT ?,owner_id,id,'xutil_json','1','2',?,'{}','completed','{}',?,? FROM collections "
         "WHERE owner_id=? AND collection_key=?",
         (names["row_ids"]["guard_run"], "0" * 64, stamp, stamp, owner, key), "invalid_new_run"),
    )


# -- private local files -------------------------------------------------------

def manifest_path(directory: Path, run_id: str) -> Path:
    return directory / f"phase1b-{run_id}.json"


def report_path(directory: Path, run_id: str) -> Path:
    return directory / f"phase1b-{run_id}-report.json"


def _create_private(path: Path) -> bool:
    if os.name == "nt":
        return create_private_file(path)
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600))
    except FileExistsError:
        return False
    return True


def _private_file(path: Path) -> bool:
    info = path.lstat()
    if os.name == "nt":
        return (stat.S_ISREG(info.st_mode) and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and private_path_permissions(path))
    return stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not stat.S_IMODE(info.st_mode) & 0o077


def _private_directory(path: Path, *, create: bool = True) -> None:
    try:
        if create and not path.exists() and not path.is_symlink():
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if os.name == "nt":
                create_private_directory(path)
            else:
                path.mkdir(mode=0o700)
        info = path.lstat()
        private = (stat.S_ISDIR(info.st_mode) and not path.is_symlink() and (
            not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT and private_path_permissions(path)
            if os.name == "nt" else info.st_uid == os.getuid() and not stat.S_IMODE(info.st_mode) & 0o077))
    except OSError:
        raise SafeError("manifest_unavailable") from None
    if not private:
        raise SafeError("manifest_dir_not_private")


def _write_json(path: Path, document: dict) -> None:
    data = json.dumps(document, indent=2, sort_keys=True) + "\n"
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        if not _create_private(temp):
            raise OSError("temporary file exists")
        try:
            with open(temp, "w", encoding="utf-8") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()
    except OSError:
        raise SafeError("manifest_unavailable") from None


# -- repository helpers (work with native and remote repositories) ---------------

def _inventory(repository) -> list:
    return sorted((row[0], row[1]) for row in
                  repository.connection.execute("SELECT type, name FROM sqlite_master").fetchall())


def _ledger(repository) -> list:
    return [tuple(row) for row in repository.connection.execute(
        "SELECT version, checksum, applied_at FROM schema_migrations ORDER BY version").fetchall()]


def _local_ledger() -> list:
    return [(name, hashlib.sha256(sql.encode()).hexdigest()) for name, sql in migration_files()]


def _check_chain() -> None:
    """Refuse unless the local chain is exactly the reviewed, pinned chain."""
    try:
        chain = tuple(_local_ledger())
    except (OSError, ValueError):
        raise SafeError("migration_chain_unexpected") from None
    if chain != APPROVED_MIGRATIONS:
        raise SafeError("migration_chain_unexpected")


def _prefix_objects(count: int) -> set:
    """Object names the first ``count`` approved migrations (plus their ledger) create."""
    connection = sqlite3.connect(":memory:")
    try:
        if count:
            connection.execute("CREATE TABLE schema_migrations "
                               "(version TEXT NOT NULL PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)")
        for _name, sql in migration_files()[:count]:
            for statement in statements(sql):
                connection.execute(statement)
        return {(kind, name) for kind, name in connection.execute("SELECT type, name FROM sqlite_master")
                if not name.startswith("sqlite_")}
    finally:
        connection.close()


def _application_objects() -> set:
    return _prefix_objects(len(APPROVED_MIGRATIONS))


def _owner_digest(repository, owners, tables=APPLICATION_TABLES) -> str:
    result = hashlib.sha256()
    found = repository._batch([(f"SELECT * FROM {table} WHERE owner_id IN (?,?,?) ORDER BY rowid", tuple(owners))
                               for table in tables])
    for table, rows in zip(tables, found):
        result.update(canonical([table, [list(row) for row in rows]]).encode("utf-8"))
    return result.hexdigest()


def _names_digest(objects) -> str:
    return hashlib.sha256(canonical([list(o) for o in objects]).encode("utf-8")).hexdigest()


def _target_state(repository, names) -> tuple[str, dict]:
    """Read-only proof of the durable outcome; any doubt raises a fixed code.

    Scope: only application objects and an all-or-none set of listed FTS
    objects. Schema: the ledger is an exact prefix of the pinned chain and the
    objects are exactly those that prefix creates. Isolation: no other owner's
    rows. Consistency: no transient run status, foreign keys and integrity ok.
    The digest lets cleanup prove the state has not moved since reconciliation.
    """
    db = repository.connection
    user = {o for o in _inventory(repository) if not o[1].startswith("sqlite_")}
    fts = {("table", name) for name in names["fts_objects"]}
    present_fts = user & fts
    if present_fts and present_fts != fts:
        raise SafeError("reconciliation_scope_unexpected")
    has_ledger = ("table", "schema_migrations") in user
    ledger = _ledger(repository) if has_ledger else []
    if (has_ledger and not ledger) or [row[:2] for row in ledger] != list(APPROVED_MIGRATIONS[:len(ledger)]):
        raise SafeError("reconciliation_ledger_mismatch")
    if user - fts != _prefix_objects(len(ledger)):
        raise SafeError("reconciliation_schema_mismatch")
    owners = tuple(names["owners"])
    tables = tuple(t for t in APPLICATION_TABLES if ("table", t) in user)
    statuses, foreign, owned = {}, 0, 0
    if tables:
        foreign, owned = db.execute("SELECT " + ", ".join(
            " + ".join(f"(SELECT count(*) FROM {t} WHERE owner_id {op} (?,?,?))" for t in tables)
            for op in ("NOT IN", "IN")), owners * (2 * len(tables))).fetchone()
    if foreign:
        raise SafeError("reconciliation_isolation_lost")
    if "import_runs" in tables:
        statuses = {row[0]: row[1] for row in db.execute(
            "SELECT status, count(*) FROM import_runs WHERE owner_id IN (?,?,?) GROUP BY status", owners).fetchall()}
    if (set(statuses) - {"staged", "completed"} or db.execute("PRAGMA foreign_key_check").fetchall()
            or [tuple(row) for row in db.execute("PRAGMA integrity_check").fetchall()] != [("ok",)]):
        raise SafeError("reconciliation_inconsistent")
    digest = hashlib.sha256(canonical([sorted(list(o) for o in user), [list(row) for row in ledger],
                                       _owner_digest(repository, owners, tables)]).encode("utf-8")).hexdigest()
    return digest, {"ledger_rows": len(ledger), "fts_objects": len(present_fts), "owner_rows": owned,
                    "run_statuses": dict(sorted(statuses.items()))}


# -- session steps ---------------------------------------------------------------

def _preflight(repository, _ctx) -> dict:
    version = repository.connection.execute("SELECT sqlite_version()").fetchone()[0]
    # Every later transaction sends fail-stop Hrana batches; prove the server
    # accepts one (read-only) before anything is written.
    if [rows[0][0] for rows in repository._batch([("SELECT 1", ()), ("SELECT 2", ())])] != [1, 2]:
        raise SafeError("d1_01_batch_unsupported")
    objects = _inventory(repository)
    internal = [o for o in objects if o[1].startswith("sqlite_")]
    result = {"sqlite_version": str(version), "foreign_keys": "on", "hrana_batch": "fail_stop_ok",
              "object_count": len(objects),
              "internal_object_count": len(internal), "object_names_sha256": _names_digest(objects),
              "classification": "empty" if len(internal) == len(objects) else "not_isolated"}
    if result["classification"] == "empty":
        result["internal_objects"] = [list(o) for o in internal]
    return result


def _legacy_schema(repository, ctx) -> dict:
    repository.migrate(migration_files()[:2])
    legacy, ids = ctx["envelopes"]["legacy"], ctx["names"]["row_ids"]
    owner, key = ctx["names"]["owners"][2], ctx["names"]["collection_keys"][1]
    # An interrupted capture in the published 0001a schema, before sealing.
    with repository.transaction():
        repository._batch([
            ("INSERT INTO collections VALUES (?,?,'x',?,NULL,?,?)",
             (ids["legacy_collection"], owner, key, key, now())),
            ("INSERT INTO import_runs VALUES (?,?,?,?,?,?,?,?,'staged',NULL,?,NULL)",
             (ids["legacy_run"], owner, ids["legacy_collection"], legacy.adapter, legacy.adapter_version,
              legacy.normalizer_version, legacy.file_digest, canonical(legacy.metadata), now())),
        ] + [("INSERT INTO import_records VALUES (?,?,?,?,NULL,NULL,?,?,'partial',NULL,?)",
              (record_id, owner, ids["legacy_run"], record.ordinal, canonical(record.raw),
               canonical(record.item.to_dict()), canonical(record.issues)))
             for record_id, record in zip(ids["legacy_records"], legacy.records)])
    if [row[:2] for row in _ledger(repository)] != _local_ledger()[:2]:
        raise SafeError("d1_03_ledger_mismatch")
    return {"ledger_rows": 2, "legacy_records": len(legacy.records)}


def _upgrade_and_checksum(repository, ctx) -> dict:
    repository.migrate()
    first = _ledger(repository)
    repository.migrate()
    repository.verify()
    if [row[:2] for row in first] != _local_ledger() or _ledger(repository) != first:
        raise SafeError("d1_03_ledger_mismatch")
    altered = migration_files()
    altered[-1] = (altered[-1][0], altered[-1][1] + "\n-- phase1b checksum probe\n")
    try:
        repository.migrate(altered)
    except SafeError as error:
        if error.code != "migration_checksum_mismatch":
            raise
    else:
        raise SafeError("d1_03_checksum_not_refused")
    if _ledger(repository) != first:
        raise SafeError("d1_03_ledger_changed")
    sealed = repository.connection.execute(
        "SELECT count(*) FROM import_capture_seals WHERE owner_id=?", (ctx["names"]["owners"][2],)).fetchone()[0]
    return {"ledger_rows": len(first), "repeat_noop": True, "checksum_refusal": "migration_checksum_mismatch",
            "legacy_captures_sealed": sealed}


def _owner_commit_replay(index: int):
    def step(repository, ctx) -> dict:
        owner, key = ctx["names"]["owners"][index], ctx["names"]["collection_keys"][0]
        source = ctx["envelopes"]["source"]
        first = repository.commit_export(source, owner_id=owner, collection=key, allow_partial=True).to_dict()
        again = repository.commit_export(source, owner_id=owner, collection=key, allow_partial=True).to_dict()
        if first["status"] != "completed" or again != {**first, "status": "replayed"}:
            raise SafeError("d1_02_replay_mismatch")
        return {"commit": first, "replay": again["status"]}
    return step


def _overlap_preview_legacy(repository, ctx) -> dict:
    (a, b, legacy_owner), keys = ctx["names"]["owners"], ctx["names"]["collection_keys"]
    later, legacy = ctx["envelopes"]["later"], ctx["envelopes"]["legacy"]
    preview = repository.preview(later, owner_id=b).to_dict()
    overlap = repository.commit_export(later, owner_id=a, collection=keys[0]).to_dict()
    finalized = repository.commit_export(legacy, owner_id=legacy_owner, collection=keys[1]).to_dict()
    replay = repository.commit_export(legacy, owner_id=legacy_owner, collection=keys[1]).to_dict()
    if (overlap["status"] != "completed" or finalized["status"] != "completed"
            or replay != {**finalized, "status": "replayed"}):
        raise SafeError("d1_02_contract_mismatch")
    return {"preview": preview, "overlap": overlap, "legacy_finalize": finalized, "legacy_replay": replay["status"]}


def _rollback_and_guards(repository, ctx) -> dict:
    names, db = ctx["names"], repository.connection
    owners, owner, key = names["owners"], names["owners"][0], names["collection_keys"][0]
    rollback_id = names["row_ids"]["rollback_collection"]
    try:
        with repository.transaction():
            for _ in range(2):  # The duplicate key fails, so the first insert must roll back.
                db.execute("INSERT INTO collections VALUES (?,?,'x',?,NULL,'rollback probe',?)",
                           (rollback_id, owner, names["collection_keys"][2], now()))
    except SafeError as error:
        if error.code != "remote_operation_failed":
            raise
    else:
        raise SafeError("d1_02_rollback_probe_not_refused")
    if db.execute("SELECT count(*) FROM collections WHERE id=?", (rollback_id,)).fetchone()[0] != 0:
        raise SafeError("d1_02_rollback_failed")

    targets = db.execute(
        "SELECT (SELECT count(*) FROM item_revisions WHERE owner_id=?), "
        "(SELECT count(*) FROM import_records r JOIN import_runs u ON u.owner_id=r.owner_id AND u.id=r.run_id "
        "WHERE r.owner_id=? AND u.status='completed'), "
        "(SELECT count(*) FROM items WHERE owner_id=? AND current_revision_id IS NOT NULL), "
        "(SELECT count(*) FROM collections WHERE owner_id=? AND collection_key=?)",
        (owner, owner, owner, owner, key)).fetchone()
    if any(count < 1 for count in targets):
        raise SafeError("d1_02_probe_precondition")
    before = _owner_digest(repository, owners)
    refused = []
    for name, sql, parameters, _guard in guard_probes(names):
        try:
            with repository.transaction():
                db.execute(sql, parameters)
                raise SafeError("d1_02_guard_not_enforced")  # Rolls the probe back.
        except SafeError as error:
            if error.code != "remote_operation_failed":
                raise
        if _owner_digest(repository, owners) != before:
            raise SafeError("d1_02_guard_state_changed")
        refused.append(name)
    return {"rollback": "statement_error_rolled_back", "guards_refused": refused, "owner_digest_unchanged": True}


def _fts5_probe(repository, ctx) -> dict:
    listed = ctx["names"]["fts_objects"]
    table, db = listed[0], repository.connection
    pattern = (table.replace("_", "\\_") + "%",)
    query = f"SELECT rowid FROM \"{table}\" WHERE \"{table}\" MATCH 'cgprobe' ORDER BY rowid"
    db.execute(f'CREATE VIRTUAL TABLE "{table}" USING fts5(body)')
    created = sorted(row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE name LIKE ? ESCAPE '\\'", pattern).fetchall())
    if created != sorted(listed):
        raise SafeError("d1_03_fts_objects_unexpected")
    for rowid, body in enumerate(FTS_ROWS, 1):
        db.execute(f'INSERT INTO "{table}"(rowid, body) VALUES (?, ?)', (rowid, body))
    hits = [row[0] for row in db.execute(query).fetchall()]
    db.execute(f'UPDATE "{table}" SET body=? WHERE rowid=?', ("updated beta 𝄞", 2))
    db.execute(f'DELETE FROM "{table}" WHERE rowid=?', (3,))
    db.execute(f"INSERT INTO \"{table}\"(\"{table}\") VALUES ('rebuild')")
    db.execute(f"INSERT INTO \"{table}\"(\"{table}\") VALUES ('integrity-check')")
    after = [row[0] for row in db.execute(query).fetchall()]
    db.execute(f'DROP TABLE "{table}"')
    remaining = db.execute("SELECT count(*) FROM sqlite_master WHERE name LIKE ? ESCAPE '\\'", pattern).fetchone()[0]
    if hits != [1, 2, 3] or after != [1] or remaining != 0:
        raise SafeError("d1_03_fts_mismatch")
    return {"objects_created": len(created), "match_before": len(hits), "match_after": len(after),
            "rebuild": "ok", "integrity_check": "ok", "objects_remaining": remaining}


def _request_cap_probe(repository, _ctx) -> dict:
    # The session check is one request, so two statements fill the cap of 3.
    repository.connection.execute("SELECT 1").fetchone()
    repository.connection.execute("SELECT 2").fetchone()
    try:
        repository.connection.execute("SELECT 3")
    except SafeError as error:
        if error.code != "remote_request_limit":
            raise
    else:
        raise SafeError("d1_04_request_cap_not_enforced")
    return {"local_refusal": "remote_request_limit", "tls_exact_host": "enforced_by_transport",
            "timeout": "offline_proven_not_induced_live", "unknown_commit": "offline_proven_not_induced_live"}


def _reconcile(repository, ctx) -> dict:
    digest, outcome = _target_state(repository, ctx["names"])
    return {"state_sha256": digest, **outcome}


def _cleanup(repository, ctx) -> dict:
    names, db = ctx["names"], repository.connection
    if ctx.get("reconciled") is not None:  # Read-only, before any DELETE or DROP.
        if _target_state(repository, names)[0] != ctx["reconciled"]:
            raise SafeError("reconciliation_stale")
    objects = _inventory(repository)
    allowed = _application_objects() | {("table", name) for name in names["fts_objects"]}
    if any(not name.startswith("sqlite_") and (kind, name) not in allowed for kind, name in objects):
        raise SafeError("cleanup_scope_unexpected")  # Before any DELETE or DROP.
    tables = {name for kind, name in objects if kind == "table"}
    for owner in names["owners"]:
        with repository.transaction():  # One atomic, fail-stop erasure batch per owner.
            repository._batch([(sql, (owner,)) for table, sql in ERASURE if table in tables])
    dropped, virtual = 0, names["fts_objects"][0]
    if virtual in tables:  # The virtual table owns (and drops) its shadow tables.
        db.execute(f'DROP TABLE "{virtual}"')
        dropped += 1
        tables = {name for kind, name in _inventory(repository) if kind == "table"}
    for name in names["fts_objects"][1:]:
        if name in tables:  # Orphaned shadow tables that the manifest lists.
            db.execute(f'DROP TABLE "{name}"')
            dropped += 1
    return {"owners_erased": len(names["owners"]), "scratch_objects_dropped": dropped}


def _residue(repository, ctx) -> dict:
    names, db = ctx["names"], repository.connection
    objects = _inventory(repository)
    allowed = _application_objects()
    tables = [t for t in APPLICATION_TABLES if ("table", t) in objects]
    rows = 0
    if tables:
        rows = db.execute("SELECT " + " + ".join(
            f"(SELECT count(*) FROM {t} WHERE owner_id IN (?,?,?))" for t in tables),
            tuple(names["owners"]) * len(tables)).fetchone()[0]
    prefix = names["fts_objects"][0][:len("cg_p1b_") + 32]
    scratch_objects = sum(1 for _kind, name in objects if name.startswith(prefix))
    unexpected = sum(1 for o in objects if not o[1].startswith("sqlite_") and o not in allowed)
    violations = db.execute("PRAGMA foreign_key_check").fetchall()
    integrity = [tuple(row) for row in db.execute("PRAGMA integrity_check").fetchall()]
    ledger = len(_ledger(repository)) if ("table", "schema_migrations") in objects else 0
    if rows or scratch_objects:
        raise SafeError("residue_remaining")
    if unexpected:
        raise SafeError("residue_scope_unexpected")
    if violations:
        raise SafeError("residue_foreign_key_violation")
    if integrity != [("ok",)]:
        raise SafeError("residue_integrity_failed")
    return {"owner_rows": 0, "scratch_objects": 0, "foreign_key_check": "empty", "integrity_check": "ok",
            "ledger_rows": ledger, "application_objects": sum(1 for o in objects if o in allowed)}


WORK = (
    ("legacy_schema", _legacy_schema, True),
    ("upgrade_and_checksum", _upgrade_and_checksum, True),
    ("owner_a_commit_replay", _owner_commit_replay(0), True),
    ("owner_b_commit_replay", _owner_commit_replay(1), True),
    ("overlap_preview_legacy", _overlap_preview_legacy, True),
    ("rollback_and_guards", _rollback_and_guards, False),
    ("fts5_probe", _fts5_probe, False),
    ("request_cap_probe", _request_cap_probe, False),
)


# -- run state -------------------------------------------------------------------

class _Run:
    def __init__(self, config, directory, plan, factory, document):
        self.config, self.plan, self.factory, self.document = config, plan, factory, document
        self.manifest = manifest_path(directory, config.run_id)
        self.report_file = report_path(directory, config.run_id)
        self.started = time.monotonic()

    def save(self):
        _write_json(self.manifest, self.document)

    def report(self) -> dict:
        doc = self.document
        return {"format": "chitragupta-phase1b-live-report-v1", "run_id": doc["run_id"],
                "target_fingerprint": doc["target_fingerprint"], "state": doc["state"],
                "reconciliation_required": _reconciliation_required(doc, self.plan),
                "budget": {k: v for k, v in doc["plan"].items() if k != "sessions"},
                "consumed_requests": doc["consumed_requests"], "preflight": {
                    k: v for k, v in (doc["preflight"] or {}).items() if k != "internal_objects"},
                "sessions": doc["sessions"], "limitations": list(LIMITATIONS)}

    def write_report(self) -> dict:
        report = self.report()
        _write_json(self.report_file, report)
        return report

    def session(self, name, step, ctx, *, expected=None):
        spec, doc = self.plan.session(name), self.document
        cap = min(spec.cap, self.config.max_requests)
        seconds = self.config.max_seconds
        code = None
        try:
            _check_chain()  # Re-checked per session: the local files must not change mid-run.
        except SafeError as error:
            code = error.code
        if code is None and doc["consumed_requests"] + cap > (
                self.plan.work_budget if spec.kind == "work" else self.plan.total):
            code = "run_budget_exhausted"
        elif code is None and spec.kind == "work":
            seconds = min(seconds, math.floor(self.plan.work_seconds - (time.monotonic() - self.started)))
            if seconds < 1:
                code = "run_time_budget_exhausted"
        entry = {"name": name, "gate": spec.gate, "cap": cap}
        doc["sessions"].append(entry)
        if code is not None:  # Refused before connecting: nothing is charged.
            entry.update(status="refused", code=code, requests=0, requests_known=True, elapsed_seconds=0)
            self._stop(spec, entry)
            raise SafeError(code)
        # Charge the full cap before connecting, so an interrupted process
        # leaves a manifest that never under-reports spending.
        doc["writes_started"] = doc["writes_started"] or spec.writes
        entry.update(status="started", requests=cap, requests_known=False, elapsed_seconds=None,
                     started_at=now(), seconds=seconds)
        doc["consumed_requests"] += cap
        self.save()
        session_config = replace(self.config, max_requests=cap, max_seconds=seconds)
        connector = None
        if self.factory is not None:
            connector = lambda *_a, **_k: self.factory(session_config)  # noqa: E731
        started, repository, result = time.monotonic(), None, None
        try:
            repository = LibsqlRepository(session_config, connector=connector)
            with repository:
                result = step(repository, ctx)
                if expected is not None and result != expected:
                    raise SafeError("contract_divergence")
        except SafeError as error:
            code = error.code
        except Exception:
            code = "harness_internal_error"  # Never echo values from unexpected errors.
        entry["elapsed_seconds"] = round(time.monotonic() - started, 3)
        count = None if repository is None else repository.connection.transport_request_count
        if count is not None:
            doc["consumed_requests"] += count - cap
            entry.update(requests=count, requests_known=True,
                         server_stream_closures=repository.connection.transport_server_closures)
        if code is None and (count is None or count > cap):
            code = "session_accounting_failed"
        if code is not None:
            adapter = None if repository is None else repository.connection
            entry.update(status="failed", code=code,
                         commit_unknown=bool(adapter and adapter.commit_unknown),
                         transaction_unknown=bool(adapter and adapter.transaction_unknown))
            self._stop(spec, entry)
            raise SafeError(code)
        entry.update(status="passed", result=result)
        self.save()
        return result

    def _stop(self, spec, entry):
        code, doc = entry["code"], self.document
        uncertain = bool(entry.get("commit_unknown") or entry.get("transaction_unknown")
                         or (code.startswith("remote_") and code != "remote_operation_failed")
                         or code.startswith("reconciliation_"))
        if entry["status"] == "failed":
            entry.update(uncertain=uncertain, stopped_at=now())
        if uncertain:  # No cleanup SQL until a read-only reconcile proves the outcome again.
            doc["reconciliation_required"] = True
            doc.pop("reconciled", None)
        if spec.name == "reconcile":
            doc["state"] = "reconciliation_failed"
        elif spec.kind == "cleanup":
            doc["state"] = "cleanup_uncertain" if uncertain else "cleanup_failed"
        else:
            doc["state"] = "stopped_uncertain" if uncertain else "stopped"
        self.save()

    def clean(self, ctx):
        self.session("cleanup", _cleanup, ctx)
        self.document.pop("reconciled", None)  # The erasure committed; the old proof is spent.
        ctx = {**ctx, "reconciled": None}
        result = self.session("residue", _residue, ctx)
        self.document["state"] = "cleaned"
        self.save()
        return result


def _check_target(config, expected: str, factory) -> None:
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise SafeError("invalid_fingerprint")
    if not hmac.compare_digest(config.target_fingerprint, expected):
        raise SafeError("fingerprint_mismatch")
    if factory is not None and not config.expected_host.endswith(".invalid"):
        raise SafeError("remote_test_double_refused")
    _check_chain()


def _pending(document, plan) -> list:
    """Write sessions whose process ended mid-session: their outcome is unknown."""
    return [e for e in document["sessions"] if e["status"] == "started" and plan.session(e["name"]).writes]


def _reconciliation_required(document, plan) -> bool:
    return document.get("writes_started") is True and (
        document.get("reconciliation_required") is True or bool(_pending(document, plan)))


def _epoch(stamp) -> float:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def _settled_at(document, plan) -> float:
    """Last possible client write activity, plus the settle allowance."""
    latest = 0.0
    for entry in document["sessions"]:
        if not plan.session(entry["name"]).writes:
            continue
        if entry["status"] == "started":
            latest = max(latest, _epoch(entry["started_at"]) + entry["seconds"])
        elif entry.get("uncertain") is True:
            latest = max(latest, _epoch(entry["stopped_at"]))
    return latest + RECONCILE_SETTLE_SECONDS


def _valid_sessions(document, plan) -> bool:
    caps, total = {s.name: s.cap for s in plan.sessions}, 0
    for entry in document["sessions"]:
        if (not isinstance(entry, dict) or entry.get("name") not in caps
                or entry.get("status") not in ("refused", "started", "failed", "passed", "interrupted")
                or type(entry.get("requests")) is not int or not 0 <= entry["requests"] <= caps[entry["name"]]):
            return False
        total += entry["requests"]
        try:
            if entry["status"] == "started":
                _epoch(entry["started_at"])
                if type(entry["seconds"]) is not int:
                    return False
            if entry.get("uncertain") is True:
                _epoch(entry["stopped_at"])
        except (KeyError, AttributeError, TypeError, ValueError):
            return False
    # Spending is charged per session, so the totals must reconcile exactly.
    return total == document["consumed_requests"] <= plan.total


def _load_manifest(directory: Path, config, names, plan) -> dict:
    _private_directory(directory, create=False)
    path = manifest_path(directory, config.run_id)
    try:
        if path.is_symlink() or not path.is_file():
            raise SafeError("manifest_missing")
        if not _private_file(path):
            raise SafeError("manifest_not_private")
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise SafeError("manifest_invalid") from None
    if (not isinstance(document, dict) or document.get("format") != "chitragupta-phase1b-live-manifest-v1"
            or document.get("run_id") != config.run_id
            or not hmac.compare_digest(str(document.get("target_fingerprint")), config.target_fingerprint)
            or document.get("scratch") != names or document.get("plan") != plan.to_dict()
            or type(document.get("consumed_requests")) is not int or not isinstance(document.get("sessions"), list)
            or not _valid_sessions(document, plan)):
        raise SafeError("manifest_invalid")
    return document


def run_live(config: Phase1BConfig, directory: Path, expected: str, *, transport_factory=None,
             plan: Plan = PLAN) -> dict:
    _check_target(config, expected, transport_factory)
    names = scratch(config.run_id)
    _private_directory(directory)
    path = manifest_path(directory, config.run_id)
    try:
        claimed = not path.exists() and not path.is_symlink() and _create_private(path)
    except OSError:
        raise SafeError("manifest_unavailable") from None
    if not claimed:
        raise SafeError("run_id_reused")
    document = {"format": "chitragupta-phase1b-live-manifest-v1", "run_id": config.run_id,
                "target_fingerprint": config.target_fingerprint, "plan": plan.to_dict(),
                "consumed_requests": 0, "state": "claimed", "writes_started": False,
                "reconciliation_required": False, "preflight": None, "scratch": names, "sessions": []}
    run = _Run(config, directory, plan, transport_factory, document)
    run.save()
    try:
        with tempfile.TemporaryDirectory() as temporary:
            ctx = {"names": names, "envelopes": synthetic_envelopes(Path(temporary))}
            preflight = run.session("preflight", _preflight, ctx)
            document["preflight"] = preflight
            if preflight["classification"] != "empty":
                document["state"] = "preflight_refused"
                run.save()
                raise SafeError("target_not_isolated")
            document["state"] = "running"
            run.save()
            # A native local repository runs the same contract steps first;
            # any remote divergence stops the run.
            with Repository(Path(temporary) / "reference" / "reference.sqlite3") as reference:
                for name, step, compare in WORK:
                    expected_result = None
                    if compare:
                        try:
                            expected_result = step(reference, ctx)
                        except Exception:
                            raise SafeError("local_reference_failed") from None
                    run.session(name, step, ctx, expected=expected_result)
            document["state"] = "work_passed"
            run.save()
            run.clean(ctx)
    except BaseException:
        if document["state"] in ("claimed", "running", "work_passed"):
            # An interrupt inside a write session leaves its outcome unknown.
            document["state"] = "stopped_uncertain" if _pending(document, plan) else "stopped"
            run.save()
        run.write_report()
        raise
    return run.write_report()


def reconcile_live(config: Phase1BConfig, directory: Path, expected: str, *, transport_factory=None,
                   plan: Plan = PLAN) -> dict:
    """Read-only proof of the outcome after an uncertain or interrupted write."""
    _check_target(config, expected, transport_factory)
    names = scratch(config.run_id)
    document = _load_manifest(directory, config, names, plan)
    if not _reconciliation_required(document, plan):
        raise SafeError("reconciliation_not_required")
    if time.time() < _settled_at(document, plan):
        raise SafeError("reconciliation_not_settled")  # Before connecting; nothing is charged.
    run = _Run(config, directory, plan, transport_factory, document)
    try:
        result = run.session("reconcile", _reconcile, {"names": names})
        for entry in _pending(document, plan):
            entry["status"] = "interrupted"  # Outcome now proven; the full cap stays charged.
        document.update(reconciliation_required=False, state="reconciled",
                        reconciled={"digest": result["state_sha256"], "at": now()})
        run.save()
    finally:
        run.write_report()
    return run.report()


def cleanup_live(config: Phase1BConfig, directory: Path, expected: str, *, transport_factory=None,
                 plan: Plan = PLAN) -> dict:
    _check_target(config, expected, transport_factory)
    names = scratch(config.run_id)
    document = _load_manifest(directory, config, names, plan)
    if document.get("writes_started") is not True:
        raise SafeError("cleanup_not_required")
    if _reconciliation_required(document, plan):
        raise SafeError("reconciliation_required")  # Fail closed: no connection, no cleanup SQL.
    run = _Run(config, directory, plan, transport_factory, document)
    try:
        run.clean({"names": names, "reconciled": (document.get("reconciled") or {}).get("digest")})
    finally:
        run.write_report()
    return run.report()


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        raise SafeError("invalid_arguments")


def parser():
    result = SafeParser(prog="chitragupta.phase1b_live",
                        description="Owner-executed Phase 1B dev-only live compatibility harness.")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="Print sessions, caps and budgets; reads no environment.")
    commands.add_parser("fingerprint", help="Validate settings and print only the hashed target identity.")
    for name in ("run", "reconcile", "cleanup"):
        command = commands.add_parser(name)
        command.add_argument("--manifest-dir", required=True)
        command.add_argument("--expect-fingerprint", required=True)
    return result


def main(argv=None, *, environ=None, transport_factory=None, plan: Plan = PLAN) -> int:
    try:
        args = parser().parse_args(argv)
        if args.command == "plan":
            result = plan.to_dict()
        else:
            config = load_config(environ)
            if args.command == "fingerprint":
                result = {"target_fingerprint": config.target_fingerprint}
            else:
                operation = {"run": run_live, "reconcile": reconcile_live, "cleanup": cleanup_live}[args.command]
                result = operation(config, local_path(args.manifest_dir), args.expect_fingerprint,
                                   transport_factory=transport_factory, plan=plan)
        print(json.dumps(result, sort_keys=True))
        return 0
    except SafeError as exc:
        print(json.dumps({"error": exc.code}), file=sys.stderr)
        return 2
    except Exception:
        print(json.dumps({"error": "operation_failed"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
