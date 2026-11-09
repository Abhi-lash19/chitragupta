"""M3: actual SQLite transactions, immutable evidence, owner isolation and FTS."""
import hashlib
import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta.ingestion import parse_export_bytes, read_export
from chitragupta.library import LibraryRepository, PHRASE
from chitragupta.storage import Repository, migration_files
from tests.helpers import OfflineCase, envelope, record

# Approved Phase 3 additive migrations (D-68); every earlier checksum stays pinned by these tests.
# Every migration after the Phase 2 library schema (0003* Phase 3 and later, such as 0004_learn).
PHASE3 = {name for name, _ in migration_files(library=True) if name >= "0003"}


class LibraryTests(OfflineCase):
    def setUp(self):
        super().setUp()
        self.path = self.root / "library.sqlite3"
        self.repo = LibraryRepository(self.path)
        self.addCleanup(self.repo.close)
        self.repo.migrate()

    def load(self, *rows, owner="alice", **kwargs):
        source = parse_export_bytes(json.dumps(envelope(*rows, **kwargs)).encode())
        self.repo.commit_export(source, owner_id=owner)
        return source

    def first(self, owner="alice"):
        return self.repo.list_items(owner)["items"][0]["id"]

    def test_review_selection_delete_cannot_remove_pin(self):
        self.load(record(text="pinned evidence"))
        item = self.first()
        current = self.repo.get_item("alice", item)["current_revision_id"]
        self.repo.select_current_revision("alice", item, current, current)
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.connection.execute("DELETE FROM revision_selections WHERE owner_id=? AND item_id=?", ("alice", item))
        self.load(record(text="pinned evidence", enriched=True))
        self.assertEqual(self.repo.get_item("alice", item)["current_revision_id"], current)
        self.assertEqual(self.repo.connection.execute("SELECT count(*) FROM revision_selections").fetchone()[0], 1)
        for foreign_keys in (0, 1):
            self.repo.connection.execute(f"PRAGMA foreign_keys={foreign_keys}")
            with self.assertRaises(sqlite3.IntegrityError):
                self.repo.connection.execute("DELETE FROM revision_selections")
            with closing(sqlite3.connect(self.path)) as alternate:
                alternate.execute(f"PRAGMA foreign_keys={foreign_keys}")
                with self.assertRaises(sqlite3.DatabaseError):
                    alternate.execute("DELETE FROM revision_selections")
        self.repo.connection.execute("PRAGMA foreign_keys=ON")
        self.assertEqual(self.repo.get_item("alice", item)["conflict_count"], 1)  # O6 blocked additive alternative.
        self.assertEqual(self.repo.list_items("alice", has_conflict=True)["total"], 1)

    def test_review_erasure_authority_is_owner_scoped_and_cleared_on_rollback(self):
        for owner in ("alice", "bob"):
            self.load(record(text="pinned evidence"), owner=owner)
            item = self.first(owner)
            current = self.repo.get_item(owner, item)["current_revision_id"]
            self.repo.select_current_revision(owner, item, current, current)
            self.repo.select_current_revision(owner, item, current, current)
        before = self.repo.connection.execute("SELECT * FROM revision_selections ORDER BY id").fetchall()
        # A nested SQL delete must not borrow Alice's erasure authority for Bob.
        self.repo.connection.execute("CREATE TRIGGER injected_cross_owner BEFORE DELETE ON revision_selections "
            "WHEN OLD.owner_id='alice' BEGIN DELETE FROM revision_selections WHERE owner_id='bob'; END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.erase_library("alice", PHRASE)
        self.repo.connection.execute("DROP TRIGGER injected_cross_owner")
        self.assertEqual(self.repo.connection.execute("SELECT * FROM revision_selections ORDER BY id").fetchall(), before)
        # Also fail after the authorized DELETE: transaction rollback restores history.
        self.repo.connection.execute("CREATE TRIGGER injected_late BEFORE DELETE ON collection_items "
                                     "BEGIN SELECT RAISE(ABORT,'injected'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.erase_library("alice", PHRASE)
        self.repo.connection.execute("DROP TRIGGER injected_late")
        self.assertEqual(self.repo.connection.execute("SELECT * FROM revision_selections ORDER BY id").fetchall(), before)
        for owner in ("alice", "bob"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.repo.connection.execute("DELETE FROM revision_selections WHERE owner_id=?", (owner,))
        self.assertEqual(self.repo.reindex(check_only=True)["mismatches"], 0)
        self.repo.erase_library("alice", PHRASE)
        self.assertEqual(self.repo.connection.execute("SELECT * FROM revision_selections ORDER BY id").fetchall(),
                         [r for r in before if r["owner_id"] == "bob"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.connection.execute("DELETE FROM revision_selections WHERE owner_id='bob'")
        self.load(record(text="pinned evidence", enriched=True), owner="bob")
        bob = self.first("bob")
        self.assertEqual(self.repo.get_item("bob", bob)["current_revision_id"],
                         next(r["selected_revision_id"] for r in before if r["owner_id"] == "bob"))

    def test_review_rowid_replace_cannot_remove_pin(self):
        # R1b: REPLACE deletes without firing DELETE triggers unless recursive_triggers is on.
        self.load(record(1, text="rowid victim"), record(2, text="valid replacement target"))
        items = {i["excerpt"]: i["id"] for i in self.repo.list_items("alice")["items"]}
        victim, other = items["rowid victim"], items["valid replacement target"]
        pinned = self.repo.get_item("alice", victim)["current_revision_id"]
        other_revision = self.repo.get_item("alice", other)["current_revision_id"]
        self.repo.select_current_revision("alice", victim, pinned, pinned)
        before = self.repo.connection.execute("SELECT rowid,* FROM revision_selections").fetchall()
        for foreign_keys in (0, 1):
            with closing(sqlite3.connect(self.path)) as alternate:
                alternate.execute(f"PRAGMA foreign_keys={foreign_keys}")
                alternate.execute("PRAGMA recursive_triggers=0")
                with self.assertRaises(sqlite3.IntegrityError):
                    alternate.execute("INSERT OR REPLACE INTO revision_selections(rowid,id,owner_id,item_id,"
                        "previous_revision_id,selected_revision_id,selected_at) VALUES (?,?,?,?,?,?,?)",
                        (before[0]["rowid"], "f" * 32, "alice", other, other_revision, other_revision,
                         "2026-01-01T00:00:00.000000Z"))
        self.assertEqual(self.repo.connection.execute("SELECT rowid,* FROM revision_selections").fetchall(), before)
        # Normal selections still append; the pin survives a later additive import.
        self.repo.select_current_revision("alice", other, other_revision, other_revision)
        self.assertEqual(self.repo.connection.execute("SELECT count(*) FROM revision_selections").fetchone()[0], 2)
        self.load(record(1, text="rowid victim", enriched=True))
        self.assertEqual(self.repo.get_item("alice", victim)["current_revision_id"], pinned)

    def test_rowid_replace_cannot_remove_revision_history(self):
        # D-57: no_replace_source_revision checked id and content identity only. With foreign keys off,
        # INSERT OR REPLACE reusing a revision's rowid deleted it silently (REPLACE fires no DELETE trigger).
        self.load(record(1, text="history victim"), record(2, text="valid replacement target"))
        items = {i["excerpt"]: i["id"] for i in self.repo.list_items("alice")["items"]}
        victim, other = items["history victim"], items["valid replacement target"]
        revision = self.repo.get_item("alice", victim)["current_revision_id"]
        before = self.repo.connection.execute("SELECT rowid,* FROM item_revisions ORDER BY rowid").fetchall()
        target = next(r for r in before if r["id"] == revision)
        for foreign_keys in (0, 1):
            with closing(sqlite3.connect(self.path)) as alternate:
                alternate.execute(f"PRAGMA foreign_keys={foreign_keys}")
                alternate.execute("PRAGMA recursive_triggers=0")
                with self.assertRaises(sqlite3.IntegrityError):
                    alternate.execute("INSERT OR REPLACE INTO item_revisions(rowid,id,owner_id,item_id,schema_version,"
                        "content_digest,original_text,content_json,quality_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (target["rowid"], "e" * 32, "alice", other, target["schema_version"], "d" * 64,
                         "replacement", target["content_json"], target["quality_json"], target["created_at"]))
        self.assertEqual(self.repo.connection.execute("SELECT rowid,* FROM item_revisions ORDER BY rowid").fetchall(), before)
        self.assertEqual(self.repo.get_revision("alice", victim, revision)["text"], "history victim")
        # Normal revisions still append: a richer re-import adds history for the same item.
        self.load(record(1, text="history victim", enriched=True))
        self.assertEqual(len(self.repo.connection.execute("SELECT 1 FROM item_revisions").fetchall()), len(before) + 1)
        # A database at the accepted 0002 needs the forward migration; accepted ledger rows stay unchanged.
        path = self.root / "accepted-0002.sqlite3"
        with LibraryRepository(path) as accepted:
            accepted.migrate([m for m in migration_files(library=True) if m[0] <= "0002_library_search"])
            ledger = dict(accepted.connection.execute("SELECT version,checksum FROM schema_migrations"))
        self.assertEqual(list(ledger)[-1], "0002_library_search")
        with LibraryRepository(path) as upgraded:
            with self.assertRaisesRegex(SafeError, "migration_required"):
                upgraded.verify()
            upgraded.migrate()
            upgraded.verify()
            current = dict(upgraded.connection.execute("SELECT version,checksum FROM schema_migrations"))
            self.assertEqual({k: current[k] for k in ledger}, ledger)
            self.assertEqual(set(current) - set(ledger), {"0002a_revision_rowid_guard", "0002b_evidence_rowid_guards"} | PHASE3)

    def test_rowid_replace_cannot_remove_sealed_capture_or_identity(self):
        # M6 F2: the 0001a/0001b/0001f REPLACE guards check ids and natural keys, not rowids. An explicit-rowid
        # INSERT OR REPLACE then silently deleted a sealed record or seal even with foreign keys on, and an item
        # or completed run with them off (REPLACE fires no DELETE trigger while recursive_triggers is off).
        self.load(record(1, text="sealed evidence"), record(2, text="second sealed evidence"))
        tables = ("items", "item_revisions", "import_runs", "import_records", "import_capture_seals", "current_item_observations")
        snapshot = lambda: {t: self.repo.connection.execute(f"SELECT rowid,* FROM {t} ORDER BY rowid").fetchall() for t in tables}
        before = snapshot()
        run, record_row, item = before["import_runs"][0], before["import_records"][0], before["items"][0]
        seal = before["import_capture_seals"][0]
        columns = lambda table: [r[1] for r in self.repo.connection.execute(f"PRAGMA table_info({table})")]

        def replace(db, table, rowid, values):
            names = columns(table)
            db.execute(f"INSERT OR REPLACE INTO {table}(rowid,{','.join(names)}) VALUES (?,{','.join('?' * len(names))})",
                       (rowid, *[values[n] for n in names]))

        staged = dict(run) | {"id": "5" * 32, "file_digest": "f" * 64, "status": "staged", "summary_json": None, "completed_at": None}
        attacks = {
            "import_records": lambda db: replace(db, "import_records", record_row["rowid"],
                                                 dict(record_row) | {"id": "6" * 32, "run_id": staged["id"], "ordinal": 0}),
            "import_capture_seals": lambda db: replace(db, "import_capture_seals", seal["rowid"],
                                                       {"owner_id": "alice", "run_id": staged["id"], "record_count": 0}),
            "items": lambda db: replace(db, "items", item["rowid"],
                                        dict(item) | {"id": "7" * 32, "external_id": "9" * 19, "current_revision_id": None}),
            "import_runs": lambda db: replace(db, "import_runs", run["rowid"], staged | {"id": "8" * 32, "file_digest": "e" * 64}),
        }
        for foreign_keys in (1, 0):
            for table, attack in attacks.items():
                with self.subTest(table=table, foreign_keys=foreign_keys), closing(sqlite3.connect(self.path)) as alternate:
                    alternate.row_factory = sqlite3.Row
                    alternate.execute(f"PRAGMA foreign_keys={foreign_keys}")
                    alternate.execute("PRAGMA recursive_triggers=0")
                    alternate.execute("BEGIN IMMEDIATE")
                    names = columns("import_runs")
                    alternate.execute(f"INSERT INTO import_runs({','.join(names)}) VALUES ({','.join('?' * len(names))})",
                                      [staged[n] for n in names])
                    try:
                        with self.assertRaises(sqlite3.IntegrityError):
                            attack(alternate)
                    finally:
                        alternate.rollback()
        self.assertEqual(snapshot(), before)
        # Normal writes still append: a new run with its records, seal and item.
        self.load(record(3, text="later evidence"))
        after = snapshot()
        self.assertEqual((len(after["import_runs"]), len(after["import_capture_seals"]), len(after["items"])), (2, 2, 3))
        self.assertEqual(self.repo.connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_erasure_leaves_no_erased_text_in_database_files(self):
        # M6 F1: deleting FTS5 rows leaves their terms and positions in live index segments, which VACUUM
        # keeps. Erased body text and user titles stayed readable in the database file after a successful erasure.
        markers = ("kqjwerasedbody", "xyvnerasedbody", "zzqerasedtitle")
        self.load(record(1, text="first " + markers[0]), record(2, text="second " + markers[1]))
        self.load(record(3, text="bob keeps qplmretainedbody"), owner="bob")
        item = self.repo.list_items("alice", q=markers[0])["items"][0]["id"]
        self.repo.update_annotation("alice", item, dict(user_title=markers[2], intent_override_set=False, intent=None,
                                    topics_override_set=False, topics=[], workflow_state="inbox", note=""), 0)
        files = lambda: b"".join(p.read_bytes() for p in self.root.iterdir() if p.name.startswith(self.path.name))
        self.assertTrue(all(m.encode() in files() for m in markers))
        self.repo.erase_library("alice", PHRASE)
        residue = files()
        self.assertEqual([m for m in markers if m.encode() in residue or m[-8:].encode() in residue], [])
        self.assertEqual(self.repo.list_items("bob", q="qplmretainedbody")["total"], 1)
        self.assertEqual(self.repo.reindex(check_only=True), {"items": 1, "mismatches": 0})

    def test_review_compatible_history_is_not_a_conflict(self):
        self.load(record(text="compatible evidence"))
        item = self.first()
        richer = parse_export_bytes(json.dumps(envelope(record(text="compatible evidence", enriched=True))).encode())
        result = self.repo.commit_export(richer, owner_id="alice")
        self.assertEqual((result.effects["promoted"], result.effects["conflict"]), (1, 0))
        self.assertEqual(self.repo.get_item("alice", item)["conflict_count"], 0)
        self.assertEqual(self.repo.list_items("alice", has_conflict=True)["total"], 0)
        self.assertEqual(self.repo.list_items("alice", q="compatible", has_conflict=False)["total"], 1)
        self.assertEqual(self.repo.reindex()["mismatches"], 0)
        self.assertEqual(self.repo.list_items("alice", has_conflict=True)["total"], 0)
        # Poorer observations, duplicates and another owner's conflicts do not count.
        self.load(record(text="compatible evidence"), generatedAt="2025-03-01T00:00:00Z")
        self.repo.commit_export(richer, owner_id="alice")
        self.load(record(text="bob one"), owner="bob")
        self.load(record(text="bob two"), owner="bob")
        self.assertEqual(self.repo.get_item("alice", item)["conflict_count"], 0)
        self.load(record(text="contradictory evidence", enriched=True))
        self.assertEqual(self.repo.get_item("alice", item)["conflict_count"], 1)
        alternate = next(r["id"] for r in self.repo.list_revisions("alice", item)["revisions"]
                         if self.repo.get_revision("alice", item, r["id"])["text"] == "contradictory evidence")
        current = self.repo.get_item("alice", item)["current_revision_id"]
        self.repo.select_current_revision("alice", item, alternate, current)
        self.assertEqual(self.repo.get_item("alice", item)["conflict_count"], 2)
        self.assertEqual(self.repo.list_items("alice", has_conflict=True)["items"][0]["conflict_count"], 2)
        self.assertEqual(self.repo.reindex()["mismatches"], 0)

    def test_review_populated_upgrade_excludes_compatible_revision_history(self):
        path = self.root / "compatible-upgrade.sqlite3"
        with Repository(path) as old:
            old.migrate()
            for row in (record(text="upgrade evidence"), record(text="upgrade evidence", enriched=True)):
                old.commit_export(parse_export_bytes(json.dumps(envelope(row)).encode()), owner_id="alice")
            evidence = old.connection.execute("SELECT * FROM item_revisions ORDER BY id").fetchall()
        with LibraryRepository(path) as upgraded:
            upgraded.migrate()
            self.assertEqual(upgraded.list_items("alice", has_conflict=True)["total"], 0)
            self.assertEqual(upgraded.list_items("alice")["items"][0]["conflict_count"], 0)
            self.assertEqual(upgraded.connection.execute("SELECT * FROM item_revisions ORDER BY id").fetchall(), evidence)
            self.assertEqual(upgraded.reindex(check_only=True)["mismatches"], 0)

    def test_review_collection_removal_rollback_and_membership_timestamp(self):
        source = self.load(record(text="collection evidence"))
        self.repo.commit_export(source, owner_id="alice", collection="second")
        self.repo.commit_export(source, owner_id="bob", collection="second")
        item = self.first()
        ids = dict(self.repo.connection.execute("SELECT collection_key,id FROM collections WHERE owner_id='alice'"))
        self.repo.connection.execute("UPDATE collection_items SET first_seen_at=? WHERE owner_id=? AND collection_id=?",
                                     ("2026-01-01T00:00:00.000000Z", "alice", ids["second"]))
        with patch("chitragupta.search.sync_item", side_effect=RuntimeError("index failure")):
            with self.assertRaises(RuntimeError):
                self.repo.set_removed("alice", item, True, collection="second")
        self.assertFalse(self.repo.get_item("alice", item, collection=ids["second"])["removed"])
        self.repo.set_removed("alice", item, True, collection="second")
        self.repo.commit_export(source, owner_id="alice", collection="second")
        self.assertEqual(self.repo.list_items("alice", collection=ids["second"])["total"], 0)
        filtered = self.repo.list_items("alice", collection=ids["second"], include_removed=True)["items"][0]
        self.assertTrue(filtered["removed"])
        self.assertEqual(filtered["imported_at"], "2026-01-01T00:00:00.000000Z")
        self.assertFalse(self.repo.get_item("alice", item)["removed"])
        with LibraryRepository(self.path, collection="second") as second:
            self.assertTrue(second.get_item("alice", item)["removed"])
            self.assertEqual(second.list_items("alice")["total"], 0)
            self.assertFalse(second.list_items("bob")["items"][0]["removed"])
            with self.assertRaisesRegex(SafeError, "not_found"):
                second.set_removed("bob", item, False)
            second.set_removed("alice", item, False)
            self.assertFalse(second.get_item("alice", item)["removed"])
        self.assertEqual(self.repo.reindex(check_only=True)["mismatches"], 0)

    def test_bytes_parser_retains_file_contract_and_limits(self):
        path = self.export(envelope(record(), record(2, text="")))
        self.assertEqual(read_export(path), parse_export_bytes(path.read_bytes()))
        from chitragupta.contracts import Limits
        with self.assertRaisesRegex(SafeError, "input_too_large"):
            parse_export_bytes(b" " * 11, limits=Limits(max_bytes=10))
        with self.assertRaisesRegex(SafeError, "duplicate_json_key"):
            parse_export_bytes(b'{"tweets":[],"tweets":[],"count":0}')

    def test_populated_upgrade_preserves_evidence_and_backfills_two_owners(self):
        path = self.root / "old.sqlite3"
        source = parse_export_bytes(json.dumps(envelope(record(), record(2, text=""), record(text="conflicting evidence"))).encode())
        with Repository(path) as old:
            old.migrate()
            for owner in ("alice", "bob"):
                old.commit_export(source, owner_id=owner)
            old.connection.execute("UPDATE collection_items SET user_removed_at='2026-01-01T00:00:00Z' WHERE owner_id='bob'")
            evidence = old.connection.execute("SELECT * FROM import_records ORDER BY id").fetchall()
            ledger = dict(old.connection.execute("SELECT version,checksum FROM schema_migrations"))
        with LibraryRepository(path) as upgraded:
            with self.assertRaisesRegex(SafeError, "migration_required"):
                upgraded.verify()
            upgraded.migrate()
            upgraded.migrate()
            upgraded.verify()
            self.assertEqual(evidence, upgraded.connection.execute("SELECT * FROM import_records ORDER BY id").fetchall())
            current = dict(upgraded.connection.execute("SELECT version,checksum FROM schema_migrations"))
            self.assertEqual({k: current[k] for k in ledger}, ledger)
            self.assertEqual(len(current), 11 + len(PHASE3))
            self.assertEqual(upgraded.reindex(check_only=True), {"items": 4, "mismatches": 0})
            self.assertEqual(upgraded.list_items("bob")["total"], 0)
            self.assertEqual(upgraded.list_items("bob", include_removed=True)["total"], 2)
        self.assertEqual(len(migration_files()), 8)
        self.assertEqual(len(migration_files(library=True)), 11 + len(PHASE3))

    def test_backfill_failure_rolls_back_entire_upgrade(self):
        path = self.root / "old.sqlite3"
        with Repository(path) as old:
            old.migrate()
            old.commit_export(parse_export_bytes(json.dumps(envelope(record())).encode()))
        with LibraryRepository(path) as upgraded:
            with patch("chitragupta.search.rebuild_batched", side_effect=RuntimeError("injected")):
                with self.assertRaisesRegex(RuntimeError, "injected"):
                    upgraded.migrate()
            self.assertEqual(upgraded.connection.execute("SELECT count(*) FROM schema_migrations").fetchone()[0], 8)
            self.assertIsNone(upgraded.connection.execute("SELECT 1 FROM sqlite_master WHERE name='items_fts'").fetchone())
            upgraded.migrate()
            self.assertEqual(upgraded.reindex(check_only=True)["mismatches"], 0)

    def test_annotations_are_versioned_persistent_and_never_rewrite_source(self):
        self.load(record(text="quokkadb evidence"))
        item = self.first()
        before = self.repo.connection.execute("SELECT * FROM item_revisions").fetchall()
        annotation = self.repo.update_annotation("alice", item, {"user_title": "zephyrquill", "intent_override_set": True,
            "intent": None, "topics_override_set": True, "topics": [], "note": "notindexableprivate", "workflow_state": "archived"}, 0)
        self.assertEqual((annotation["version"], annotation["intent_override_set"], annotation["topics_override_set"]), (1, True, True))
        with LibraryRepository(self.path, readonly=True) as reopened:
            self.assertEqual(reopened.get_item("alice", item)["annotation"], annotation)
        self.repo.migrate()
        self.assertEqual(self.repo.get_item("alice", item)["annotation"], annotation)
        self.assertEqual(self.repo.list_items("alice", q="zephyrquill")["total"], 1)
        self.assertEqual(self.repo.list_items("alice", q="notindexableprivate")["total"], 0)
        with self.assertRaisesRegex(SafeError, "version_mismatch"):
            self.repo.update_annotation("alice", item, {"note": "lost update"}, 0)
        self.assertEqual(before, self.repo.connection.execute("SELECT * FROM item_revisions").fetchall())
        for bad in ({"owner": "bob"}, {"topics": ["invalid"]}, {"intent": "learn"}, {"note": "x" * 4001}):
            with self.assertRaisesRegex(SafeError, "invalid_request"):
                self.repo.update_annotation("alice", item, bad, 1)
        with patch("chitragupta.search.sync_item", side_effect=RuntimeError("index failed")):
            with self.assertRaises(RuntimeError):
                self.repo.update_annotation("alice", item, {"user_title": "rolledback"}, 1)
        self.assertEqual(self.repo.get_item("alice", item)["annotation"], annotation)

    def test_pin_reselects_observation_and_blocks_later_additive_promotion(self):
        source = self.load(record(text="first body"))
        item = self.first()
        first = self.repo.get_item("alice", item)["current_revision_id"]
        self.load(record(text="second body"), generatedAt="2025-03-01T00:00:00Z")
        revisions = self.repo.list_revisions("alice", item)["revisions"]
        second = next(r["id"] for r in revisions if r["id"] != first)
        with patch("chitragupta.search.sync_item", side_effect=RuntimeError("index failed")):
            with self.assertRaises(RuntimeError):
                self.repo.select_current_revision("alice", item, second, first)
        self.assertEqual(self.repo.get_item("alice", item)["current_revision_id"], first)
        self.assertEqual(self.repo.connection.execute("SELECT count(*) FROM revision_selections").fetchone()[0], 0)
        changed = self.repo.select_current_revision("alice", item, second, first)
        self.assertEqual(changed["text"], "second body")
        with self.assertRaisesRegex(SafeError, "revision_changed"):
            self.repo.select_current_revision("alice", item, first, first)
        self.load(record(text="second body", enriched=True, lang="en"), generatedAt="2025-04-01T00:00:00Z")
        self.assertEqual(self.repo.get_item("alice", item)["current_revision_id"], second)
        self.assertEqual(self.repo.list_items("alice", q="second")["total"], 1)
        self.assertEqual(self.repo.list_items("alice", q="first")["total"], 0)
        self.assertEqual(self.repo.commit_export(source, owner_id="alice").status, "replayed")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.connection.execute("UPDATE revision_selections SET selected_at='changed'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.connection.execute("INSERT OR REPLACE INTO revision_selections SELECT * FROM revision_selections")
        self.assertEqual(self.repo.reindex(check_only=True)["mismatches"], 0)

    def test_import_index_failure_rolls_back_items_and_recovers_sealed_stage(self):
        source = parse_export_bytes(json.dumps(envelope(record())).encode())
        with patch("chitragupta.search.sync_item", side_effect=RuntimeError("index failed")):
            with self.assertRaises(RuntimeError):
                self.repo.commit_export(source, owner_id="alice")
        self.assertEqual(self.repo.list_items("alice")["total"], 0)
        self.assertEqual(self.repo.connection.execute("SELECT status FROM import_runs").fetchone()[0], "staged")
        self.repo.commit_export(source, owner_id="alice")
        self.assertEqual(self.repo.reindex(check_only=True), {"items": 1, "mismatches": 0})

    def test_search_literal_grammar_paging_filters_and_stale_owner_rows(self):
        self.load(*(record(n, text="sqlite café search") for n in range(1, 7)))
        self.load(record(100, text="bobsecret sqlite"), owner="bob")
        all_ids, cursor = [], None
        while True:
            page = self.repo.list_items("alice", q="sqlite", limit=2, cursor=cursor)
            all_ids.extend(i["id"] for i in page["items"])
            cursor = page["next_cursor"]
            if not cursor:
                break
        self.assertEqual(len(set(all_ids)), 6)
        item = all_ids[0]
        self.repo.update_annotation("alice", item, {"topics_override_set": True, "topics": ["search tools"], "workflow_state": "archived"}, 0)
        self.assertEqual(self.repo.list_items("alice", topic="search tools", workflow="archived")["total"], 1)
        self.assertEqual(self.repo.list_items("alice", q="cafe")["total"], 6)
        for query in ('" OR bobsecret', 'body:sqlite', 'sqlite*', 'NEAR(sqlite)', 'sqlite OR bobsecret'):
            self.assertEqual(self.repo.list_items("alice", q=query)["total"], 0 if query != 'sqlite*' else 6)
        for invalid in (" ", "a\nb", "a " * 9, "a" * 257):
            with self.assertRaisesRegex(SafeError, "invalid_search_query"):
                self.repo.list_items("alice", q=invalid)
        cursor = self.repo.list_items("alice", limit=2)["next_cursor"]
        with self.assertRaisesRegex(SafeError, "invalid_request"):
            self.repo.list_items("bob", limit=2, cursor=cursor)
        self.repo.connection.execute("UPDATE library_entries SET revision_id=? WHERE owner_id=? AND item_id=?",
                                    (self.repo.get_item("alice", item)["current_revision_id"], "alice", item))
        self.repo.connection.execute("UPDATE items_fts SET owner_id='bob' WHERE item_id=?", (item,))
        self.assertEqual(self.repo.list_items("alice", q="sqlite")["total"], 5)
        self.assertGreater(self.repo.reindex(check_only=True)["mismatches"], 0)
        self.assertEqual(self.repo.reindex()["mismatches"], 0)
        self.assertEqual(self.repo.list_items("alice", q="sqlite")["total"], 6)

    def test_removal_restore_replay_and_two_owner_erasure(self):
        source = self.load(record(text="aliceunique"))
        self.load(record(text="bobunique"), owner="bob")
        item, bob = self.first(), self.first("bob")
        self.repo.set_removed("alice", item, True)
        self.repo.commit_export(source, owner_id="alice")
        self.assertEqual(self.repo.list_items("alice")["total"], 0)
        self.assertEqual(self.repo.list_items("alice", q="aliceunique")["total"], 0)
        self.assertEqual(self.repo.list_items("alice", include_removed=True)["total"], 1)
        self.repo.set_removed("alice", item, False)
        self.repo.update_annotation("alice", item, {"note": "synthetic note"}, 0)
        current = self.repo.get_item("alice", item)["current_revision_id"]
        self.repo.select_current_revision("alice", item, current, current)
        for action in (lambda: self.repo.get_item("bob", item), lambda: self.repo.get_provenance("bob", item),
                       lambda: self.repo.update_annotation("bob", item, {}, 0), lambda: self.repo.set_removed("bob", item, True)):
            with self.assertRaisesRegex(SafeError, "not_found"):
                action()
        with self.assertRaisesRegex(SafeError, "confirmation_mismatch"):
            self.repo.erase_library("alice", "wrong")
        counts = self.repo.erase_library("alice", PHRASE)
        self.assertEqual((counts["items"], counts["annotations"]), (1, 1))
        self.assertEqual(self.repo.list_items("alice", include_removed=True)["total"], 0)
        self.assertEqual(self.repo.get_item("bob", bob)["text"], "bobunique")
        self.assertEqual(self.repo.connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(self.repo.reindex(check_only=True), {"items": 1, "mismatches": 0})

    def test_preview_is_readonly_and_import_digest_refusal_empty_replay(self):
        raw = json.dumps(envelope(record(), {"id": "invalid"})).encode()
        with LibraryRepository(self.path, readonly=True) as ro:
            preview = ro.preview_import("alice", raw)
        self.assertEqual(preview["outcomes"]["quarantined"], 1)
        with self.assertRaisesRegex(SafeError, "upload_changed"):
            self.repo.commit_import("alice", raw, "0" * 64)
        refused = self.repo.commit_import("alice", raw, preview["file_digest"])
        self.assertEqual(refused["status"], "refused")
        self.assertEqual(self.repo.list_imports("alice")["runs"], [])
        run = self.repo.commit_import("alice", raw, preview["file_digest"], True)
        self.assertEqual(self.repo.get_import("alice", run["id"], limit=1)["records"][0]["ordinal"], 0)
        self.assertEqual(self.repo.get_import("alice", run["id"], limit=1)["next_cursor"] is not None, True)
        with self.assertRaisesRegex(SafeError, "not_found"):
            self.repo.get_import("bob", run["id"])
        empty = json.dumps(envelope()).encode()
        digest = hashlib.sha256(empty).hexdigest()
        first = self.repo.commit_import("alice", empty, digest)
        self.assertEqual(self.repo.commit_import("alice", empty, digest), first)

    def test_synthetic_620_real_import_and_index_rebuild(self):
        from tests.synthetic620 import export_payload
        raw = json.dumps(export_payload()).encode()
        source = parse_export_bytes(raw)
        result = self.repo.commit_export(source, owner_id="alice")
        self.assertEqual(result.quality["text_bearing"], 618)
        self.assertEqual(result.quality["metadata_only"], 2)
        self.assertEqual(self.repo.list_items("alice", body_state="metadata_only")["total"], 2)
        before = self.repo.list_items("alice", q="zephyrquill")
        self.assertEqual(before["total"], 3)
        self.assertEqual(self.repo.reindex()["mismatches"], 0)
        self.assertEqual(self.repo.list_items("alice", q="zephyrquill"), before)

    def test_actual_database_outputs_match_every_m1_data_shape(self):
        from chitragupta.api import schemas as s
        raw = json.dumps(envelope(record(), record(2, text=""))).encode()
        preview = self.repo.preview_import("alice", raw)
        s.ImportPreview.model_validate(preview)
        run = self.repo.commit_import("alice", raw, preview["file_digest"])
        item = self.first()
        detail = self.repo.get_item("alice", item)
        for schema, value in (
            (s.ImportRun, run), (s.ItemPage, self.repo.list_items("alice")), (s.ItemDetail, detail),
            (s.RevisionList, self.repo.list_revisions("alice", item)),
            (s.RevisionDetail, self.repo.get_revision("alice", item, detail["current_revision_id"])),
            (s.Provenance, self.repo.get_provenance("alice", item)), (s.ImportRunPage, self.repo.list_imports("alice")),
            (s.ImportRunDetail, self.repo.get_import("alice", run["id"])),
            (s.Annotation, self.repo.update_annotation("alice", item, {}, 0)),
            (s.RemovalState, self.repo.set_removed("alice", item, True)),
            (s.ErasurePreview, self.repo.preview_erasure("alice")),
        ):
            schema.model_validate(value)
        s.ErasureResult.model_validate(self.repo.erase_library("alice", PHRASE))

    def test_summary_media_is_bounded_ordered_and_matches_detail(self):
        # D-55: list/search summaries carry the first four media references for browser display; the
        # full count stays in media_count, and the references are exactly the detail's, unfetched.
        from chitragupta.api import schemas as s
        urls = [f"https://media.example.net/synthetic/1000000000000000001-{n}.jpg" for n in range(6)]
        self.load(record(1, text="six media references", media=urls))
        for page in (self.repo.list_items("alice"), self.repo.list_items("alice", q="references")):
            s.ItemPage.model_validate(page)
            summary = page["items"][0]
            detail = self.repo.get_item("alice", summary["id"])
            self.assertEqual(summary["media_count"], 6)
            self.assertEqual(summary["media"], detail["media"][:4])
            self.assertEqual([m["url"] for m in summary["media"]], urls[:4])

    def test_erasure_sql_failure_rolls_back_all_owner_changes(self):
        self.load(record())
        item = self.first()
        self.repo.update_annotation("alice", item, {"user_title": "retained"}, 0)
        self.repo.connection.execute("CREATE TRIGGER injected_erasure BEFORE DELETE ON collection_items "
                                     "BEGIN SELECT RAISE(ABORT,'injected'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.erase_library("alice", PHRASE)
        self.assertEqual(self.repo.get_item("alice", item)["annotation"]["user_title"], "retained")
        self.assertEqual(self.repo.reindex(check_only=True)["mismatches"], 0)

    def test_selection_guards_hold_without_foreign_keys_and_stale_index_is_excluded(self):
        self.load(record(text="oldmarker"))
        item = self.first()
        first = self.repo.get_item("alice", item)["current_revision_id"]
        self.load(record(text="newmarker"), generatedAt="2025-03-01T00:00:00Z")
        second = next(r["id"] for r in self.repo.list_revisions("alice", item)["revisions"] if r["id"] != first)
        self.load(record(text="bobmarker"), owner="bob")
        bob = self.first("bob")
        other = self.repo.get_item("bob", bob)["current_revision_id"]
        self.repo.connection.execute("PRAGMA foreign_keys=OFF")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.connection.execute("INSERT INTO revision_selections VALUES (?,?,?,?,?,?)", ("a" * 32, "alice", item, first, other, "now"))
        self.repo.connection.execute("PRAGMA foreign_keys=ON")
        self.repo.select_current_revision("alice", item, second, first)
        self.repo.connection.execute("UPDATE library_entries SET revision_id=? WHERE owner_id=? AND item_id=?", (first, "alice", item))
        self.repo.connection.execute("UPDATE items_fts SET revision_id=? WHERE owner_id=? AND item_id=?", (first, "alice", item))
        self.assertEqual(self.repo.list_items("alice", q="newmarker")["total"], 0)
        self.assertEqual(self.repo.reindex()["mismatches"], 0)
        self.assertEqual(self.repo.list_items("alice", q="newmarker")["total"], 1)

    def test_collection_and_publication_keyset_order_and_search_cap(self):
        self.load(record(1, text="sqlite", createdAt="2024-01-01T00:00:00Z"),
                  record(2, text="sqliteish", createdAt="2025-01-01T00:00:00Z"), record(3, text="sqlite", createdAt=None))
        page = self.repo.list_items("alice", sort="published_desc", limit=1)
        stamps = [page["items"][0]["published_at"]]
        while page["next_cursor"]:
            page = self.repo.list_items("alice", sort="published_desc", limit=1, cursor=page["next_cursor"])
            stamps.append(page["items"][0]["published_at"])
        self.assertEqual(stamps, ["2025-01-01T00:00:00.000000Z", "2024-01-01T00:00:00.000000Z", None])
        # A literal asterisk must not expand sqlite to sqliteish.
        self.assertEqual(self.repo.list_items("alice", q="sqlite*")["total"], 2)
        collection = self.repo.connection.execute("SELECT id FROM collections WHERE owner_id='alice'").fetchone()[0]
        page = self.repo.list_items("alice", collection=collection, limit=2)
        second = self.repo.list_items("alice", collection=collection, limit=2, cursor=page["next_cursor"])
        self.assertEqual(len({i["id"] for i in page["items"] + second["items"]}), 3)
        self.load(*(record(n, text="capmarker") for n in range(10, 515)))
        ids, cursor = [], None
        while True:
            page = self.repo.list_items("alice", q="capmarker", limit=50, cursor=cursor)
            self.assertEqual(page["total"], 500)
            ids.extend(i["id"] for i in page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        self.assertEqual(len(set(ids)), 500)

    def test_explicit_cli_migration_reindex_and_readonly_check(self):
        from chitragupta.cli import parser, execute
        path = self.root / "cli.sqlite3"
        self.assertEqual(execute(parser().parse_args(["migrate", "--database", str(path)])), ({"status": "completed"}, 0))
        with LibraryRepository(path) as repo:
            repo.commit_export(parse_export_bytes(json.dumps(envelope(record())).encode()), owner_id="alice")
            repo.connection.execute("DELETE FROM items_fts")
        args = ["reindex", "--database", str(path)]
        self.assertEqual(execute(parser().parse_args(args + ["--check"]))[1], 2)
        self.assertEqual(execute(parser().parse_args(args)), ({"items": 1, "mismatches": 0}, 0))
        self.assertEqual(execute(parser().parse_args(args + ["--check"]))[1], 0)


class MigrationEncodingTests(OfflineCase):
    """D-80 defect: migrations were read with the platform code page, so a library migrated in Docker (Linux,
    UTF-8) failed ``migration_checksum_mismatch`` on Windows (cp1252), where 0009–0012 hold non-ASCII comments."""

    def test_checksums_do_not_depend_on_the_platform_code_page(self):
        from pathlib import Path
        folder = Path(__file__).resolve().parent.parent / "src" / "chitragupta" / "migrations"
        for name, sql in migration_files(library=True):
            utf8 = (folder / f"{name}.sql").read_bytes().decode("utf-8").replace("\r\n", "\n")
            self.assertEqual(sql, utf8, name)

    def test_a_library_migrated_by_an_older_windows_build_still_opens_and_tampering_still_fails(self):
        path = self.root / "windows-legacy.sqlite3"
        with LibraryRepository(path) as repo:
            repo.migrate()
            legacy = 0
            for name, sql in migration_files(library=True):
                if not sql.isascii():          # what a cp1252 build recorded for the same file
                    try:
                        old = hashlib.sha256(sql.encode().decode("cp1252").encode()).hexdigest()
                    except UnicodeDecodeError:
                        continue               # a cp1252 build could not have read it at all
                    repo.connection.execute("UPDATE schema_migrations SET checksum=? WHERE version=?", (old, name))
                    legacy += 1
            repo.connection.commit()
            self.assertGreater(legacy, 0)
            repo.verify()
            repo.migrate()                     # nothing pending, nothing rewritten
            repo.connection.execute("UPDATE schema_migrations SET checksum='tampered' WHERE version='0009_ai_platform'")
            repo.connection.commit()
            with self.assertRaisesRegex(SafeError, "migration_checksum_mismatch"):
                repo.verify()
