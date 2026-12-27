"""Container entrypoint: start the API on an existing library, and the one-off library tools.

Docker Compose runs ``python -m chitragupta.container <command>``:

- ``serve``: refuses to start without an existing, fully migrated library (it never creates or migrates one),
  holds the library lock while running, then runs the ordinary ``chitragupta serve`` on 127.0.0.1.
- ``check``: integrity, migration status and non-identifying counts.
- ``import``: one-time copy of an existing stopped library (mounted read-only) into the empty data volume.
- ``backup``: an online SQLite backup, integrity-checked, into the backups folder.
- ``restore NAME``: puts a backup in place; the library it replaces is kept beside it, never deleted.
- ``migrate``: takes a backup first, then applies the pending forward migrations.
- ``new-library``: explicitly creates an empty library (only when none exists).

The tools that replace or change the library refuse while the app holds the lock, and refuse when SQLite
journal files show an unfinished transaction. Nothing here deletes a library or a backup, and output is
aggregate only: no record content, paths of the owner's files or credentials.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from urllib.parse import quote

from .contracts import SafeError

DATABASE = Path(os.environ.get("CHITRAGUPTA_DATABASE", "/data/library.sqlite3"))
BACKUPS = Path(os.environ.get("CHITRAGUPTA_BACKUP_DIR", "/backups"))
IMPORT_FILE = Path(os.environ.get("CHITRAGUPTA_IMPORT_FILE", "/import/library.sqlite3"))
API_PORT = 8000
SIDE_FILES = ("-journal", "-wal")
COUNTS = (
    ("items", "SELECT namespace, count(*) FROM items GROUP BY namespace"),
    ("github_repositories", "SELECT count(*) FROM github_repos"),
    ("topic_placements", "SELECT count(*) FROM item_placements"),
    ("stored_embeddings", "SELECT count(*) FROM item_vectors"),
    ("learn_conversations", "SELECT count(*) FROM learn_conversations"),
    ("learn_messages", "SELECT count(*) FROM learn_messages"),
    ("notes_and_triage", "SELECT count(*) FROM item_annotations"),
    ("github_revisions", "SELECT count(*) FROM github_repo_revisions"),
)


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _new_private_file(path: Path) -> Path:
    """Create an empty owner-only file (0600, or the protected DACL on Windows) that a copy then fills: the
    library refuses to open a database other users could read."""
    if os.name == "nt":
        from .windows_security import create_private_file
        create_private_file(path)
    else:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600))
    return path


def _fsync(path: Path):
    with open(path, "r+b") as handle:          # a writable handle: Windows refuses fsync on a read-only one
        os.fsync(handle.fileno())


def _ro_uri(path: Path) -> str:
    return "file:" + quote(str(path.resolve()), safe="/") + "?mode=ro"      # as storage.Repository does


def _lock_path(database: Path) -> Path:
    return database.with_name(".chitragupta.lock")


class LibraryLock:
    """An advisory lock on the data volume, held by the running app and by each changing tool.

    It is released by the kernel when the process ends, so a crashed container never leaves it stale."""

    def __init__(self, database: Path):
        self.path = _lock_path(database)
        self.handle = None

    def acquire(self) -> "LibraryLock":
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise SafeError("library_in_use") from None
        self.handle = handle
        return self

    def release(self):
        if self.handle is not None:
            if os.name == "nt":
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()
            self.handle = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *_exc):
        self.release()


def _unfinished(database: Path) -> bool:
    return any(Path(str(database) + suffix).exists() and Path(str(database) + suffix).stat().st_size > 0
               for suffix in SIDE_FILES)


def integrity(path: Path) -> dict:
    """Integrity, foreign keys and migration status of a SQLite file, opened read-only."""
    from .library import LibraryRepository
    from .storage import migration_files
    connection = sqlite3.connect(_ro_uri(path), uri=True)
    try:
        ok =connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        foreign_keys = not connection.execute("PRAGMA foreign_key_check").fetchall()
    except sqlite3.Error:
        ok, foreign_keys = False, False
    finally:
        connection.close()
    result = {"integrity": "ok" if ok else "failed", "foreign_keys": "ok" if foreign_keys else "failed"}
    if not ok:
        return result
    try:
        with LibraryRepository(path, readonly=True) as repository:
            expected, applied = repository._verify(migration_files(library=True))
        pending = sorted(set(expected) - set(applied))
        result.update(migrations_applied=len(applied), migrations_pending=pending,
                      schema="current" if not pending else "migration_required")
    except SafeError as error:
        result.update(schema=error.code)
    return result


def counts(path: Path) -> dict:
    connection = sqlite3.connect(_ro_uri(path), uri=True)
    out = {}
    try:
        tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name, sql in COUNTS:
            table = sql.split(" FROM ", 1)[1].split()[0]
            if table not in tables:
                continue
            rows = connection.execute(sql).fetchall()
            out[name] = dict(rows) if name == "items" else rows[0][0]
    finally:
        connection.close()
    return out


def _place(source: Path, database: Path, *, keep_existing_as: str | None) -> dict:
    """Copy ``source`` beside the library, verify it, then move it into place. An existing library is
    renamed (kept), never overwritten or deleted."""
    if _unfinished(database):
        raise SafeError("unfinished_transaction")
    partial = _new_private_file(database.with_name(f".incoming-{_stamp()}.sqlite3"))
    try:
        shutil.copyfile(source, partial)
        _fsync(partial)
        if _sha256(partial) != _sha256(source):
            raise SafeError("copy_mismatch")
        checked = integrity(partial)
        if checked["integrity"] != "ok" or checked["foreign_keys"] != "ok":
            raise SafeError("source_integrity_failed")
        kept = None
        if database.exists():
            if keep_existing_as is None:
                raise SafeError("library_exists")
            kept = database.with_name(f"{database.name}.{keep_existing_as}-{_stamp()}")
            os.replace(database, kept)
        os.replace(partial, database)
    finally:
        partial.unlink(missing_ok=True)       # only this task's own verification copy, if it was not placed
    return {"check": checked, "counts": counts(database), "kept_previous": kept.name if kept else None,
            "sha256_prefix": _sha256(database)[:12]}


def import_existing(source: Path = IMPORT_FILE, database: Path = DATABASE) -> dict:
    if not source.is_file():
        raise SafeError("import_source_missing")
    if database.exists():
        raise SafeError("library_exists")          # never replaced by an import; use restore deliberately
    before = _sha256(source)
    with LibraryLock(database):
        result = _place(source, database, keep_existing_as=None)
    result["source_unchanged"] = _sha256(source) == before
    return {"status": "imported", **result}


def backup(database: Path = DATABASE, backups: Path = BACKUPS, label: str = "") -> dict:
    if not database.is_file():
        raise SafeError("database_not_found")
    try:
        backups.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        raise SafeError("backup_folder_not_writable") from None
    # Checked before any work: on a Linux host Docker creates a missing bind-mounted folder owned by root, which
    # this non-root container cannot write (docs/docker.md, Troubleshooting).
    if not os.access(backups, os.W_OK | os.X_OK):
        raise SafeError("backup_folder_not_writable")
    name = f"chitragupta-{_stamp()}{'-' + label if label else ''}.sqlite3"
    staging = _new_private_file(database.with_name(f".backup-{name}"))
    source = sqlite3.connect(_ro_uri(database), uri=True)
    target = sqlite3.connect(staging)
    try:
        source.backup(target)         # one consistent snapshot, safe while the app is running
    finally:
        target.close()
        source.close()
    try:
        checked = integrity(staging)
        if checked["integrity"] != "ok":
            raise SafeError("backup_integrity_failed")
        final, partial = backups / name, _new_private_file(backups / (name + ".partial"))
        try:
            shutil.copyfile(staging, partial)
            _fsync(partial)
            if _sha256(partial) != _sha256(staging):
                raise SafeError("copy_mismatch")
            os.replace(partial, final)
        finally:
            partial.unlink(missing_ok=True)       # this run's own unfinished copy only; gone once renamed
        return {"status": "backed_up", "backup": name, "bytes": final.stat().st_size, "check": checked,
                "counts": counts(staging)}
    finally:
        staging.unlink(missing_ok=True)


def restore(name: str, database: Path = DATABASE, backups: Path = BACKUPS) -> dict:
    if Path(name).name != name or not name.endswith(".sqlite3"):
        raise SafeError("invalid_backup_name")       # a file name inside the backups folder only
    source = backups / name
    if not source.is_file():
        raise SafeError("backup_not_found")
    with LibraryLock(database):
        result = _place(source, database, keep_existing_as="before-restore")
    return {"status": "restored", "backup": name, **result}


def migrate(database: Path = DATABASE, backups: Path = BACKUPS) -> dict:
    if not database.is_file():
        raise SafeError("database_not_found")
    with LibraryLock(database):
        if _unfinished(database):
            raise SafeError("unfinished_transaction")
        before = integrity(database)
        if before.get("schema") == "current":
            return {"status": "already_current", "check": before}
        if before.get("schema") != "migration_required":
            raise SafeError(before.get("schema") or "database_unavailable")
        saved = backup(database, backups, label="before-migrate")
        from .library import LibraryRepository
        with LibraryRepository(database) as repository:
            repository.migrate()
        return {"status": "migrated", "applied": before["migrations_pending"], "backup": saved["backup"],
                "check": integrity(database), "counts": counts(database)}


def new_library(database: Path = DATABASE) -> dict:
    if database.exists():
        raise SafeError("library_exists")
    with LibraryLock(database):
        from .library import LibraryRepository
        with LibraryRepository(database) as repository:
            repository.migrate()
    return {"status": "created", "check": integrity(database)}


def serve(database: Path = DATABASE) -> int:
    """Start only on an existing, current library; otherwise explain the one step needed and stop."""
    if not database.is_file():
        print("No library in the data volume. Import your existing library or restore a backup first "
              "(docs/docker.md, 'First-time setup'). Nothing was created.", file=sys.stderr, flush=True)
        return 3
    lock = LibraryLock(database).acquire()          # held until this process exits
    if _unfinished(database):
        print("The library has an unfinished SQLite transaction journal; see docs/docker.md "
              "'Troubleshooting' before starting.", file=sys.stderr, flush=True)
        return 3
    status = integrity(database)
    if status.get("schema") != "current" or status["integrity"] != "ok":
        print("The library needs attention before starting: " + json.dumps(status, sort_keys=True)
              + ". See docs/docker.md ('Updating').", file=sys.stderr, flush=True)
        return 3
    from .cli import main as cli
    frontend_port = os.environ.get("CHITRAGUPTA_PORT", "3000")
    argv = ["serve", "--database", str(database), "--port", str(API_PORT), "--frontend-port", frontend_port]
    if os.environ.get("CHITRAGUPTA_RESEARCH_FETCH") == "enabled":
        # Research may read exact URLs the owner approved one by one (isolated extraction; see docs/research.md).
        argv += ["--research-fetch", "enabled"]
    try:
        return cli(argv)
    finally:
        lock.release()


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="chitragupta-container")
    sub = root.add_subparsers(dest="command", required=True)
    for name in ("serve", "check", "import", "backup", "migrate", "new-library", "set-passphrase"):
        sub.add_parser(name)
    sub.add_parser("restore").add_argument("name", help="A backup file name inside the backups folder.")
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if args.command == "serve":
        return serve()
    if args.command == "set-passphrase":             # D-83: interactive; run with `docker compose run --rm tools`
        from . import cli
        return cli.main(["set-passphrase", "--database", str(DATABASE)])
    try:
        if args.command == "check":
            if not DATABASE.is_file():
                raise SafeError("database_not_found")
            result = {"status": "checked", "check": integrity(DATABASE), "counts": counts(DATABASE)}
        elif args.command == "import":
            result = import_existing()
        elif args.command == "backup":
            result = backup()
        elif args.command == "restore":
            result = restore(args.name)
        elif args.command == "migrate":
            result = migrate()
        else:
            result = new_library()
    except SafeError as error:
        print(json.dumps({"error": error.code}), file=sys.stderr, flush=True)
        return 2
    except (OSError, sqlite3.Error):
        print(json.dumps({"error": "operation_failed"}), file=sys.stderr, flush=True)
        return 2
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
