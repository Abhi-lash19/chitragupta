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
