"""Container library tools (docs/docker.md): import, backup, restore, migrate and the serve preflight.

Invariants: an existing library is never overwritten, deleted or silently replaced by an empty one; a changing
tool refuses while the app holds the library lock or an unfinished SQLite journal exists; every copy is verified
(SHA-256 and integrity) before it is put in place; output is aggregate only. Invented data, no network.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from chitragupta import config_paths, container
from chitragupta.contracts import SafeError
from chitragupta.library import LibraryRepository
from chitragupta.storage import migration_files
from tests.helpers import envelope, record


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ContainerToolsCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        if os.name == "nt":
            from chitragupta.windows_security import protect_private_path
            protect_private_path(self.root)
        for target in ("socket.create_connection", "socket.getaddrinfo"):
            blocker = patch(target, side_effect=AssertionError("Outbound access forbidden"))
            blocker.start()
            self.addCleanup(blocker.stop)
        self.database = self.root / "library.sqlite3"
        self.backups = self.root / "backups"
        self.source = self.root / "existing.sqlite3"
        self.make_library(self.source, posts=3)

    def make_library(self, path, *, posts, migrations=None):
        with LibraryRepository(path) as repo:
            repo.migrate(migrations)
            if not posts:
                return
            raw =json.dumps(envelope(*(record(i + 1, text=f"invented post {i}") for i in range(posts)))).encode()
            repo.commit_import("local", raw, hashlib.sha256(raw).hexdigest())

    def items(self, path):
        return container.counts(path)["items"]


class ImportAndRestoreTests(ContainerToolsCase):
    def test_import_copies_the_existing_library_exactly_and_never_replaces_one(self):
        before = sha(self.source)
        result = container.import_existing(self.source, self.database)
        self.assertEqual(result["status"], "imported")
        self.assertTrue(result["source_unchanged"])
        self.assertEqual(sha(self.source), before)
        self.assertEqual(sha(self.database), before)                       # byte-identical copy
        self.assertEqual(result["check"]["integrity"], "ok")
        self.assertEqual(result["check"]["schema"], "current")
        self.assertEqual(result["counts"]["items"], {"x": 3})
        # A second import never overwrites the library it would replace.
        other = self.root / "other.sqlite3"
        self.make_library(other, posts=1)
        with self.assertRaises(SafeError) as raised:
            container.import_existing(other, self.database)
        self.assertEqual(raised.exception.code, "library_exists")
        self.assertEqual(sha(self.database), before)
        self.assertEqual([p.name for p in self.root.glob(".incoming-*")], [])

    def test_a_corrupt_source_is_refused_and_nothing_is_put_in_place(self):
        broken = self.root / "broken.sqlite3"
        data = bytearray(self.source.read_bytes())
        data[4096:8192] = b"\xff" * 4096                                     # damage a whole page
        broken.write_bytes(bytes(data))
        with self.assertRaises(SafeError) as raised:
            container.import_existing(broken, self.database)
        self.assertEqual(raised.exception.code, "source_integrity_failed")
        self.assertFalse(self.database.exists())
        self.assertEqual([p.name for p in self.root.glob(".incoming-*")], [])

    def test_backup_then_restore_keeps_the_replaced_library(self):
        container.import_existing(self.source, self.database)
        saved = container.backup(self.database, self.backups)
        self.assertEqual(saved["check"]["integrity"], "ok")
        self.assertEqual(saved["counts"]["items"], {"x": 3})
        backup_file = self.backups / saved["backup"]
        self.assertTrue(backup_file.is_file())
        self.assertEqual([p.name for p in self.root.glob(".backup-*")], [])  # staging copy removed
        # The library changes after the backup.
        with LibraryRepository(self.database) as repo:
            raw = json.dumps(envelope(record(99, text="added later"))).encode()
            repo.commit_import("local", raw, hashlib.sha256(raw).hexdigest())
        changed = sha(self.database)
        result = container.restore(saved["backup"], self.database, self.backups)
        self.assertEqual(result["counts"]["items"], {"x": 3})
        kept = self.root / result["kept_previous"]
        self.assertTrue(kept.name.startswith("library.sqlite3.before-restore-"))
        self.assertEqual(sha(kept), changed)                                # nothing deleted
        self.assertEqual(self.items(kept), {"x": 4})

    def test_backup_and_restore_keep_the_s2_to_s6_data(self):
        """The passage index (FTS5 included), spending limits and Ask data survive a backup and restore."""
        from chitragupta.ai import budgets
        from chitragupta.knowledge import index
        container.import_existing(self.source, self.database)
        with LibraryRepository(self.database) as repo:
            with repo.transaction():
                refs, _ = index.plan(repo, "local", None)
                written = index.write(repo, "local", index.read_texts(repo, "local", refs), None, None)
            budgets.set_limits(repo, "local", "ask", cap_micros=500_000, request_cap=None, run_cap_micros=None,
                               expected_version=0)
            with repo.transaction():
                repo._batch([("INSERT INTO library_conversations (owner_id, id, title, created_at, updated_at) "
                              "VALUES ('local', ?, 'invented', '2026-11-05T00:00:00Z', '2026-11-05T00:00:00Z')",
                              ("c" * 32,))])
        self.assertEqual(written, 3)
        saved = container.backup(self.database, self.backups)
        self.assertEqual(saved["check"]["integrity"], "ok")
        with LibraryRepository(self.database) as repo, repo.transaction():   # the library changes afterwards
            index.erase(repo, "local")
        container.restore(saved["backup"], self.database, self.backups)
        with LibraryRepository(self.database, readonly=True) as repo:
            hits = repo.connection.execute("SELECT count(*) FROM knowledge_fts WHERE knowledge_fts MATCH 'invented'"
                                           ).fetchone()[0]
            self.assertEqual(hits, 3)                                       # the restored FTS index answers
            self.assertEqual(budgets.limits(repo, "local", "ask")["cap_micros"], 500_000)
            self.assertEqual(repo.connection.execute("SELECT count(*) FROM library_conversations").fetchone()[0], 1)

    def test_restore_accepts_only_a_file_name_inside_the_backups_folder(self):
        for name in ("../existing.sqlite3", str(self.source), "nothing.sqlite3", "notes.txt"):
            with self.assertRaises(SafeError):
                container.restore(name, self.database, self.backups)
        self.assertFalse(self.database.exists())


class SafetyTests(ContainerToolsCase):
    def test_changing_tools_refuse_while_the_app_holds_the_lock(self):
        container.import_existing(self.source, self.database)
        saved = container.backup(self.database, self.backups)
        before = sha(self.database)
        with container.LibraryLock(self.database):                          # the running app
            for action in (lambda: container.restore(saved["backup"], self.database, self.backups),
                           lambda: container.migrate(self.database, self.backups)):
                with self.assertRaises(SafeError) as raised:
                    action()
                self.assertEqual(raised.exception.code, "library_in_use")
            # An online backup is still allowed while the app runs.
            self.assertEqual(container.backup(self.database, self.backups)["check"]["integrity"], "ok")
        self.assertEqual(sha(self.database), before)

    def test_a_backup_folder_the_container_cannot_write_is_reported_clearly(self):
        # On a Linux host Docker creates a missing bind-mounted folder owned by root; the non-root tools cannot
        # write it. That must be a clear refusal before any work, not an opaque "operation_failed".
        container.import_existing(self.source, self.database)
        before = sha(self.database)
        self.backups.mkdir()
        real_access = os.access
        with patch("chitragupta.container.os.access",
                   side_effect=lambda path, mode: False if Path(path) == self.backups else real_access(path, mode)):
            with self.assertRaises(SafeError) as raised:
                container.backup(self.database, self.backups)
        self.assertEqual(raised.exception.code, "backup_folder_not_writable")
        self.assertEqual(list(self.backups.iterdir()), [])
        self.assertEqual([p.name for p in self.root.glob(".backup-*")], [])   # nothing left behind
        self.assertEqual(sha(self.database), before)

    def test_an_unfinished_journal_blocks_replacing_the_library(self):
        container.import_existing(self.source, self.database)
        saved = container.backup(self.database, self.backups)
        Path(str(self.database) + "-journal").write_bytes(b"x" * 512)      # a crash mid-transaction
        with self.assertRaises(SafeError) as raised:
            container.restore(saved["backup"], self.database, self.backups)
        self.assertEqual(raised.exception.code, "unfinished_transaction")

    def test_migrate_backs_up_first_then_applies_only_pending_migrations(self):
        *older, (latest, *_) = migration_files(library=True)               # an image one release behind
        self.make_library(self.database, posts=0, migrations=older)        # imports need the current schema
        status = container.integrity(self.database)
        self.assertEqual((status["schema"], status["migrations_pending"]), ("migration_required", [latest]))
        result = container.migrate(self.database, self.backups)
        self.assertEqual(result["status"], "migrated")
        self.assertEqual(result["applied"], [latest])
        self.assertEqual(result["check"]["schema"], "current")
        self.assertEqual(result["counts"]["github_repositories"], 0)
        pre = self.backups / result["backup"]
        self.assertTrue(pre.name.endswith("-before-migrate.sqlite3"))
        self.assertEqual(container.integrity(pre)["migrations_pending"], [latest])
        self.assertEqual(container.migrate(self.database, self.backups)["status"], "already_current")

    def test_serve_never_starts_on_a_missing_or_outdated_library(self):
        err = io.StringIO()
        with redirect_stderr(err), patch("chitragupta.cli.main") as cli:
            self.assertEqual(container.serve(self.database), 3)
        cli.assert_not_called()
        self.assertFalse(self.database.exists())                            # nothing was created
        self.assertIn("No library", err.getvalue())
        older = [m for m in migration_files(library=True) if m[0] != "0006_github_stars"]
        self.make_library(self.database, posts=0, migrations=older)
        before = sha(self.database)
        with redirect_stderr(io.StringIO()), patch("chitragupta.cli.main") as cli:
            self.assertEqual(container.serve(self.database), 3)
        cli.assert_not_called()
        self.assertEqual(sha(self.database), before)                        # never migrated automatically

    def test_serve_runs_the_ordinary_api_on_a_current_library_and_holds_the_lock(self):
        container.import_existing(self.source, self.database)
        seen = {}

        def fake_cli(argv):
            seen["argv"] = argv
            with self.assertRaises(SafeError):
                container.LibraryLock(self.database).acquire()               # tools are locked out meanwhile
            return 0
        base = ["serve", "--database", str(self.database), "--port", "8000", "--frontend-port", "3100"]
        # Research page reading is on only when Compose says so (its default); any other value leaves it off.
        for value, expected in ((None, base), ("disabled", base), ("enabled", base + ["--research-fetch", "enabled"])):
            env = {"CHITRAGUPTA_PORT": "3100", "CHITRAGUPTA_RESEARCH_FETCH": value or ""}
            with patch.dict(os.environ, env), patch("chitragupta.cli.main", side_effect=fake_cli):
                if value is None:
                    del os.environ["CHITRAGUPTA_RESEARCH_FETCH"]
                self.assertEqual(container.serve(self.database), 0)
            self.assertEqual(seen["argv"], expected)
            container.LibraryLock(self.database).acquire().release()        # released after serve

    def test_tool_output_is_aggregate_only(self):
        out = io.StringIO()
        with redirect_stdout(out), patch.object(container, "DATABASE", self.source):
            self.assertEqual(container.main(["check"]), 0)
        text = out.getvalue()
        self.assertNotIn("invented post", text)
        self.assertNotIn(str(self.root), text)
        self.assertEqual(json.loads(text)["counts"]["items"], {"x": 3})


class ConfigurationTests(unittest.TestCase):
    def test_paths_come_from_absolute_environment_values_only(self):
        default = Path("default-location")
        with patch.dict(os.environ, {"X_TEST_PATH": ""}):
            self.assertEqual(config_paths.configured("X_TEST_PATH", default), default)
        absolute = str(Path(tempfile.gettempdir()) / "secret-file")
        with patch.dict(os.environ, {"X_TEST_PATH": absolute}):
            self.assertEqual(config_paths.configured("X_TEST_PATH", default), Path(absolute))
        with patch.dict(os.environ, {"X_TEST_PATH": "relative/file"}):
            with self.assertRaises(SafeError):
                config_paths.configured("X_TEST_PATH", default)

    def test_onnxruntime_telemetry_is_disabled_before_it_can_be_imported(self):
        from chitragupta.organize import embedder  # noqa: F401
        self.assertEqual(os.environ.get("ORT_DISABLE_TELEMETRY"), "1")


if __name__ == "__main__":
    unittest.main()
