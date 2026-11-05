"""Rehearsal of the one-shot Dev verification ``phase3-final-synthetic-v1`` over loopback Hrana (invented data).

The same runner as the live task, against a populated Phase 2 schema: controlled forward migration of
exactly the pending migrations, isolated synthetic writes/reads, denial probes, aggregate checks, total
request accounting (including close) within 180, receipt reuse refusal, refusal of an unrecognized schema
before any mutation, and no retry after an uncertain commit or an exhausted budget.
"""
import json
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta.dev_database import TursoLibraryRepository
from chitragupta import phase3_dev_verification as p3
from chitragupta.storage import migration_files
from chitragupta.ingestion import parse_export_bytes
from tests.helpers import envelope, record
from tests.test_hrana_http import LoopbackCase

PHASE2 = [m for m in migration_files(library=True) if m[0] < "0003"]


class Phase3DevRehearsalTests(LoopbackCase):
    def remote_library(self, server):
        config = self.config()
        return TursoLibraryRepository(config, connector=lambda *_a, **_k: self.transport(server, config))

    def source(self, *rows):
        return parse_export_bytes(json.dumps(envelope(*rows)).encode())

    def seeded(self, name, populated=False):
        """A Phase 2 Dev-like database; ``populated`` mirrors Dev's size (620 invented items)."""
        from tests.synthetic620 import export_payload
        server = self.server(name, idle_close_after=3)
        source = parse_export_bytes(json.dumps(export_payload()).encode()) if populated \
            else self.source(record(1), record(2))
        with patch("chitragupta.storage.migration_files", lambda library=False: PHASE2):
            with self.remote_library(server) as repo:
                repo.migrate(PHASE2)
                repo.commit_export(source, owner_id="existing-owner")
        server.requests.clear()
        return server

    def run_against(self, server, receipt, **config):
        config = self.config(CHITRAGUPTA_PHASE1B_MAX_REQUESTS=str(config.get("requests", 180)),
                             CHITRAGUPTA_PHASE1B_MAX_SECONDS="600")
        transports = []

        def repository(config, **kwargs):
            def connector(*_a, **_k):
                transport = self.transport(server, config)
                transports.append(transport)
                return transport
            return TursoLibraryRepository(config, connector=connector, **kwargs)
        with patch.object(p3, "load_dev_config", return_value=config), \
                patch.object(p3, "TursoLibraryRepository", repository), \
                patch.object(p3, "RECEIPT", self.root / receipt):
            return p3.run_verification(), config, transports

    def test_full_rehearsal_migrates_pending_and_stays_within_180_requests(self):
        server = self.seeded("rehearsal.db", populated=True)            # Dev-sized: 620 existing items
        report, config, transports = self.run_against(server, "receipt.json")
        self.assertEqual(report["status"], "PASS", report)
        self.assertEqual(report["preflight"]["pending"], [n for n, _ in migration_files(library=True)][len(PHASE2):])
        self.assertEqual(report["migrated"], report["preflight"]["pending"])
        self.assertEqual(report["requests"], len(server.requests))
        self.assertEqual(len(transports), 1)
        self.assertLessEqual(report["requests"], p3.MAX_REQUESTS)
        receipt = (self.root / "receipt.json").read_text()
        self.assertEqual(json.loads(receipt)["status"], "PASS")
        for secret in (config.auth_token, config.expected_host, p3.TOKEN, "existing-owner"):
            self.assertNotIn(secret, receipt)
        with self.remote_library(server) as repo:                    # the existing owner is untouched
            self.assertEqual(repo.list_items("existing-owner")["total"], 620)
        before = len(server.requests)
        with self.assertRaisesRegex(SafeError, "dev_verification_already_attempted"):
            self.run_against(server, "receipt.json")
        self.assertEqual(len(server.requests), before)
        print(f"[phase3-dev-verification] rehearsal incl. migration and close: {report['requests']}/180 requests, "
              f"{report['seconds']} s")

    def test_batched_rebuild_equals_the_per_item_rebuild(self):
        from chitragupta import search
        from chitragupta.library import LibraryRepository
        from tests.synthetic620 import export_payload
        repo = LibraryRepository(self.root / "local.sqlite3")
        self.addCleanup(repo.close)
        repo.migrate()
        repo.commit_export(parse_export_bytes(json.dumps(export_payload()).encode()), owner_id="owner-a")
        repo.update_annotation("owner-a", repo.list_items("owner-a")["items"][0]["id"],
                               {"topics": ["Retry Keys"], "topics_override_set": True, "user_title": "Mine"}, 0)
        tables = "SELECT * FROM library_entries ORDER BY fts_rowid", \
            "SELECT rowid, owner_id, item_id, revision_id, body, author_label, user_title, topics FROM items_fts ORDER BY rowid"
        with repo.transaction():
            search.rebuild(repo.connection)
            old = [[tuple(r) for r in repo.connection.execute(q)] for q in tables]
        with repo.transaction():
            search.rebuild_batched(repo, chunk=7)                   # an uneven chunk on purpose
            new = [[tuple(r) for r in repo.connection.execute(q)] for q in tables]
        self.assertEqual(new, old)
        self.assertEqual(len(new[0]), 620)
        self.assertEqual(search.check(repo.connection)["mismatches"], 0)

    def test_populated_620_upgrade_has_bounded_remote_requests(self):
        from tests.synthetic620 import export_payload
        server = self.server("populated.db", idle_close_after=3)
        with patch("chitragupta.storage.migration_files", lambda library=False: PHASE2):
            with self.remote_library(server) as repo:
                repo.migrate(PHASE2)
                repo.commit_export(parse_export_bytes(json.dumps(export_payload()).encode()), owner_id="existing-owner")
        server.requests.clear()
        with self.remote_library(server) as repo:
            repo.migrate()
            repo.verify()
            self.assertEqual(repo.list_items("existing-owner")["total"], 620)
        print(f"[phase3-dev-verification] populated 620-item forward migration: {len(server.requests)} requests")
        self.assertLessEqual(len(server.requests), 100)       # was ~6,800 (11 round trips per item) before batching

    def test_unrecognized_schema_is_refused_before_any_mutation(self):
        server = self.seeded("unknown.db")
        with self.remote_library(server) as repo, repo.transaction():
            repo.connection.execute("CREATE TABLE unexpected (id INTEGER)")
        server.requests.clear()
        report, _, _ = self.run_against(server, "receipt-unknown.json")
        self.assertEqual((report["status"], report["error"], report["steps"]),
                         ("BLOCKED", "dev_schema_mismatch", ["schema"]))
        self.assertFalse(any("CREATE" in " ".join(r["sql"]) for r in server.requests if r.get("sql")))

    def test_uncertain_commit_or_exhausted_budget_stop_without_retry(self):
        commits = []

        def fault(_index, entry):
            if entry.get("sql") == ["COMMIT"]:
                commits.append(1)
                if len(commits) == 1:                                # the migration commit
                    return {"drop_response": True}
            return None
        server = self.seeded("uncertain.db")
        server.fault = fault
        report, _, _ = self.run_against(server, "receipt-uncertain.json")
        self.assertEqual((report["status"], report["error"]), ("BLOCKED", "remote_commit_unknown"))
        self.assertEqual(server.requests[-1]["sql"], ["COMMIT"])       # nothing after the uncertain commit
        self.assertEqual(report["requests"], len(server.requests))
        server = self.seeded("budget.db")
        # 30 < the small rehearsal's ~38 requests (the retired plan_draft step used to push it past 40).
        report, _, _ = self.run_against(server, "receipt-budget.json", requests=30)
        self.assertEqual(report["status"], "BLOCKED")
        self.assertLessEqual(report["requests"], 30)
        self.assertEqual(report["requests"], len(server.requests))
