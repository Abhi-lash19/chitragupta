"""Requirement regressions for the independent Phase 1A findings; synthetic input only."""
import sqlite3
from unittest.mock import patch

from chitragupta.ingestion import read_export
from chitragupta.storage import Repository
from tests.helpers import OfflineCase, envelope, record


class ReviewRegressionTests(OfflineCase):
    def setUp(self):
        super().setUp()
        self.repository = Repository(self.root/'review.sqlite3')
        self.addCleanup(self.repository.close)
        self.repository.migrate()

    def load(self, *rows):
        return read_export(self.export(envelope(*rows)))

    def test_current_capture_provenance_improves_without_rewriting_evidence(self):
        url = 'https://example.invalid/source'
        body = 'Invented source reference: ' + url
        self.repository.commit_export(self.load(record(text=body)))
        before = tuple(self.repository.connection.execute('SELECT * FROM item_revisions').fetchone())
        improved = self.load(record(text=body, links=[url]))
        self.repository.commit_export(improved)
        current = self.repository.current(improved, 'local')
        identity = ('x', improved.records[0].item.external_id)
        self.assertEqual(current[identity]['links'][0]['origin'], 'structured')
        self.assertEqual(tuple(self.repository.connection.execute('SELECT * FROM item_revisions').fetchone()), before)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM item_revisions').fetchone()[0], 1)

    def test_current_quality_clears_obsolete_warnings_but_retains_snapshots(self):
        first = record(url=None)
        self.repository.commit_export(self.load(first))
        before = [tuple(r) for r in self.repository.connection.execute('SELECT * FROM import_records')]
        improved = self.load(record())
        self.repository.commit_export(improved)
        observations = self.repository.current_observations(improved, 'local')
        selected = observations[('x', improved.records[0].item.external_id)]
        self.assertNotIn('derived_source_url', selected.item.quality['issues'])
        self.assertEqual(selected.ordinal, 0)
        self.assertEqual([tuple(r) for r in self.repository.connection.execute('SELECT * FROM import_records ORDER BY rowid LIMIT 1')], before)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM item_revisions').fetchone()[0], 1)

    def test_valid_quote_and_reply_pointers_still_warn_that_target_bodies_are_missing(self):
        quote = record(enriched=True, isQuote=True,
                       quotedUrl='https://x.com/synthetic/status/1000000000000000999')
        reply = record(2, enriched=True, isReply=True, inReplyToId='1000000000000000998')
        source = self.load(quote, reply)
        for row in source.records:
            self.assertIn('missing_relationship_context', row.issues)
        self.assertIn('missing_quote_context', source.records[0].issues)
        self.assertIn('missing_reply_context', source.records[1].issues)
        self.assertEqual(len(source.records), 2)

    def test_raw_record_and_run_capture_fields_cannot_be_updated(self):
        self.repository.commit_export(self.load(record()))
        updates = [
            "UPDATE import_records SET raw_json='{}'",
            "UPDATE import_records SET normalized_json='{}'",
            "UPDATE import_runs SET envelope_json='{}'",
            "UPDATE import_runs SET file_digest='replacement'",
        ]
        for sql in updates:
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.repository.connection.execute(sql)

    def test_later_poorer_quality_does_not_replace_selected_observation(self):
        rich = self.load(record(links=[]))
        self.repository.commit_export(rich)
        identity = ('x', rich.records[0].item.external_id)
        original = self.repository.current_observations(rich, 'local')[identity]
        self.repository.commit_export(self.load(record()))
        self.assertEqual(self.repository.current_observations(rich, 'local')[identity], original)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM import_records').fetchone()[0], 2)

    def test_equal_field_states_cannot_hide_loss_of_structured_link_provenance(self):
        url = 'https://example.invalid/source'
        body = 'Invented source reference: ' + url
        rich = self.load(record(text=body, links=[url, 'invalid']))
        self.repository.commit_export(rich)
        original = self.repository.current_observations(rich, 'local')
        poorer = self.load(record(text=body, links=['invalid']))
        self.assertEqual(rich.records[0].item.quality, poorer.records[0].item.quality)
        self.repository.commit_export(poorer)
        self.assertEqual(self.repository.current_observations(rich, 'local'), original)

    def test_completed_snapshots_results_and_run_status_cannot_be_reopened(self):
        self.repository.commit_export(self.load(record()))
        for sql in ("UPDATE import_records SET outcome='quarantined'",
                    "UPDATE import_records SET issues_json='[]'",
                    "UPDATE import_runs SET status='staged'",
                    "UPDATE import_runs SET summary_json='{}'"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.repository.connection.execute(sql)

    def test_replace_cannot_bypass_capture_immutability(self):
        self.repository.commit_export(self.load(record()))
        for table in ('import_records', 'import_runs'):
            with self.subTest(table=table), self.assertRaises(sqlite3.IntegrityError):
                self.repository.connection.execute('INSERT OR REPLACE INTO '+table+' SELECT * FROM '+table)

    def test_replace_cannot_rewrite_existing_evidence_snapshot(self):
        self.repository.commit_export(self.load(record()))
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute(
                "INSERT OR REPLACE INTO item_revisions "
                "SELECT id,owner_id,item_id,schema_version,content_digest,'replacement',"
                "content_json,quality_json,created_at FROM item_revisions")

    def test_completed_file_capture_cannot_receive_extra_records(self):
        self.repository.commit_export(self.load(record()))
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute(
                "INSERT INTO import_records SELECT 'extra',owner_id,run_id,ordinal+1,"
                "item_id,revision_id,raw_json,normalized_json,outcome,effect,issues_json FROM import_records")

    def test_capture_unique_keys_cannot_be_replaced_using_a_different_id(self):
        self.repository.commit_export(self.load(record()))
        statements = (
            "INSERT OR REPLACE INTO import_records SELECT 'replacement',owner_id,run_id,ordinal,"
            "item_id,revision_id,raw_json,normalized_json,outcome,effect,issues_json FROM import_records",
            "INSERT OR REPLACE INTO import_runs SELECT 'replacement',owner_id,collection_id,adapter,"
            "adapter_version,normalizer_version,file_digest,envelope_json,status,summary_json,created_at,completed_at FROM import_runs",
        )
        for sql in statements:
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.repository.connection.execute(sql)

    def test_latest_metrics_refresh_without_changing_evidence_or_old_observation(self):
        source = self.load(record(likes=0))
        self.repository.commit_export(source)
        before = tuple(self.repository.connection.execute('SELECT * FROM import_records').fetchone())
        latest = self.load(record(likes=5))
        self.repository.commit_export(latest)
        selected = next(iter(self.repository.current_observations(latest, 'local').values()))
        self.assertEqual(selected.item.metrics['likes'], 5)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM item_revisions').fetchone()[0], 1)
        self.assertEqual(tuple(self.repository.connection.execute('SELECT * FROM import_records ORDER BY rowid LIMIT 1').fetchone()), before)

    def test_staged_capture_is_immutable_but_finalize_and_recovery_still_work(self):
        source = self.load(record())
        with patch.object(self.repository, '_after_stage', side_effect=RuntimeError('interruption')):
            with self.assertRaises(RuntimeError):
                self.repository.commit_export(source)
        for sql in ("UPDATE import_records SET raw_json='{}'", "UPDATE import_runs SET envelope_json='{}'"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                self.repository.connection.execute(sql)
        self.assertEqual(self.repository.commit_export(source).status, 'completed')

    def test_quality_pointer_rollback_retains_previous_current_snapshot(self):
        original = self.load(record(url=None))
        self.repository.commit_export(original)
        before = self.repository.current_observations(original, 'local')
        with patch.object(self.repository, '_after_record', side_effect=RuntimeError('interruption')):
            with self.assertRaises(RuntimeError):
                self.repository.commit_export(self.load(record()))
        self.assertEqual(self.repository.current_observations(original, 'local'), before)
        self.assertEqual(self.repository.commit_export(self.load(record())).status, 'completed')
        self.assertNotEqual(self.repository.current_observations(original, 'local'), before)

    def test_pointer_cannot_cross_owner_item_or_selected_evidence(self):
        self.repository.commit_export(self.load(record()), owner_id='owner-a')
        self.repository.commit_export(self.load(record(2)), owner_id='owner-b')
        rows = self.repository.connection.execute('SELECT * FROM current_item_observations ORDER BY owner_id').fetchall()
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute(
                "UPDATE current_item_observations SET import_record_id=? WHERE owner_id='owner-a'", (rows[1]['import_record_id'],))
        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.connection.execute(
                "UPDATE current_item_observations SET revision_id=? WHERE owner_id='owner-a'", (rows[1]['revision_id'],))
        source = self.load(record())
        selected = self.repository.current_observations(source, 'owner-a')
        self.assertEqual(len(selected), 1)
        self.assertEqual(self.repository.current_observations(source, 'not-an-owner'), {})

    def test_explicit_provenance_delete_is_not_blocked_by_update_guards(self):
        self.repository.commit_export(self.load(record()))
        self.repository.connection.execute('DELETE FROM import_runs')
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM import_records').fetchone()[0], 0)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM current_item_observations').fetchone()[0], 0)
        self.assertEqual(self.repository.connection.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_reference_without_a_true_flag_still_cannot_imply_read_context(self):
        source = self.load(record(enriched=True, isQuote=False, isReply=False,
            quotedUrl='https://x.com/synthetic/status/1000000000000000999', inReplyToId='1000000000000000998'))
        self.assertIn('missing_quote_context', source.records[0].issues)
        self.assertIn('missing_reply_context', source.records[0].issues)

    def test_source_present_in_same_export_does_not_invent_attached_thread_context(self):
        target = record(2)
        quote = record(enriched=True, isQuote=True, quotedUrl=target['url'])
        source = self.load(quote, target)
        self.assertIn('missing_quote_context', source.records[0].issues)
        self.assertNotIn('missing_relationship_context', source.records[1].issues)

    def test_context_warning_survives_staging_and_current_quality_read(self):
        source = self.load(record(enriched=True, isReply=True, inReplyToId='1000000000000000998'))
        self.repository.commit_export(source)
        current = next(iter(self.repository.current_observations(source, 'local').values()))
        self.assertIn('missing_reply_context', current.item.quality['issues'])
        self.assertEqual(self.repository.commit_export(source).status, 'replayed')


class LegacyUpgradeTests(OfflineCase):
    """Populate the unchanged 0001 schema, then exercise forward-only upgrades."""

    def setUp(self):
        super().setUp()
        from chitragupta.contracts import canonical
        from chitragupta.storage import migration_files
        from chitragupta.planning import plan
        self.path = self.root/'legacy.sqlite3'
        self.repository = Repository(self.path)
        self.addCleanup(self.repository.close)
        self.repository.migrate(migration_files()[:1])
        url = 'https://example.invalid/source'
        body = 'Invented legacy note: ' + url
        first = record(text=body, url=None)
        improved = record(text=body, links=[url])
        self.sources = [read_export(self.export(envelope(row))) for row in (first, improved)]
        self.old_items = []
        for source in self.sources:
            value = source.records[0].item.to_dict()
            value['quality']['normalizer_version'] = '1'
            self.old_items.append(value)
        db = self.repository.connection
        db.execute("INSERT INTO collections VALUES ('collection','local','x','x-bookmarks',NULL,'synthetic','2025-01-01')")
        db.execute("INSERT INTO items VALUES ('item','local','x',?,NULL,'2025-01-01')", (first['id'],))
        original = self.sources[0].records[0].item
        db.execute("INSERT INTO item_revisions VALUES ('revision','local','item','1',?,?,?,?,?)",
            (original.content_digest, original.original_text, canonical(original.content),
             canonical(self.old_items[0]['quality']), '2025-01-01'))
        for i, (source, item) in enumerate(zip(self.sources, self.old_items)):
            summary = plan(source)[0]
            summary.status = 'completed'
            db.execute("INSERT INTO import_runs VALUES (?, 'local', 'collection', 'xutil_json','1','1', ?,?,'completed',?,?,?)",
                (f'run-{i}', source.file_digest, canonical(source.metadata), canonical(summary.to_dict()), f'2025-01-0{i+1}', f'2025-01-0{i+1}'))
            db.execute("INSERT INTO import_records VALUES (?, 'local', ?, 0, 'item', 'revision', ?, ?, 'partial', ?, ?)",
                (f'record-{i}', f'run-{i}', canonical(source.records[0].raw), canonical(item),
                 'inserted' if i == 0 else 'unchanged', canonical(source.records[0].issues)))
        db.execute("UPDATE items SET current_revision_id='revision'")
        db.execute("INSERT INTO collection_items VALUES ('local','collection','item','2025-01-01','2025-01-02',NULL)")

    def snapshots(self):
        return {table:[tuple(row) for row in self.repository.connection.execute('SELECT * FROM '+table+' ORDER BY rowid')]
                for table in ('import_runs','import_records','item_revisions','items','collection_items')}

    def test_upgrade_backfills_best_legacy_quality_without_changing_history(self):
        before = self.snapshots()
        self.repository.migrate()
        self.assertEqual(self.snapshots(), before)
        current = next(iter(self.repository.current_observations(self.sources[1], 'local').values()))
        self.assertEqual(current.record_id, 'record-1')
        self.assertNotIn('derived_source_url', current.item.quality['issues'])
        self.assertEqual(current.item.content['links'][0]['origin'], 'structured')
        ledger = [tuple(r) for r in self.repository.connection.execute('SELECT * FROM schema_migrations')]
        self.repository.migrate()
        self.assertEqual([tuple(r) for r in self.repository.connection.execute('SELECT * FROM schema_migrations')], ledger)
        self.assertEqual(self.snapshots(), before)
        self.assertEqual(self.repository.connection.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_failed_backfill_rolls_back_new_schema_and_preserves_legacy_data(self):
        before = self.snapshots()
        with patch.object(self.repository, '_backfill_current_observations', side_effect=RuntimeError('backfill failure')):
            with self.assertRaises(RuntimeError):
                self.repository.migrate()
        self.assertEqual(self.snapshots(), before)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM schema_migrations').fetchone()[0], 1)
        self.assertIsNone(self.repository.connection.execute("SELECT name FROM sqlite_master WHERE name='current_item_observations'").fetchone())
        self.repository.migrate()
        self.repository.verify()

    def test_new_normalizer_reimport_appends_then_replays_without_evidence_duplication(self):
        self.repository.migrate()
        before = self.snapshots()
        source = self.sources[1]
        self.assertEqual(source.normalizer_version, '2')
        self.assertEqual(self.repository.commit_export(source).status, 'completed')
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM items').fetchone()[0], 1)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM item_revisions').fetchone()[0], 1)
        self.assertEqual(self.repository.connection.execute('SELECT count(*) FROM import_runs').fetchone()[0], 3)
        for table in ('import_runs','import_records'):
            self.assertEqual(self.snapshots()[table][:2], before[table])
        self.assertEqual(self.repository.commit_export(source).status, 'replayed')
        self.assertEqual(next(iter(self.repository.current_observations(source, 'local').values())).item.quality['normalizer_version'], '2')

    def test_readonly_old_schema_requires_explicit_upgrade_without_writes(self):
        from chitragupta.contracts import SafeError
        before = self.path.read_bytes()
        with Repository(self.path, readonly=True) as repository:
            with self.assertRaisesRegex(SafeError, 'migration_required'):
                repository.preview(self.sources[1])
        self.assertEqual(self.path.read_bytes(), before)

    def test_legacy_staged_capture_can_finalize_without_rewriting_or_relabeling(self):
        from dataclasses import replace
        from chitragupta.contracts import NormalizedItemV1, canonical
        source = read_export(self.export(envelope(record(3))))
        value = source.records[0].item.to_dict()
        value['quality']['normalizer_version'] = '1'
        legacy_record = replace(source.records[0], item=NormalizedItemV1.from_dict(value))
        legacy = replace(source, normalizer_version='1', records=(legacy_record,))
        db = self.repository.connection
        db.execute("INSERT INTO import_runs VALUES ('staged', 'local', 'collection', 'xutil_json','1','1', ?,?,'staged',NULL,'2025-01-01',NULL)",
                   (source.file_digest, canonical(source.metadata)))
        db.execute("INSERT INTO import_records VALUES ('staged-record','local','staged',0,NULL,NULL,?,?,'partial',NULL,?)",
                   (canonical(legacy_record.raw), canonical(value), canonical(legacy_record.issues)))
        self.repository.migrate()
        raw_before = tuple(db.execute("SELECT raw_json,normalized_json FROM import_records WHERE id='staged-record'").fetchone())
        self.assertEqual(self.repository.commit_export(legacy).status, 'completed')
        self.assertEqual(tuple(db.execute("SELECT raw_json,normalized_json FROM import_records WHERE id='staged-record'").fetchone()), raw_before)
        self.assertEqual(db.execute("SELECT normalizer_version FROM import_runs WHERE id='staged'").fetchone()[0], '1')
        self.assertEqual(self.repository.commit_export(legacy).status, 'replayed')

    def test_backfill_keeps_richer_snapshot_when_latest_legacy_observation_is_poorer(self):
        # Swap only the fixture's chronological order before immutability migration.
        self.repository.connection.execute("UPDATE import_runs SET completed_at='2025-01-03' WHERE id='run-0'")
        self.repository.migrate()
        current = next(iter(self.repository.current_observations(self.sources[1], 'local').values()))
        self.assertEqual(current.record_id, 'record-1')
        self.assertNotIn('derived_source_url', current.item.quality['issues'])
