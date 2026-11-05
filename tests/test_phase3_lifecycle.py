"""M9 local lifecycle evidence: populated forward upgrade, backup -> restore and erasure on the restore.

Invented data in temporary, protected local files only; this is regression evidence for the offline
implementation, not remote recovery or Dev approval. Invariants: the new migration applies to a populated
earlier schema without touching existing rows; a SQLite online backup restores to a database that passes
checksum verification with identical Phase 3 rows, budget holds and erasure fence; erasing the restored
copy removes every Phase 3 row (uncertain holds stay charged) and leaves the original intact. Rows of
the retired Plans feature (2026-11-05 cleanup) are written as that release did; they survive the upgrade
and backup untouched and are still removed by erasure.
"""
import json
import os
import sqlite3
from unittest.mock import patch

from chitragupta.ingestion import parse_export_bytes
from chitragupta.learning import assist, providers, worker
from chitragupta.research import sessions
from chitragupta.library import PHRASE, LibraryRepository
from chitragupta.storage import migration_files
from tests.helpers import envelope, record
from tests.test_learning_jobs import LearningCase
from tests.test_research_permissions import URL, Fetcher, extractor

TABLES = ("analysis_runs", "knowledge_cards", "action_plans", "plan_versions", "assist_runs", "assist_attempts",
          "assist_budget_links", "assist_proposals")


class LifecycleTests(LearningCase):
    def snapshot(self, repo):
        counts = {t: repo.connection.execute(f"SELECT count(*) FROM {t} WHERE owner_id='alice'").fetchone()[0]
                  for t in TABLES}
        held = repo.connection.execute("SELECT coalesce(sum(reserved_micros),0), coalesce(sum(spent_micros),0) "
                                       "FROM learning_budgets").fetchone()
        fence = repo.connection.execute("SELECT deletion_generation, fence FROM owner_learning_state "
                                        "WHERE owner_id='alice'").fetchone()
        return counts, tuple(held), tuple(fence)

    def test_populated_upgrade_backup_restore_and_erasure_of_the_restore(self):
        earlier = [m for m in migration_files(library=True) if m[0] < "0003da"]
        self.assertLess(len(earlier), len(migration_files(library=True)))
        old = LibraryRepository(self.root / "upgrade.sqlite3")
        self.addCleanup(old.close)
        with patch("chitragupta.storage.migration_files", lambda library=False: earlier):
            old.migrate(earlier)                                     # the release before assist drafts
            old.commit_export(parse_export_bytes(json.dumps(
                envelope(*(record(n, enriched=True) for n in range(1, 4)))).encode()), owner_id="alice")
            at = self.clock().isoformat()
            with old.transaction():                                  # as the retired Plans feature wrote them
                old._batch([("INSERT INTO action_plans VALUES ('alice',?,'active',1,NULL,'plan-op-0001',?,?)",
                             ("c" * 32, at, at)),
                            ("INSERT INTO plan_versions VALUES ('alice',?,?,1,'user',0,?,?)",
                             ("d" * 32, "c" * 32, '{"goal":"Try retries"}', at))])
        with self.assertRaisesRegex(Exception, "migration_required"):
            old.verify()                                             # the current code refuses until upgraded
        before = old.connection.execute("SELECT count(*) FROM items").fetchone()[0]
        old.migrate()                                                # forward upgrade on populated data
        old.verify()
        self.assertEqual((old.connection.execute("SELECT count(*) FROM items").fetchone()[0],
                          old.connection.execute("SELECT version FROM action_plans").fetchone()[0]), (before, 1))

        self.repo = old
        self.activate()
        worker.run(old, "alice", providers.fake_provider(), max_jobs=20, max_seconds=60, clock=self.clock)
        session = sessions.create_session(old, "alice", question="How do retries work?",
                                          client_operation_id="research-op-0001", at=self.clock())
        resource = sessions.add_resource(old, "alice", session["id"], url=URL, at=self.clock())
        sessions.set_permissions(old, "alice", session["id"], expected_version=0, at=self.clock(), grant=[
            {"action": a, "resource_id": resource["id"]}
            for a in ("fetch_exact_url", "save_evidence", "disclose_evidence_to_model")])
        sessions.run_fetch(old, "alice", session["id"], resource["id"], fetcher=Fetcher(), extractor=extractor,
                           clock=self.clock)
        assist.queue(old, "alice", "research_draft", session["id"], client_operation_id="draft-op-0001",
                     at=self.clock())
        assist.queue(old, "alice", "research_draft", session["id"], client_operation_id="draft-op-0002",
                     at=self.clock())
        worker.run_workflows(old, "alice", providers.fake_provider(), max_jobs=1, max_seconds=60, clock=self.clock,
                             drafts=True)
        worker.run_workflows(old, "alice", providers.fake_provider(lambda p: (500, {"error": "x"})), max_jobs=1,
                             max_seconds=60, clock=self.clock, drafts=True)      # leaves one uncertain hold
        original = self.snapshot(old)
        self.assertGreater(original[1][0], 0)                        # an uncertain hold is in the backup

        backup_path = self.root / "backup.sqlite3"
        target = sqlite3.connect(backup_path)
        old.connection.backup(target)
        target.close()
        with self.assertRaisesRegex(Exception, "database_not_private"):
            LibraryRepository(backup_path)                           # a restore must be made private first
        if os.name == "nt":
            from chitragupta.windows_security import protect_private_path
            protect_private_path(backup_path)
        else:
            os.chmod(backup_path, 0o600)
        restored = LibraryRepository(backup_path)
        self.addCleanup(restored.close)
        restored.verify()                                            # same migrations and checksums
        self.assertEqual(self.snapshot(restored), original)

        restored.erase_library("alice", PHRASE)
        counts, (reserved, spent), _ = self.snapshot(restored)
        self.assertEqual(counts, dict.fromkeys(TABLES, 0))
        self.assertEqual((reserved, spent), (0, original[1][1] + original[1][0]))   # holds charged, never reset
        self.assertEqual(self.snapshot(old), original)               # the source database is untouched
