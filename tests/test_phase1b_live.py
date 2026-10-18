"""Owner-executed Phase 1B live harness, verified only against synthetic loopback servers.

Sockets may reach 127.0.0.1 only (LoopbackCase). Hosts, tokens, owners and
content are invented; nothing here contacts Turso or reads real settings.
"""
import contextlib
from dataclasses import replace
import io
import json
import sqlite3
from unittest.mock import patch

from chitragupta import phase1b_live as live
from chitragupta.hrana_http import HranaHttpConnection
from chitragupta.ingestion import read_export
from chitragupta.libsql_compat import Phase1BConfig
from chitragupta.storage import Repository, migration_files
from tests.helpers import OfflineCase, envelope, record
from tests.hrana_server import HOST, client_context
from tests.test_hrana_http import TOKEN, LoopbackCase
from tests.test_libsql_compat import valid_settings

RUN_ID = valid_settings()["CHITRAGUPTA_PHASE1B_RUN_ID"]
FOREIGN = "foreign-owner"


def dump(path):
    """Full SQL dump, including FTS5 WITHOUT ROWID shadow tables."""
    connection = sqlite3.connect(path)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def read_only(requests):
    return all(sql.startswith(("PRAGMA", "SELECT")) for r in requests for sql in r["sql"])


def longest_transaction(requests):
    """Most HTTP requests (each a fresh TLS connection) spent inside one transaction."""
    longest, current = 0, None
    for entry in requests:
        sql = entry["sql"][0] if entry["sql"] else ""
        if "BEGIN IMMEDIATE" in entry["sql"]:  # The fixed foreign-key + BEGIN batch.
            current = 1
        elif current is not None:
            current += 1
            if sql.startswith(("COMMIT", "ROLLBACK")):
                longest, current = max(longest, current), None
    return longest


def expire_streams(server):
    """Server-side expiry of abandoned streams rolls their transactions back."""
    with server.lock:
        for connection in server.streams.values():
            connection.close()
        server.streams.clear()


def execute(server, *statements):
    connection = sqlite3.connect(server.database)
    try:
        for statement in statements:
            connection.execute(statement)
        connection.commit()
    finally:
        connection.close()


def altered_chain():
    chain = migration_files()
    return chain[:-1] + [(chain[-1][0], chain[-1][1] + "\nCREATE INDEX unreviewed_probe ON items(owner_id);\n")]


class LiveHarnessTests(LoopbackCase):
    def setUp(self):
        super().setUp()
        self.manifests = self.root / "manifests"
        self.settings = valid_settings()
        self.fingerprint = self.config().target_fingerprint

    def invoke(self, command, server, plan=live.PLAN):
        out, err = io.StringIO(), io.StringIO()
        factory = lambda config: HranaHttpConnection(  # noqa: E731
            config, _address=server.address, _ssl_context=client_context())
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = live.main([command, "--manifest-dir", str(self.manifests),
                              "--expect-fingerprint", self.fingerprint],
                             environ=self.settings, transport_factory=factory, plan=plan)
        return code, out.getvalue(), err.getvalue()

    def manifest(self):
        return json.loads(live.manifest_path(self.manifests, RUN_ID).read_text(encoding="utf-8"))

    def rows(self, server, owner_filter="owner_id LIKE 'phase1b:%'"):
        """(owner rows by table, cg_p1b objects) read directly from the server file."""
        connection = sqlite3.connect(server.database)
        try:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            rows = {t: [tuple(r) for r in connection.execute(f"SELECT * FROM {t} WHERE {owner_filter} ORDER BY rowid")]
                    for t in live.APPLICATION_TABLES if t in tables}
            objects = connection.execute("SELECT count(*) FROM sqlite_master WHERE name LIKE 'cg_p1b_%'").fetchone()[0]
        finally:
            connection.close()
        return rows, objects

    def assert_no_residue(self, server):
        rows, objects = self.rows(server)
        self.assertEqual((sum(map(len, rows.values())), objects), (0, 0))

    def test_full_run_passes_every_gate_within_budgets_without_residue_or_secrets(self):
        server = self.server()
        code, out, err = self.invoke("run", server)
        self.assertEqual((code, err), (0, ""))
        manifest_text = live.manifest_path(self.manifests, RUN_ID).read_text(encoding="utf-8")
        report_text = live.report_path(self.manifests, RUN_ID).read_text(encoding="utf-8")
        manifest, report = json.loads(manifest_text), json.loads(report_text)
        self.assertEqual(json.loads(out), report)
        self.assertEqual((manifest["state"], report["state"]), ("cleaned", "cleaned"))
        self.assertIs(manifest["reconciliation_required"], False)

        sessions = manifest["sessions"]
        self.assertEqual([s["name"] for s in sessions], [s.name for s in live.PLAN.sessions if s.name != "reconcile"])
        for session in sessions:
            self.assertEqual((session["status"], session["requests_known"]), ("passed", True), session["name"])
            self.assertLessEqual(session["requests"], session["cap"], session["name"])
        work = sum(s["requests"] for s in sessions if live.PLAN.session(s["name"]).kind == "work")
        self.assertLessEqual(work, live.PLAN.work_budget)
        # Accounting is exact: every HTTP request the server saw was charged.
        self.assertEqual(manifest["consumed_requests"], len(server.requests))
        self.assertLessEqual(manifest["consumed_requests"], live.PLAN.total)
        probe = next(s for s in sessions if s["name"] == "request_cap_probe")
        self.assertEqual((probe["requests"], probe["result"]["local_refusal"]), (3, "remote_request_limit"))

        rows, objects = self.rows(server, "1")
        self.assertEqual((sum(map(len, rows.values())), objects), (0, 0))
        connection = sqlite3.connect(server.database)
        self.addCleanup(connection.close)
        self.assertEqual(connection.execute("SELECT version, checksum FROM schema_migrations ORDER BY version").fetchall(),
                         live._local_ledger())
        self.assertEqual(len(live._local_ledger()), 8)
        for text in (manifest_text, report_text, out, err):
            for secret in (TOKEN, HOST, "libsql://"):
                self.assertNotIn(secret, text)
        print(f"\n[phase1b-live] requests/elapsed per session: "
              f"{[(s['name'], s['requests'], s['elapsed_seconds']) for s in sessions]}; "
              f"longest transaction: {longest_transaction(server.requests)} requests")

    def test_servers_that_close_idle_streams_pass_every_gate_within_budget(self):
        # Live D1-01 (redacted): the second autocommit reply carried a null
        # baton and preflight stopped with remote_stream_lost after 2 requests.
        for after in (2, 1):  # That exact sequence, then a close after every autocommit reply.
            with self.subTest(idle_close_after=after):
                self.manifests = self.root / f"manifests-{after}"
                server = self.server(f"idle-{after}.db", idle_close_after=after)
                code, _out, err = self.invoke("run", server)
                self.assertEqual((code, err), (0, ""))
                manifest = self.manifest()
                self.assertEqual(manifest["state"], "cleaned")
                self.assertEqual(manifest["consumed_requests"], len(server.requests))
                self.assertTrue(all(s["status"] == "passed" and s["requests"] <= s["cap"]
                                    for s in manifest["sessions"]))
                self.assertGreater(sum(s["server_stream_closures"] for s in manifest["sessions"]), 0)
                self.assert_no_residue(server)

    def test_non_empty_targets_are_refused_before_any_write(self):
        def foreign_table(server):
            connection = sqlite3.connect(server.database)
            connection.execute("CREATE TABLE unrelated_notes (body TEXT)")
            connection.execute("INSERT INTO unrelated_notes VALUES ('invented')")
            connection.commit()
            connection.close()

        def migrated_foreign_owner(server):
            with self.remote(server) as remote:
                remote.migrate()
                remote.commit_export(read_export(self.export(envelope(record()))), owner_id=FOREIGN)

        for name, prepare in (("foreign-table", foreign_table), ("migrated-foreign-owner", migrated_foreign_owner)):
            with self.subTest(name):
                self.manifests = self.root / name
                server = self.server(f"{name}.db")
                prepare(server)
                before, sent = dump(server.database), len(server.requests)
                code, out, err = self.invoke("run", server)
                self.assertEqual((code, out, json.loads(err)), (2, "", {"error": "target_not_isolated"}))
                self.assertEqual(dump(server.database), before)
                self.assertTrue(read_only(server.requests[sent:]))
                manifest = self.manifest()
                self.assertEqual((manifest["state"], manifest["writes_started"]), ("preflight_refused", False))
                self.assertEqual(manifest["preflight"]["classification"], "not_isolated")
                self.assertNotIn("internal_objects", manifest["preflight"])  # Counts and a hash only.
                self.assertNotIn("unrelated_notes", live.manifest_path(self.manifests, RUN_ID).read_text())
                sent = len(server.requests)
                code, _out, err = self.invoke("cleanup", server)
                self.assertEqual((code, json.loads(err)), (2, {"error": "cleanup_not_required"}))
                self.assertEqual(len(server.requests), sent)

    def test_work_sessions_cannot_spend_the_cleanup_reserve(self):
        server = self.server()
        caps = {s.name: s.cap for s in live.PLAN.sessions}
        plan = replace(live.PLAN, work_budget=caps["preflight"] + caps["legacy_schema"])
        code, _out, err = self.invoke("run", server, plan)
        self.assertEqual((code, json.loads(err)), (2, {"error": "run_budget_exhausted"}))
        manifest = self.manifest()
        refused = manifest["sessions"][-1]
        self.assertEqual((refused["status"], refused["requests"]), ("refused", 0))
        self.assertGreater(manifest["consumed_requests"] + refused["cap"], plan.work_budget)
        self.assertLessEqual(manifest["consumed_requests"], plan.work_budget)
        self.assertEqual(manifest["consumed_requests"], len(server.requests))  # The refused session never connected.
        self.assertEqual((manifest["state"], manifest["writes_started"]), ("stopped", True))
        self.assertGreater(sum(map(len, self.rows(server)[0].values())), 0)

        code, _out, err = self.invoke("cleanup", server, plan)
        self.assertEqual((code, err), (0, ""))
        manifest = self.manifest()
        self.assertEqual(manifest["state"], "cleaned")
        self.assertLessEqual(manifest["consumed_requests"], plan.total)
        self.assert_no_residue(server)

    def test_stream_loss_stops_without_further_sql_and_owner_cleanup_removes_residue(self):
        runs = []

        def fault(index, entry):
            if any(sql.startswith("INSERT INTO import_runs") for sql in entry["sql"]):
                runs.append(index)
                if len(runs) == 3:  # Legacy capture, owner a, then owner b's staging.
                    return {"baton": None}
            return None

        server = self.server(fault=fault)
        code, _out, err = self.invoke("run", server)
        self.assertEqual((code, json.loads(err)), (2, {"error": "remote_transaction_unknown"}))
        # Nothing after the lost stream: no rollback, close, retry or later session.
        self.assertEqual(len(server.requests), runs[-1] + 1)
        manifest = self.manifest()
        failed = manifest["sessions"][-1]
        self.assertEqual((failed["name"], failed["status"], failed["transaction_unknown"], failed["requests_known"]),
                         ("owner_b_commit_replay", "failed", True, True))
        self.assertEqual(manifest["state"], "stopped_uncertain")
        self.assertEqual(manifest["consumed_requests"], len(server.requests))
        server.fault = lambda *_args: None

        # Defect 2 (independent review): cleanup used to send DELETEs here.
        # It now refuses without connecting until reconcile proves the outcome,
        # and reconcile itself waits for the settle allowance.
        before, sent = dump(server.database), len(server.requests)
        for command, expected in (("cleanup", "reconciliation_required"), ("reconcile", "reconciliation_not_settled")):
            code, _out, err = self.invoke(command, server)
            self.assertEqual((code, json.loads(err)), (2, {"error": expected}))
        self.assertEqual((dump(server.database), len(server.requests)), (before, sent))

        expire_streams(server)
        with patch.object(live, "RECONCILE_SETTLE_SECONDS", 0):
            code, out, err = self.invoke("reconcile", server)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(read_only(server.requests[sent:]))
        manifest = self.manifest()
        proof = manifest["sessions"][-1]["result"]
        self.assertEqual((manifest["state"], manifest["reconciliation_required"]), ("reconciled", False))
        self.assertEqual((proof["ledger_rows"], proof["fts_objects"]), (8, 0))
        self.assertEqual(manifest["reconciled"]["digest"], proof["state_sha256"])
        code, _out, err = self.invoke("cleanup", server)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.manifest()["state"], "cleaned")
        self.assert_no_residue(server)
        self.assertEqual(self.manifest()["consumed_requests"], len(server.requests))

    def test_unprovable_or_moved_outcomes_fail_closed_without_cleanup_sql(self):
        # A lost stream inside the stepwise upgrade (0001a -> 0001g) must leave
        # an exact ledger prefix, which reconcile proves; anything else stops.
        first_upgrade_sql = next(live.statements(migration_files()[2][1])).strip()
        server = self.server(fault=lambda _i, entry: {"status": 500}
                             if entry["sql"] and entry["sql"][0].strip() == first_upgrade_sql else None)
        code, _out, err = self.invoke("run", server)
        self.assertEqual((code, json.loads(err)), (2, {"error": "remote_transaction_unknown"}))
        self.assertEqual(self.manifest()["state"], "stopped_uncertain")
        server.fault = lambda *_args: None
        expire_streams(server)
        later_table = sorted(name for kind, name in live._prefix_objects(3) - live._prefix_objects(2)
                             if kind == "table")[0]
        tampering = (
            ("reconciliation_isolation_lost",
             "INSERT INTO collections VALUES ('foreign','foreign-owner','x','k',NULL,'k','2025-01-01T00:00:00Z')",
             "DELETE FROM collections WHERE id='foreign'"),
            ("reconciliation_schema_mismatch",  # A later migration's object without its ledger row.
             f"CREATE TABLE {later_table} (x)", f"DROP TABLE {later_table}"),
        )
        with patch.object(live, "RECONCILE_SETTLE_SECONDS", 0):
            for expected, tamper, restore in tampering:
                with self.subTest(expected):
                    execute(server, tamper)
                    before, sent = dump(server.database), len(server.requests)
                    code, _out, err = self.invoke("reconcile", server)
                    self.assertEqual((code, json.loads(err)), (2, {"error": expected}))
                    self.assertEqual(self.manifest()["state"], "reconciliation_failed")
                    code, _out, err = self.invoke("cleanup", server)
                    self.assertEqual((code, json.loads(err)), (2, {"error": "reconciliation_required"}))
                    self.assertTrue(read_only(server.requests[sent:]))
                    self.assertEqual(dump(server.database), before)
                    execute(server, restore)

            code, _out, err = self.invoke("reconcile", server)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(self.manifest()["sessions"][-1]["result"]["ledger_rows"], 2)
            # A late write after the proof: cleanup re-reads before any DELETE.
            owner = live.scratch(RUN_ID)["owners"][0]
            execute(server, f"INSERT INTO collections VALUES ('late','{owner}','x','late',NULL,'late','2025-01-01T00:00:00Z')")
            before, sent = dump(server.database), len(server.requests)
            code, _out, err = self.invoke("cleanup", server)
            self.assertEqual((code, json.loads(err)), (2, {"error": "reconciliation_stale"}))
            self.assertTrue(read_only(server.requests[sent:]))
            self.assertEqual(dump(server.database), before)
            manifest = self.manifest()
            self.assertEqual((manifest["state"], manifest["reconciliation_required"]), ("cleanup_uncertain", True))

            self.assertEqual(self.invoke("reconcile", server)[0], 0)
        code, _out, err = self.invoke("cleanup", server)
        self.assertEqual((code, err), (0, ""))
        self.assert_no_residue(server)
        self.assertEqual(self.manifest()["consumed_requests"], len(server.requests))

    def test_interrupted_write_is_reconciled_and_partial_schema_is_never_reset(self):
        def interrupted(repository, ctx):
            result = live._legacy_schema(repository, ctx)
            if repository.path is None:  # Remote only; the local reference has a path.
                raise KeyboardInterrupt  # The owner presses Ctrl+C after the legacy commit.
            return result

        server = self.server()
        work = tuple((n, interrupted if n == "legacy_schema" else s, c) for n, s, c in live.WORK)
        with patch.object(live, "WORK", work), self.assertRaises(KeyboardInterrupt):
            self.invoke("run", server)
        manifest = self.manifest()
        self.assertEqual((manifest["state"], manifest["sessions"][-1]["status"]), ("stopped_uncertain", "started"))
        sent = len(server.requests)
        for command, expected in (("cleanup", "reconciliation_required"), ("reconcile", "reconciliation_not_settled")):
            code, _out, err = self.invoke(command, server)
            self.assertEqual((code, json.loads(err)), (2, {"error": expected}))
        self.assertEqual(len(server.requests), sent)

        # The interrupted session could have kept writing until its own deadline.
        import time as real_time
        later = type("Clock", (), {"time": staticmethod(lambda: real_time.time() + 2000),
                                   "monotonic": staticmethod(real_time.monotonic)})
        with patch.object(live, "time", later):
            code, _out, err = self.invoke("reconcile", server)
        self.assertEqual((code, err), (0, ""))
        manifest = self.manifest()
        legacy = next(s for s in manifest["sessions"] if s["name"] == "legacy_schema")
        self.assertEqual((legacy["status"], legacy["requests"], legacy["requests_known"]),
                         ("interrupted", legacy["cap"], False))
        self.assertEqual({k: manifest["sessions"][-1]["result"][k] for k in ("ledger_rows", "run_statuses")},
                         {"ledger_rows": 2, "run_statuses": {"staged": 1}})
        self.assertEqual(self.invoke("cleanup", server)[0], 0)
        self.assert_no_residue(server)

        # The partly migrated schema stays; a new run refuses instead of resetting it.
        connection = sqlite3.connect(server.database)
        self.addCleanup(connection.close)
        self.assertEqual(connection.execute("SELECT count(*) FROM schema_migrations").fetchone()[0], 2)
        self.settings = valid_settings(CHITRAGUPTA_PHASE1B_RUN_ID="00000000-0000-4000-8000-000000000002")
        self.manifests = self.root / "second"
        before = dump(server.database)
        code, _out, err = self.invoke("run", server)
        self.assertEqual((code, json.loads(err)), (2, {"error": "target_not_isolated"}))
        self.assertEqual(dump(server.database), before)

    def test_manifest_must_stay_private_and_its_spending_must_reconcile(self):
        server = self.server()
        caps = {s.name: s.cap for s in live.PLAN.sessions}
        plan = replace(live.PLAN, work_budget=caps["preflight"] + caps["legacy_schema"])
        self.assertEqual(self.invoke("run", server, plan)[0], 2)  # A certain stop after writes began.
        path = live.manifest_path(self.manifests, RUN_ID)
        original = self.manifest()
        sent = len(server.requests)

        live._write_json(path, {**original, "consumed_requests": 0})  # Private, but under-reports spending.
        for command in ("cleanup", "reconcile"):
            code, _out, err = self.invoke(command, server, plan)
            self.assertEqual((code, json.loads(err)), (2, {"error": "manifest_invalid"}))

        path.unlink()  # Recreated with inherited (Windows) or umask (POSIX) permissions.
        path.write_text(json.dumps(original), encoding="utf-8")
        if live.os.name != "nt":
            path.chmod(0o644)
        for command in ("cleanup", "reconcile"):
            code, _out, err = self.invoke(command, server, plan)
            self.assertEqual((code, json.loads(err)), (2, {"error": "manifest_not_private"}))
        self.assertEqual(len(server.requests), sent)

        path.unlink()
        live._write_json(path, original)
        self.assertEqual(self.invoke("cleanup", server, plan)[0], 0)
        self.assert_no_residue(server)

    def test_altered_migration_chain_is_refused_before_any_remote_operation(self):
        # Defect 1 (independent review): only the count and last name were
        # checked, so a locally edited migration was applied permanently.
        server = self.server()
        with patch("chitragupta.storage.migration_files", altered_chain), \
                patch.object(live, "migration_files", altered_chain), \
                patch("socket.create_connection", side_effect=AssertionError("socket opened")):
            for command in ("run", "reconcile", "cleanup"):
                code, _out, err = self.invoke(command, server)
                self.assertEqual((code, json.loads(err)), (2, {"error": "migration_chain_unexpected"}))
        self.assertFalse(self.manifests.exists())

        # An edit after preflight is caught before the next session connects.
        original = live._preflight
        edits = (patch("chitragupta.storage.migration_files", altered_chain),
                 patch.object(live, "migration_files", altered_chain))

        def preflight_then_edit(repository, ctx):
            result = original(repository, ctx)
            for edit in edits:
                edit.start()
                self.addCleanup(edit.stop)
            return result

        with patch.object(live, "_preflight", preflight_then_edit):
            code, _out, err = self.invoke("run", server)
        self.assertEqual((code, json.loads(err)), (2, {"error": "migration_chain_unexpected"}))
        manifest = self.manifest()
        self.assertEqual((manifest["sessions"][-1]["status"], manifest["writes_started"]), ("refused", False))
        self.assertTrue(read_only(server.requests))

    def test_cleanup_erases_only_manifest_owners_and_aborts_on_unlisted_scratch_objects(self):
        tag = live.scratch(RUN_ID)["fts_objects"][0]
        # The server rejects the first FTS insert (a certain, statement-level
        # stop) after the FTS table exists, so cleanup must drop it too.
        def rejected(_index, entry):
            if any(sql.startswith(f'INSERT INTO "{tag}"') for sql in entry["sql"]):
                return {"raw_body": json.dumps({"baton": entry["baton"], "base_url": None, "results": [
                    {"type": "error", "error": {"message": "invented", "code": "SQLITE_ERROR"}}]}).encode()}
            return None

        server = self.server(fault=rejected)
        code, _out, err = self.invoke("run", server)
        self.assertEqual((code, json.loads(err)), (2, {"error": "remote_operation_failed"}))
        self.assertEqual((self.manifest()["state"], self.manifest()["reconciliation_required"]), ("stopped", False))
        self.assertEqual(self.rows(server)[1], 6)  # The FTS table and its five shadow tables.
        server.fault = lambda *_args: None
        with self.remote(server) as remote:
            remote.commit_export(read_export(self.export(envelope(record(), record(2, text="")))), owner_id=FOREIGN)
        foreign = self.rows(server, f"owner_id='{FOREIGN}'")[0]
        self.assertGreater(sum(map(len, foreign.values())), 0)

        connection = sqlite3.connect(server.database)
        connection.execute(f'CREATE TABLE "{tag[:-len("_fts")]}_unlisted" (x)')
        connection.commit()
        connection.close()
        before, sent = dump(server.database), len(server.requests)
        code, _out, err = self.invoke("cleanup", server)
        self.assertEqual((code, json.loads(err)), (2, {"error": "cleanup_scope_unexpected"}))
        self.assertEqual(dump(server.database), before)
        self.assertTrue(read_only(server.requests[sent:]))  # No DELETE or DROP was sent.
        self.assertEqual(self.manifest()["state"], "cleanup_failed")

        connection = sqlite3.connect(server.database)
        connection.execute(f'DROP TABLE "{tag[:-len("_fts")]}_unlisted"')
        connection.commit()
        connection.close()
        code, _out, err = self.invoke("cleanup", server)
        self.assertEqual((code, err), (0, ""))
        self.assert_no_residue(server)
        self.assertEqual(self.rows(server, f"owner_id='{FOREIGN}'")[0], foreign)
        cleaned = [(s["name"], s["requests"]) for s in self.manifest()["sessions"][-2:]]
        self.assertEqual([name for name, _count in cleaned], ["cleanup", "residue"])
        print(f"\n[phase1b-live] cleanup with FTS objects present: {cleaned}")

    def test_fingerprint_mismatch_and_run_id_reuse_refuse_before_any_socket(self):
        server = self.server()
        with patch("chitragupta.phase1b_live.load_config", side_effect=AssertionError("environment read")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(live.main(["plan"]), 0)  # Reads no environment.
        self.assertEqual(json.loads(out.getvalue()), live.PLAN.to_dict())

        real = self.fingerprint
        with patch("socket.create_connection", side_effect=AssertionError("socket opened")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(live.main(["fingerprint"], environ=self.settings), 0)
            self.assertEqual(json.loads(out.getvalue()), {"target_fingerprint": real})
            self.fingerprint = "0" * 64
            for command in ("run", "cleanup"):
                code, _out, err = self.invoke(command, server)
                self.assertEqual((code, json.loads(err)), (2, {"error": "fingerprint_mismatch"}))
            self.assertFalse(self.manifests.exists())
        self.fingerprint = real

        connection = sqlite3.connect(server.database)  # A cheap first run: refused at preflight.
        connection.execute("CREATE TABLE unrelated_notes (body TEXT)")
        connection.commit()
        connection.close()
        self.assertEqual(self.invoke("run", server)[0], 2)
        manifest_text, sent = live.manifest_path(self.manifests, RUN_ID).read_text(), len(server.requests)
        with patch("socket.create_connection", side_effect=AssertionError("socket opened")):
            code, _out, err = self.invoke("run", server)
        self.assertEqual((code, json.loads(err)), (2, {"error": "run_id_reused"}))
        self.assertEqual((live.manifest_path(self.manifests, RUN_ID).read_text(), len(server.requests)),
                         (manifest_text, sent))

    def test_injected_transports_are_refused_for_real_hosts(self):
        server = self.server()
        self.settings = valid_settings(CHITRAGUPTA_TURSO_DATABASE_URL="libsql://synthetic-dev.example.test",
                                       CHITRAGUPTA_TURSO_EXPECTED_HOST="synthetic-dev.example.test")
        self.fingerprint = Phase1BConfig.from_mapping(self.settings).target_fingerprint
        with patch("socket.create_connection", side_effect=AssertionError("socket opened")):
            for command in ("run", "cleanup"):
                code, _out, err = self.invoke(command, server)
                self.assertEqual((code, json.loads(err)), (2, {"error": "remote_test_double_refused"}))
        self.assertFalse(self.manifests.exists())
        self.assertEqual(server.requests, [])


class GuardProbeTests(OfflineCase):
    def test_each_guard_probe_is_refused_by_its_intended_guard(self):
        # Over the transport a refusal is indistinguishable from any statement
        # error, so prove locally that each probe reaches its named guard.
        names = live.scratch(RUN_ID)
        envelopes = live.synthetic_envelopes(self.root)
        owner, key = names["owners"][0], names["collection_keys"][0]
        with Repository(self.root / "probe" / "local.sqlite3") as repository:
            repository.migrate()
            repository.commit_export(envelopes["source"], owner_id=owner, collection=key, allow_partial=True)
            repository.commit_export(envelopes["later"], owner_id=owner, collection=key)
            for name, sql, parameters, guard in live.guard_probes(names):
                with self.subTest(name), self.assertRaisesRegex(sqlite3.IntegrityError, f"^{guard}$"):
                    with repository.transaction():
                        repository.connection.execute(sql, parameters)
        self.assertEqual(migration_files()[-1][0], live.LAST_MIGRATION)


if __name__ == "__main__":
    import unittest
    unittest.main()
