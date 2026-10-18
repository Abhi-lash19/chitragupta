import copy
import ctypes
import json
import os
import sqlite3
import stat
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta.ingestion import read_export
from chitragupta.storage import Repository, migration_files
from tests.helpers import OfflineCase, envelope, record


class StorageTests(OfflineCase):
    def setUp(self):
        super().setUp()
        self.path = self.root / "private.sqlite3"
        self.repository = Repository(self.path)
        self.addCleanup(self.repository.close)
        self.repository.migrate()

    def load(self, *rows, **kwargs):
        return read_export(self.export(envelope(*rows, **kwargs)))

    def count(self, table):
        return self.repository.connection.execute("SELECT count(*) FROM "+table).fetchone()[0]

    def current_text(self):
        return self.repository.connection.execute(
            "SELECT r.original_text FROM items i JOIN item_revisions r ON i.current_revision_id=r.id").fetchone()[0]

    def unsealed_constraint_run(self, owner="local"):
        # Exercise original schema CHECKs in the capture window, before a seal
        # could reject the INSERT for a different reason.
        self.repository.connection.execute(
            "INSERT INTO import_runs SELECT 'constraint-probe',owner_id,collection_id,adapter,adapter_version,"
            "normalizer_version,'constraint-probe',envelope_json,'staged',NULL,created_at,NULL "
            "FROM import_runs WHERE owner_id=? LIMIT 1", (owner,))
        return "constraint-probe"

    def test_raw_envelope_and_record_provenance_round_trip(self):
        payload = record(extra={"raw": [None, False, 0, ""], "large": 10**30})
        source = self.load(payload, other={"retain": "private synthetic metadata"})
        result = self.repository.commit_export(source)
        self.assertEqual(result.effects["inserted"], 1)
        stored = self.repository.connection.execute("SELECT raw_json, normalized_json FROM import_records").fetchone()
        self.assertEqual(json.loads(stored[0]), payload)
        self.assertEqual(json.loads(stored[1])["original_text"], payload["text"])
        stored_envelope = json.loads(self.repository.connection.execute("SELECT envelope_json FROM import_runs").fetchone()[0])
        self.assertEqual(stored_envelope, source.metadata)
        self.assertEqual(self.repository.connection.execute("SELECT owner_id FROM items").fetchone()[0], "local")

    def test_exact_replay_does_not_change_counts_or_last_seen(self):
        source = self.load(record(), record(2, text=""))
        self.repository.commit_export(source)
        tables = ("items", "item_revisions", "import_runs", "import_records", "collection_items")
        counts = {name: self.count(name) for name in tables}
        before = self.repository.connection.execute("SELECT * FROM collection_items ORDER BY item_id").fetchall()
        self.assertEqual(self.repository.commit_export(source).status, "replayed")
        self.assertEqual({name: self.count(name) for name in tables}, counts)
        self.assertEqual(before, self.repository.connection.execute("SELECT * FROM collection_items ORDER BY item_id").fetchall())

    def test_same_text_different_ids_are_distinct(self):
        self.repository.commit_export(self.load(record(text="identical invented body"), record(2, text="identical invented body")))
        self.assertEqual(self.count("items"), 2)

    def test_duplicate_rows_within_file_preserve_observations(self):
        row = record()
        result = self.repository.commit_export(self.load(row, copy.deepcopy(row)))
        self.assertEqual(result.effects["duplicate"], 1)
        self.assertEqual(self.count("items"), 1)
        self.assertEqual(self.count("item_revisions"), 1)
        self.assertEqual(self.count("import_records"), 2)

    def test_conflicting_duplicate_id_retains_both_revisions(self):
        result = self.repository.commit_export(self.load(record(text="First synthetic body"), record(text="Changed synthetic body")))
        self.assertEqual(result.effects["conflict"], 1)
        self.assertEqual(self.current_text(), "First synthetic body")
        self.assertEqual(self.count("item_revisions"), 2)

    def test_strictly_additive_richer_observation_promotes(self):
        self.repository.commit_export(self.load(record()))
        result = self.repository.commit_export(self.load(record(enriched=True)))
        self.assertEqual(result.effects["promoted"], 1)
        self.assertEqual(self.count("item_revisions"), 2)
        row = self.repository.connection.execute("SELECT r.content_json FROM items i JOIN item_revisions r ON i.current_revision_id=r.id").fetchone()
        self.assertIsNotNone(json.loads(row[0])["author"]["authorId"])

    def test_sparse_and_conflicting_imports_never_erase_richer_content(self):
        original = record(enriched=True)
        self.repository.commit_export(self.load(original))
        selected = self.repository.connection.execute("SELECT current_revision_id FROM items").fetchone()[0]
        poorer = record(text="")
        result = self.repository.commit_export(self.load(poorer))
        self.assertEqual(result.effects["unchanged"], 1)
        self.assertEqual(self.repository.connection.execute("SELECT current_revision_id FROM items").fetchone()[0], selected)
        changed = self.repository.commit_export(self.load(record(text="A different nonempty source body")))
        self.assertEqual(changed.effects["conflict"], 1)
        self.assertEqual(self.current_text(), original["text"])
        self.assertEqual(self.count("item_revisions"), 3)

    def test_metrics_only_change_has_no_new_revision_but_new_observation(self):
        self.repository.commit_export(self.load(record(likes=1)))
        result = self.repository.commit_export(self.load(record(likes=200)))
        self.assertEqual(result.effects["unchanged"], 1)
        self.assertEqual(self.count("item_revisions"), 1)
        self.assertEqual(self.count("import_records"), 2)
        self.assertEqual(self.count("import_runs"), 2)

    def test_missing_later_rows_do_not_delete_or_undo_user_removal(self):
        self.repository.commit_export(self.load(record(), record(2)))
        self.repository.connection.execute("UPDATE collection_items SET user_removed_at='2025-01-01T00:00:00Z'")
        self.repository.commit_export(self.load(record(likes=100)))
        self.assertEqual(self.count("collection_items"), 2)
        self.assertEqual(self.repository.connection.execute("SELECT count(*) FROM collection_items WHERE user_removed_at IS NOT NULL").fetchone()[0], 2)

    def test_finalize_failure_rolls_back_visible_data_and_same_file_resumes(self):
        source = self.load(record(), record(2))
        with patch.object(self.repository, "_after_record", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                self.repository.commit_export(source)
        self.assertEqual(self.count("items"), 0)
        self.assertEqual(self.count("item_revisions"), 0)
        self.assertEqual(self.count("collection_items"), 0)
        self.assertEqual(self.count("import_records"), 2)
        self.assertEqual(self.repository.connection.execute("SELECT status FROM import_runs").fetchone()[0], "staged")
        self.assertEqual(self.repository.commit_export(source).effects["inserted"], 2)
        self.assertEqual(self.count("import_runs"), 1)

    def test_crash_after_stage_resumes_on_reopened_connection(self):
        source = self.load(record())
        with patch.object(self.repository, "_after_stage", side_effect=SystemExit(1)):
            with self.assertRaises(SystemExit):
                self.repository.commit_export(source)
        self.assertEqual(self.count("items"), 0)
        with Repository(self.path) as second:
            second.migrate()
            self.assertEqual(second.commit_export(source).status, "completed")
        self.assertEqual(self.count("items"), 1)
        self.assertEqual(self.count("import_runs"), 1)

    def test_partial_batch_default_refuses_and_explicit_commit_retains_quarantine(self):
        source = self.load(record(), record(2, id=False))
        self.assertEqual(self.repository.commit_export(source).status, "refused")
        self.assertEqual(self.count("import_runs"), 0)
        result = self.repository.commit_export(source, allow_partial=True)
        self.assertEqual(result.outcomes["quarantined"], 1)
        self.assertEqual(self.count("items"), 1)
        self.assertEqual(self.count("import_records"), 2)
        self.assertIsNotNone(self.repository.connection.execute("SELECT raw_json FROM import_records WHERE outcome='quarantined'").fetchone()[0])

    def test_two_owners_isolate_identity_replay_and_preview(self):
        source = self.load(record())
        self.repository.commit_export(source, owner_id="owner-a")
        self.assertEqual(self.repository.preview(source, owner_id="owner-b").effects["inserted"], 1)
        self.repository.commit_export(source, owner_id="owner-b")
        self.assertEqual(self.count("items"), 2)
        self.assertEqual(self.count("import_runs"), 2)

    def test_collection_membership_independent_of_canonical_identity(self):
        source = self.load(record())
        self.repository.commit_export(source, collection="first")
        self.repository.commit_export(source, collection="second")
        self.assertEqual(self.count("items"), 1)
        self.assertEqual(self.count("collection_items"), 2)

    def test_sql_parameters_and_imported_owner_never_select_trusted_owner(self):
        owner = "trusted'; DROP TABLE items; --"
        self.repository.commit_export(self.load(record()), owner_id=owner)
        self.assertEqual(self.repository.connection.execute("SELECT owner_id FROM items").fetchone()[0], owner)
        self.assertEqual(self.count("items"), 1)

    def test_cross_owner_and_cross_item_selected_revision_rejected(self):
        self.repository.commit_export(self.load(record(), record(2)), owner_id="owner-a")
        self.repository.commit_export(self.load(record(3)), owner_id="owner-b")
        rows = self.repository.connection.execute("SELECT owner_id,id,current_revision_id FROM items ORDER BY external_id").fetchall()
        for revision in (rows[1]["current_revision_id"], rows[2]["current_revision_id"]):
            with self.assertRaises(sqlite3.IntegrityError):
                self.repository.connection.execute("UPDATE items SET current_revision_id=? WHERE id=?", (revision, rows[0]["id"]))
        collection_id = self.repository.connection.execute("SELECT id FROM collections WHERE owner_id='owner-a'").fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute("INSERT INTO collection_items VALUES (?,?,?,?,?,NULL)",
                ("owner-a", collection_id, rows[2]["id"], "now", "now"))

    def test_revision_immutability_and_ordinal_constraint(self):
        self.repository.commit_export(self.load(record()))
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute("UPDATE item_revisions SET original_text='bad'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute("UPDATE import_records SET ordinal=-1")
        run = self.unsealed_constraint_run()
        # Exercise the original ordinal CHECK without a completed/capture guard
        # masking it; immutable captures are tested separately.
        with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK constraint failed"):
            self.repository.connection.execute(
                "INSERT INTO import_records (id,owner_id,run_id,ordinal,raw_json,outcome,issues_json) "
                "VALUES ('negative-ordinal','local',?,-1,'{}','quarantined','[]')", (run,))
        self.assertEqual(self.repository.connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.assertEqual(self.repository.connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_migration_repeat_and_checksum_drift_rejected(self):
        before = self.path.read_bytes()
        self.repository.migrate()
        self.assertEqual(self.path.read_bytes(), before)
        self.repository.connection.execute("UPDATE schema_migrations SET checksum='tampered'")
        with self.assertRaisesRegex(SafeError, "migration_checksum_mismatch"):
            self.repository.migrate()

    def test_unknown_future_schema_is_not_reset(self):
        before = self.count("schema_migrations")
        self.repository.connection.execute("INSERT INTO schema_migrations VALUES ('9999_future','unknown','now')")
        with self.assertRaisesRegex(SafeError, "unknown_schema_version"):
            self.repository.migrate()
        self.assertEqual(self.count("schema_migrations"), before + 1)

    def test_migration_history_gap_refuses_without_writes(self):
        self.repository.connection.execute("DELETE FROM schema_migrations WHERE version='0001e_current_selection_binding'")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(SafeError, '^migration_history_gap$'):
            self.repository.migrate()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.repository.connection.in_transaction)

    def test_failed_migration_rolls_back_all_new_schema(self):
        other = self.root / "new.sqlite3"
        with Repository(other) as repository:
            with self.assertRaises(SafeError):
                repository.migrate([("0001_test", "CREATE TABLE synthetic_test(id TEXT); INVALID SQL;")])
            self.assertEqual(repository.connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [])

    def test_failed_upgrade_preserves_existing_data_and_ledger(self):
        self.repository.commit_export(self.load(record()))
        ledger = self.repository.connection.execute("SELECT * FROM schema_migrations ORDER BY version").fetchall()
        migrations = migration_files()+[("0002_test", "CREATE TABLE synthetic_new(id TEXT); INVALID SQL;")]
        with self.assertRaises(SafeError):
            self.repository.migrate(migrations)
        self.assertEqual(self.count("items"), 1)
        self.assertEqual(self.repository.connection.execute("SELECT * FROM schema_migrations ORDER BY version").fetchall(), ledger)
        self.assertFalse(self.repository.connection.execute("SELECT name FROM sqlite_master WHERE name='synthetic_new'").fetchone())

    def test_readonly_rejects_writes_and_migrations(self):
        with Repository(self.path, readonly=True) as repository:
            repository.verify()
            with self.assertRaises(SafeError):
                repository.migrate()
            with self.assertRaises(sqlite3.OperationalError):
                repository.connection.execute("DELETE FROM collections")

    def test_local_database_rejects_uris_and_public_permissions(self):
        for path in ("libsql://example.invalid", "https://example.invalid", "file:/tmp/private"):
            with self.subTest(path=path), self.assertRaises(SafeError):
                Repository(path)
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            os.chmod(self.path, 0o644)
            with self.assertRaisesRegex(SafeError, "database_not_private"):
                Repository(self.path)
        elif os.name == "nt":
            from chitragupta.windows_security import private_path_permissions
            self.assertTrue(private_path_permissions(self.path))
            self.assertTrue(private_path_permissions(self.root))
            with self.repository.transaction():
                self.repository.connection.execute("CREATE TABLE acl_probe (id INTEGER)")
                journal = self.path.parent / (self.path.name + "-journal")
                self.assertTrue(journal.exists())
                self.assertTrue(private_path_permissions(journal, require_protected=False))
            public = self.root / "public.sqlite3"
            public.touch()
            with self.assertRaisesRegex(SafeError, "database_not_private"):
                Repository(public)
            from chitragupta import windows_security as security
            broad = self.root / "protected-but-broad.sqlite3"
            broad.touch()
            sid = security.current_user_sid()
            descriptor = ctypes.c_void_p()
            sddl = f"O:{sid}G:{sid}D:P(A;;FA;;;{sid})(A;;FA;;;WD)"
            if not security._advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                    sddl, security.SDDL_REVISION_1, ctypes.byref(descriptor), None):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                requested = security.DACL_SECURITY_INFORMATION | security.PROTECTED_DACL_SECURITY_INFORMATION
                if not security._advapi32.SetFileSecurityW(str(broad), requested, descriptor):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                security._kernel32.LocalFree(descriptor)
            self.assertFalse(private_path_permissions(broad))
            with self.assertRaisesRegex(SafeError, "database_not_private"):
                Repository(broad)
            nested = self.root / "new-private-directory" / "fresh.sqlite3"
            with Repository(nested) as repository:
                repository.migrate()
            self.assertTrue(private_path_permissions(nested.parent))
            self.assertTrue(private_path_permissions(nested))

    def test_windows_owner_must_be_exactly_the_current_user(self):
        # Independent review P1-07: an owner SID that merely starts with the
        # current SID (…-1001 vs …-10011) passed the privacy check.
        if os.name != "nt":
            self.skipTest("Windows owner SIDs are platform-specific")
        from chitragupta import windows_security as security
        sid = "S-1-5-21-1000000001-1000000002-1000000003-1001"
        cases = {
            sid: True,
            sid + "1": False,
            "S-1-5-21-1000000001-1000000002-1000000003-1002": False,
        }
        for owner, expected in cases.items():
            descriptor = f"O:{owner}D:P(A;;FA;;;{sid})(A;;FA;;;SY)"
            with self.subTest(owner=owner[-6:]), \
                    patch.object(security, "current_user_sid", return_value=sid), \
                    patch.object(security, "app_container_sid", return_value=None), \
                    patch.object(security, "current_logon_sids", return_value=set()), \
                    patch.object(security, "_security_descriptor", return_value=descriptor):
                self.assertIs(security.private_path_permissions(self.path), expected)

    def test_database_symlink_is_rejected_or_explicitly_unexercised(self):
        link = self.root / "link.sqlite3"
        try:
            link.symlink_to(self.path)
        except OSError as error:
            self.skipTest(f"symlink fixture unavailable: {getattr(error, 'winerror', None) or error.errno}")
        with self.assertRaisesRegex(SafeError, "unsafe_database_path"):
            Repository(link)

    def test_windows_reparse_attribute_is_rejected_before_open(self):
        if os.name != "nt":
            self.skipTest("Windows reparse attributes are platform-specific")
        target = self.root / "synthetic-reparse.sqlite3"
        reparse = SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch("pathlib.Path.exists", return_value=True), \
                patch("pathlib.Path.is_symlink", return_value=False), \
                patch("pathlib.Path.lstat", return_value=reparse):
            with self.assertRaisesRegex(SafeError, "unsafe_database_path"):
                Repository(target)

    def test_windows_non_appcontainer_descriptor_keeps_private_trustees(self):
        if os.name != "nt":
            self.skipTest("Windows security descriptors are platform-specific")
        from chitragupta import windows_security as security
        with patch.object(security, "app_container_sid", return_value=None):
            sid, sddl = security._private_sddl()
        self.assertEqual(
            sddl,
            f"O:{sid}G:{sid}D:P(A;;FA;;;{sid})(A;;FA;;;SY)(A;;FA;;;BA)",
        )

    def test_cleanup_only_expired_unfinished_owner_runs_and_default_is_preview(self):
        source = self.load(record())
        old = (datetime.now(timezone.utc)-timedelta(days=2)).isoformat().replace("+00:00", "Z")
        with patch("chitragupta.storage.now", return_value=old):
            self.repository.commit_export(source)
        for owner in ("local", "other"):
            with patch("chitragupta.storage.now", return_value=old), patch.object(self.repository, "_after_stage", side_effect=RuntimeError("stopped")):
                with self.assertRaises(RuntimeError):
                    self.repository.commit_export(self.load(record(2)), owner_id=owner)
        self.assertEqual(self.repository.cleanup_staging()["expired_staged_runs"], 1)
        self.assertEqual(self.count("import_runs"), 3)
        self.assertEqual(self.repository.cleanup_staging(commit=True)["expired_staged_runs"], 1)
        self.assertEqual(self.count("import_runs"), 2)
        self.assertEqual(self.count("items"), 1)
        self.assertEqual(self.count("import_records"), 2)

    def test_outcomes_and_effects_account_for_every_position(self):
        row = record()
        result = self.repository.commit_export(self.load(row, copy.deepcopy(row), record(text="conflict"), record(2, id=7)), allow_partial=True)
        self.assertEqual(sum(result.outcomes.values()), 4)
        self.assertEqual(sum(result.effects.values()), 4)
        self.assertEqual(result.quality["unique_identities"], 1)

    def test_record_cannot_reference_a_revision_without_its_item(self):
        self.repository.commit_export(self.load(record()), owner_id="owner-a")
        self.repository.commit_export(self.load(record(2)), owner_id="owner-b")
        run = self.unsealed_constraint_run("owner-a")
        revision = self.repository.connection.execute("SELECT id FROM item_revisions WHERE owner_id='owner-b'").fetchone()[0]
        with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK constraint failed"):
            self.repository.connection.execute(
                "INSERT INTO import_records (id,owner_id,run_id,ordinal,item_id,revision_id,raw_json,normalized_json,outcome,issues_json) "
                "VALUES ('synthetic-invalid','owner-a',?,99,NULL,?,'{}',NULL,'quarantined','[]')", (run, revision))

    def test_null_internal_primary_keys_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute("INSERT INTO collections VALUES (NULL,'local','x','null-test',NULL,'test','now')")

    def test_capture_mechanism_does_not_create_a_source_conflict(self):
        url = "https://example.invalid/source"
        body = "Invented note: " + url
        self.repository.commit_export(self.load(record(text=body)))
        result = self.repository.commit_export(self.load(record(text=body, enriched=True, links=[url])))
        self.assertEqual(result.effects["promoted"], 1)
        self.assertEqual(result.outcomes["conflict"], 0)

    def test_interleaved_same_file_finalize_has_one_completed_run(self):
        source = self.load(record())
        with Repository(self.path) as other:
            other.migrate()
            with patch.object(self.repository, "_after_stage", side_effect=lambda: other.commit_export(source)):
                result = self.repository.commit_export(source)
        self.assertEqual(result.status, "replayed")
        self.assertEqual(self.count("items"), 1)
        self.assertEqual(self.count("import_runs"), 1)
        self.assertEqual(self.count("import_records"), 1)

    def test_finalization_rechecks_current_state_after_an_interleaved_import(self):
        first = self.load(record(text="Initially staged invented content"))
        second = self.load(record(text="Another committed invented content"))
        with Repository(self.path) as other:
            other.migrate()
            with patch.object(self.repository, "_after_stage", side_effect=lambda: other.commit_export(second)):
                result = self.repository.commit_export(first)
        self.assertEqual(result.effects["conflict"], 1)
        self.assertEqual(self.current_text(), "Another committed invented content")
        self.assertEqual(self.count("item_revisions"), 2)

    def test_public_write_entrypoint_refuses_checksum_drift(self):
        self.repository.connection.execute("UPDATE schema_migrations SET checksum='tampered'")
        with self.assertRaisesRegex(SafeError, "migration_checksum_mismatch"):
            self.repository.commit_export(self.load(record()))
        self.assertEqual(self.count("items"), 0)

    def test_link_origin_only_change_preserves_source_revision(self):
        url = "https://example.invalid/source"
        body = "Invented note: " + url
        self.repository.commit_export(self.load(record(text=body)))
        result = self.repository.commit_export(self.load(record(text=body, links=[url])))
        self.assertEqual(result.effects["unchanged"], 1)
        self.assertEqual(self.count("item_revisions"), 1)
        self.assertEqual(self.count("import_records"), 2)

    def test_unknown_decimal_precision_preserved_in_raw_source_and_envelope(self):
        precise = '1.123456789012345678901234567890123456789'
        payload = envelope(record(unknown_number="REPLACE_NUMBER"), unknown_number="REPLACE_NUMBER")
        path = self.root / 'precise.json'
        path.write_text(json.dumps(payload).replace('"REPLACE_NUMBER"', precise))
        self.repository.commit_export(read_export(path))
        raw = self.repository.connection.execute('SELECT raw_json FROM import_records').fetchone()[0]
        meta = self.repository.connection.execute('SELECT envelope_json FROM import_runs').fetchone()[0]
        self.assertIn(precise, raw)
        self.assertIn(precise, meta)

    def test_source_namespace_participates_in_identity_and_planning(self):
        from dataclasses import replace
        source = self.load(record(), record())
        first = source.records[0]
        second = replace(source.records[1], item=replace(first.item, namespace='synthetic-other'))
        source = replace(source, records=(first, second))
        result = self.repository.commit_export(source)
        self.assertEqual(result.effects['inserted'], 2)
        self.assertEqual(result.quality['unique_identities'], 2)
        self.assertEqual(self.count('items'), 2)
