"""Capture completeness and safe recovery requirements; invented source data only."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import sqlite3
from unittest.mock import patch

from chitragupta.contracts import SafeError, canonical
from chitragupta.ingestion import read_export
from chitragupta.storage import Repository, migration_files
from tests.helpers import OfflineCase, envelope, record


class StagedIntegrityTests(OfflineCase):
    def setUp(self):
        super().setUp()
        self.source = read_export(self.export(envelope(record(), record(2))))

    def repository(self, name, *, legacy=False):
        repository = Repository(self.root / (name + '.sqlite3'))
        self.addCleanup(repository.close)
        repository.migrate(migration_files()[:2] if legacy else None)
        return repository

    def legacy_capture(self, name, *, metadata=None, source=None):
        """An interrupted capture in the published schema, before the sealing fix."""
        repository = self.repository(name, legacy=True)
        source = self.source if source is None else source
        db = repository.connection
        db.execute("INSERT INTO collections VALUES ('collection','local','x','x-bookmarks',NULL,'synthetic','2025-01-01')")
        db.execute("INSERT INTO import_runs VALUES ('run','local','collection','xutil_json','1','2',?,?,'staged',NULL,'2025-01-01',NULL)",
                   (source.file_digest, canonical(source.metadata if metadata is None else metadata)))
        for observation in source.records:
            db.execute("INSERT INTO import_records VALUES (?,'local','run',?,NULL,NULL,?,?,'partial',NULL,?)",
                       (str(observation.ordinal), observation.ordinal, canonical(observation.raw),
                        canonical(observation.item.to_dict()), canonical(observation.issues)))
        return repository

    def snapshot(self, repository):
        return {table: [tuple(row) for row in repository.connection.execute('SELECT * FROM ' + table + ' ORDER BY rowid')]
                for table in ('collections', 'import_runs', 'import_records', 'items', 'item_revisions',
                              'collection_items', 'current_item_observations')}

    def test_sealed_stage_rejects_set_and_result_changes_then_resumes_all_positions(self):
        repository = self.repository('sealed')
        source = read_export(self.export(envelope(record(), record(2, text=None), record(3, id=7))))
        with patch.object(repository, '_after_stage', side_effect=RuntimeError('interrupted')):
            with self.assertRaises(RuntimeError):
                repository.commit_export(source, allow_partial=True)
        before = self.snapshot(repository)
        mutations = (
            "INSERT INTO import_records SELECT 'extra',owner_id,run_id,3,NULL,NULL,raw_json,"
            "normalized_json,outcome,effect,issues_json FROM import_records WHERE ordinal=0",
            "DELETE FROM import_records WHERE ordinal=0",
            "UPDATE import_records SET issues_json='[]' WHERE ordinal=0",
        )
        for sql in mutations:
            with self.subTest(mutation=sql):
                with repository.transaction():
                    with self.assertRaises(sqlite3.IntegrityError):
                        repository.connection.execute(sql)
                self.assertEqual(self.snapshot(repository), before)
        result = repository.commit_export(source, allow_partial=True)
        self.assertEqual(result.total, 3)
        self.assertEqual(result.outcomes['quarantined'], 1)
        self.assertEqual(result.quality['metadata_only'], 1)
        self.assertEqual(repository.connection.execute('SELECT count(*) FROM items').fetchone()[0], 2)
        self.assertEqual(repository.commit_export(source, allow_partial=True).status, 'replayed')

    def test_run_status_cannot_skip_or_forge_finalization(self):
        # Independent review P1-06: a plain second connection marked a sealed
        # staged run completed, so replay reported a forged summary forever.
        repository = self.repository('forged')
        with patch.object(repository, '_after_stage', side_effect=RuntimeError('interrupted')):
            with self.assertRaises(RuntimeError):
                repository.commit_export(self.source)
        other = sqlite3.connect(self.root / 'forged.sqlite3', isolation_level=None)
        self.addCleanup(other.close)
        before = self.snapshot(repository)
        forged = canonical({'status': 'completed', 'total': 2})
        attempts = {
            'skip finalization': ["UPDATE import_runs SET status='completed', summary_json=?, completed_at='2025-01-01'"],
            'hand-set results': ["UPDATE import_runs SET status='committing'",
                                 "UPDATE import_records SET outcome='accepted', effect='inserted'",
                                 "UPDATE import_runs SET status='completed', summary_json=?, completed_at='2025-01-01'"],
            'reopen committing': ["UPDATE import_runs SET status='committing'",
                                  "UPDATE import_runs SET status='staged'"],
        }
        for name, statements in attempts.items():
            with self.subTest(name):
                other.execute('BEGIN IMMEDIATE')
                try:
                    with self.assertRaises(sqlite3.IntegrityError):
                        for sql in statements:
                            other.execute(sql, (forged,) if '?' in sql else ())
                finally:
                    other.execute('ROLLBACK')
                self.assertEqual(self.snapshot(repository), before)
        result = repository.commit_export(self.source)
        self.assertEqual(result.status, 'completed')
        self.assertEqual(repository.connection.execute('SELECT count(*) FROM items').fetchone()[0], 2)
        self.assertEqual(repository.commit_export(self.source).status, 'replayed')

    def test_completion_requires_each_record_linked_to_its_own_evidence(self):
        # Independent re-review P1-06: linking a staged later export to existing,
        # stale revisions completed it, so its new evidence was never stored.
        repository = self.repository('relinked')
        repository.commit_export(self.source)
        later = read_export(self.export(envelope(record(text='changed invented note'), record(2)), name='later.json'))
        with patch.object(repository, '_after_stage', side_effect=RuntimeError('interrupted')):
            with self.assertRaises(RuntimeError):
                repository.commit_export(later)
        other = sqlite3.connect(self.root / 'relinked.sqlite3', isolation_level=None)
        self.addCleanup(other.close)
        before = self.snapshot(repository)
        identity = "json_extract(import_records.normalized_json, '$.external_id')"
        links = {'stale revision': '=', 'other item': '!='}
        for name, match in links.items():
            item = f"SELECT {{}} FROM items i WHERE i.owner_id=import_records.owner_id AND i.external_id{match}{identity}"
            with self.subTest(name):
                other.execute('BEGIN IMMEDIATE')
                try:
                    other.execute("UPDATE import_runs SET status='committing' WHERE status='staged'")
                    other.execute(f"UPDATE import_records SET outcome='accepted', effect='unchanged', "
                                  f"item_id=({item.format('i.id')}), revision_id=({item.format('i.current_revision_id')}) "
                                  f"WHERE run_id=(SELECT id FROM import_runs WHERE status='committing')")
                    with self.assertRaises(sqlite3.IntegrityError):
                        other.execute("UPDATE import_runs SET status='completed', summary_json=?, completed_at='2025-01-01' "
                                      "WHERE status='committing'", (canonical({'status': 'completed', 'total': 2}),))
                finally:
                    other.execute('ROLLBACK')
                self.assertEqual(self.snapshot(repository), before)
        self.assertEqual(repository.commit_export(later).status, 'completed')
        self.assertEqual(repository.connection.execute(
            "SELECT count(*) FROM item_revisions WHERE original_text='changed invented note'").fetchone()[0], 1)
        self.assertEqual(repository.commit_export(later).status, 'replayed')

    def test_completion_reuses_a_revision_that_differs_only_in_link_origin(self):
        # Revision identity ignores link origin, so the completion guard must too.
        url = 'https://example.invalid/a'
        repository = self.repository('origin')
        first = read_export(self.export(envelope(record(enriched=True, text='note ' + url, links=[url]))))
        second = read_export(self.export(envelope(record(enriched=True, text='note ' + url, links=[])), name='second.json'))
        self.assertEqual(first.records[0].item.content_digest, second.records[0].item.content_digest)
        self.assertNotEqual(first.records[0].item.content, second.records[0].item.content)
        self.assertEqual(repository.commit_export(first).status, 'completed')
        result = repository.commit_export(second)
        self.assertEqual((result.status, result.effects['unchanged']), ('completed', 1))
        self.assertEqual(repository.connection.execute('SELECT count(*) FROM item_revisions').fetchone()[0], 1)

    def test_damaged_legacy_captures_refuse_without_publishing_or_rewriting_evidence(self):
        cases = {
            'missing': (None, "DELETE FROM import_records WHERE ordinal=0"),
            'extra': (None, "INSERT INTO import_records SELECT 'extra',owner_id,run_id,2,NULL,NULL,raw_json,normalized_json,outcome,effect,issues_json FROM import_records WHERE ordinal=0"),
            'gap': (None, "DELETE FROM import_records WHERE ordinal=1"),
            'declared_count': ({**self.source.metadata, 'count': 3}, None),
            'boolean_count': ({**self.source.metadata, 'count': True}, None),
            'envelope': ({**self.source.metadata, 'folder': 'changed'}, None),
            'raw_substitution': (None, None),
            'normalized_substitution': (None, None),
            'source_issues': (None, "UPDATE import_records SET issues_json='[]' WHERE ordinal=0"),
        }
        for name, (metadata, mutation) in cases.items():
            with self.subTest(scenario=name):
                # True numerically equals one: verify strict count typing even
                # when a permissive equality check would match the actual size.
                source = read_export(self.export(envelope(record()))) if name == 'boolean_count' else self.source
                repository = self.legacy_capture(name, metadata=metadata, source=source)
                db = repository.connection
                if mutation:
                    db.execute(mutation)
                if name == 'gap':
                    # Same record count, but ordinals 0,2: count-only validation is insufficient.
                    db.execute("INSERT INTO import_records SELECT 'replacement',owner_id,run_id,2,NULL,NULL,raw_json,normalized_json,outcome,effect,issues_json FROM import_records WHERE ordinal=0")
                if name == 'raw_substitution':
                    # Delete/reinsert is possible in the legacy schema despite UPDATE guards.
                    row = list(db.execute("SELECT * FROM import_records WHERE ordinal=0").fetchone())
                    row[6] = canonical(record(99))
                    db.execute("DELETE FROM import_records WHERE ordinal=0")
                    db.execute("INSERT INTO import_records VALUES (?,?,?,?,?,?,?,?,?,?,?)", row)
                if name == 'normalized_substitution':
                    row = list(db.execute("SELECT * FROM import_records WHERE ordinal=0").fetchone())
                    row[7] = canonical(self.source.records[1].item.to_dict())
                    db.execute("DELETE FROM import_records WHERE ordinal=0")
                    db.execute("INSERT INTO import_records VALUES (?,?,?,?,?,?,?,?,?,?,?)", row)
                before = self.snapshot(repository)
                ledger = [tuple(row) for row in db.execute('SELECT * FROM schema_migrations ORDER BY version')]
                if name in ('missing', 'extra', 'gap', 'declared_count', 'boolean_count'):
                    with self.assertRaisesRegex(SafeError, '^staged_capture_mismatch$'):
                        repository.migrate()
                    self.assertEqual([tuple(row) for row in db.execute('SELECT * FROM schema_migrations ORDER BY version')], ledger)
                else:
                    repository.migrate()
                    with self.assertRaisesRegex(SafeError, '^staged_capture_mismatch$'):
                        repository.commit_export(source)
                self.assertEqual(self.snapshot(repository), before)
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_valid_legacy_capture_upgrades_and_recovers_without_source_rewrites(self):
        repository = self.legacy_capture('valid-legacy')
        db = repository.connection
        captured = [tuple(row) for row in db.execute('SELECT ordinal,raw_json,normalized_json FROM import_records ORDER BY ordinal')]
        repository.migrate()
        result = repository.commit_export(self.source)
        self.assertEqual(result.total, 2)
        self.assertEqual(result.effects['inserted'], 2)
        self.assertEqual([tuple(row) for row in db.execute('SELECT ordinal,raw_json,normalized_json FROM import_records ORDER BY ordinal')], captured)
        self.assertEqual(repository.commit_export(self.source).status, 'replayed')
        self.assertEqual(db.execute('SELECT count(*) FROM import_records').fetchone()[0], 2)
        # Empty captures must seal successfully too: zero is a count, not "unset".
        empty = read_export(self.export(envelope()))
        self.assertEqual(repository.commit_export(empty).total, 0)
        self.assertEqual(repository.commit_export(empty).status, 'replayed')
        self.assertEqual(db.execute('SELECT count(*) FROM items').fetchone()[0], 2)

    def test_bad_initial_count_or_ordinals_never_become_a_durable_capture(self):
        invalid = (
            replace(self.source, metadata={**self.source.metadata, 'count': 3}),
            replace(self.source, records=(self.source.records[0], replace(self.source.records[1], ordinal=3))),
        )
        for index, source in enumerate(invalid):
            with self.subTest(scenario=index):
                repository = self.repository('bad-initial-' + str(index))
                before = self.snapshot(repository)
                with self.assertRaisesRegex(SafeError, '^staged_capture_mismatch$'):
                    repository.commit_export(source)
                self.assertEqual(self.snapshot(repository), before)

    def test_explicit_expiry_cleanup_race_fails_safely_and_allows_fresh_retry(self):
        repository = self.repository('cleanup-race')
        old = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat().replace('+00:00', 'Z')

        def cleanup():
            with Repository(repository.path) as other:
                self.assertEqual(other.cleanup_staging(commit=True)['expired_staged_runs'], 1)

        with patch('chitragupta.storage.now', return_value=old), patch.object(repository, '_after_stage', side_effect=cleanup):
            with self.assertRaisesRegex(SafeError, '^staged_capture_missing$'):
                repository.commit_export(self.source)
        self.assertEqual(repository.connection.execute('SELECT count(*) FROM items').fetchone()[0], 0)
        self.assertEqual(repository.connection.execute('SELECT count(*) FROM import_records').fetchone()[0], 0)
        self.assertEqual(repository.commit_export(self.source).effects['inserted'], 2)
        self.assertEqual(repository.connection.execute('PRAGMA foreign_key_check').fetchall(), [])
