import hashlib
import importlib.util
import sqlite3
import traceback
import unittest
from unittest.mock import Mock, patch

from chitragupta.contracts import SafeError
from chitragupta.ingestion import read_export
from chitragupta.libsql_compat import (
    LibsqlConnectionAdapter,
    LibsqlRepository,
    Phase1BConfig,
    open_libsql_repository,
)
from chitragupta.storage import migration_files
from tests.helpers import OfflineCase, envelope, record


def valid_settings(**changes):
    settings = {
        "CHITRAGUPTA_DB_ENV": "dev",
        "CHITRAGUPTA_TURSO_DATABASE_NAME": "chitragupta-dev",
        "CHITRAGUPTA_TURSO_ENGINE": "libsql",
        "CHITRAGUPTA_TURSO_DATABASE_URL": "libsql://synthetic-dev.example.invalid",
        "CHITRAGUPTA_TURSO_EXPECTED_HOST": "synthetic-dev.example.invalid",
        "CHITRAGUPTA_TURSO_AUTH_TOKEN": "synthetic-token-never-sent",
        "CHITRAGUPTA_PHASE1B_ALLOW_REMOTE": "YES_PHASE1B_DEV_ONLY",
        "CHITRAGUPTA_PHASE1B_RUN_ID": "00000000-0000-4000-8000-000000000001",
        "CHITRAGUPTA_PHASE1B_MAX_SECONDS": "900",
        "CHITRAGUPTA_PHASE1B_MAX_REQUESTS": "200",
    }
    settings.update(changes)
    return settings


def sqlite_connector(calls):
    def connect(url, *, auth_token):
        calls.append((url, auth_token))
        connection = sqlite3.connect(":memory:", isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection
    return connect


class ConfigurationTests(OfflineCase):
    def test_valid_configuration_is_redacted_and_fingerprinted(self):
        config = Phase1BConfig.from_mapping(valid_settings())
        displayed = repr(config)
        self.assertNotIn(config.database_url, displayed)
        self.assertNotIn(config.expected_host, displayed)
        self.assertNotIn(config.auth_token, displayed)
        self.assertEqual(len(config.target_fingerprint), 64)

    def test_direct_configuration_cannot_bypass_fail_closed_validation(self):
        values = valid_settings(
            CHITRAGUPTA_TURSO_DATABASE_URL="libsql://personal.example.invalid",
            CHITRAGUPTA_TURSO_EXPECTED_HOST="personal.example.invalid",
        )
        with self.assertRaisesRegex(SafeError, "invalid_remote_target"):
            Phase1BConfig(
                environment=values["CHITRAGUPTA_DB_ENV"],
                database_name=values["CHITRAGUPTA_TURSO_DATABASE_NAME"],
                engine=values["CHITRAGUPTA_TURSO_ENGINE"],
                remote_opt_in=values["CHITRAGUPTA_PHASE1B_ALLOW_REMOTE"],
                database_url=values["CHITRAGUPTA_TURSO_DATABASE_URL"],
                expected_host=values["CHITRAGUPTA_TURSO_EXPECTED_HOST"],
                auth_token=values["CHITRAGUPTA_TURSO_AUTH_TOKEN"],
                run_id=values["CHITRAGUPTA_PHASE1B_RUN_ID"],
                max_seconds=900,
                max_requests=200,
            )

    def test_invalid_targets_refuse_before_dependency_or_connection(self):
        cases = (
            {"CHITRAGUPTA_PHASE1B_ALLOW_REMOTE": ""},
            {"CHITRAGUPTA_DB_ENV": "production"},
            {"CHITRAGUPTA_TURSO_DATABASE_NAME": "chitragupta-personal"},
            {"CHITRAGUPTA_TURSO_ENGINE": "turso"},
            {"CHITRAGUPTA_TURSO_DATABASE_URL": "https://synthetic-dev.example.invalid"},
            {"CHITRAGUPTA_TURSO_DATABASE_URL": "libsql://synthetic-dev.example.invalid/path"},
            {"CHITRAGUPTA_TURSO_DATABASE_URL": "libsql://user@synthetic-dev.example.invalid"},
            {"CHITRAGUPTA_TURSO_DATABASE_URL": "libsql://different.example.invalid"},
            {"CHITRAGUPTA_TURSO_DATABASE_URL": "libsql://synthetic-dev.example.invalid\n"},
            {"CHITRAGUPTA_TURSO_DATABASE_URL": "libsql://personal.example.invalid",
             "CHITRAGUPTA_TURSO_EXPECTED_HOST": "personal.example.invalid"},
            {"CHITRAGUPTA_TURSO_EXPECTED_HOST": "*.example.invalid"},
            {"CHITRAGUPTA_TURSO_AUTH_TOKEN": ""},
            {"CHITRAGUPTA_PHASE1B_RUN_ID": "not-a-uuid"},
            {"CHITRAGUPTA_PHASE1B_MAX_SECONDS": "0"},
            {"CHITRAGUPTA_PHASE1B_MAX_SECONDS": "901"},
            {"CHITRAGUPTA_PHASE1B_MAX_REQUESTS": "201"},
        )
        for changes in cases:
            connector = Mock(side_effect=AssertionError("connector must not run"))
            with self.subTest(changes=tuple(changes)), self.assertRaises(SafeError):
                LibsqlRepository.from_mapping(valid_settings(**changes), connector=connector)
            connector.assert_not_called()

    def test_default_transport_resolves_only_the_exact_host_and_never_loads_native_client(self):
        # The unsafe native libsql remote path must never be used; the bounded
        # Hrana transport may only look up the approved host on port 443.
        settings = valid_settings(CHITRAGUPTA_TURSO_DATABASE_URL="libsql://synthetic-dev.example.test",
                                  CHITRAGUPTA_TURSO_EXPECTED_HOST="synthetic-dev.example.test")
        lookups = []

        def resolve(host, port, *args, **kwargs):
            lookups.append((host, port))
            raise OSError("synthetic resolution failure")

        native = Mock()
        native.connect.side_effect = AssertionError("native libsql must not be used")
        with patch("socket.getaddrinfo", side_effect=resolve), \
                patch.dict("sys.modules", {"libsql": native}), \
                self.assertRaisesRegex(SafeError, "^remote_transport_failed$") as caught:
            LibsqlRepository.from_mapping(settings)
        self.assertEqual(lookups, [("synthetic-dev.example.test", 443)])
        native.connect.assert_not_called()
        message = "".join(traceback.format_exception(caught.exception))
        self.assertNotIn(settings["CHITRAGUPTA_TURSO_AUTH_TOKEN"], message)

        with self.assertRaisesRegex(SafeError, "^remote_test_double_refused$"):
            LibsqlRepository.from_mapping(settings, connector=Mock(side_effect=AssertionError))

    def test_connector_failure_redacts_target_and_token(self):
        settings = valid_settings()

        def fail(url, *, auth_token):
            raise SafeError(f"failed {url} with {auth_token}")

        with self.assertRaisesRegex(SafeError, "libsql_connection_failed") as caught:
            LibsqlRepository.from_mapping(
                settings, connector=fail
            )
        message = str(caught.exception)
        self.assertNotIn(settings["CHITRAGUPTA_TURSO_DATABASE_URL"], message)
        self.assertNotIn(settings["CHITRAGUPTA_TURSO_AUTH_TOKEN"], message)


class AdapterTests(OfflineCase):
    def test_unknown_commit_is_terminal_even_when_server_committed(self):
        raw = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(raw.close)
        raw.execute("CREATE TABLE probe(value INTEGER)")
        calls = []

        class LostAcknowledgement:
            def execute(self, sql, parameters=()):
                calls.append(sql)
                result = raw.execute(sql, parameters)
                if sql == "COMMIT":
                    raise RuntimeError("synthetic lost acknowledgement")
                return result

            def close(self):
                raw.close()

        repository = LibsqlRepository.from_mapping(
            valid_settings(), connector=lambda *a, **k: LostAcknowledgement(),
            
        )
        stale_result = repository.connection.execute("SELECT 1")
        with self.assertRaisesRegex(SafeError, "^remote_commit_unknown$"):
            with repository.transaction():
                repository.connection.execute("INSERT INTO probe VALUES (1)")
        self.assertEqual(raw.execute("SELECT count(*) FROM probe").fetchone()[0], 1)
        before = list(calls)
        for sql in ("INSERT INTO probe VALUES (2)", "BEGIN IMMEDIATE", "SELECT 1", "ROLLBACK"):
            with self.subTest(sql=sql), self.assertRaisesRegex(SafeError, "^remote_commit_unknown$"):
                repository.connection.execute(sql)
        self.assertEqual(calls, before)
        self.assertTrue(repository.connection.commit_unknown)
        with self.assertRaisesRegex(SafeError, "^remote_commit_unknown$"):
            stale_result.fetchone()

    def test_budget_reserves_termination_and_rollback_failure_is_terminal(self):
        for budget, fail_rollback in ((4, False), (5, False), (5, True)):
            with self.subTest(budget=budget, fail_rollback=fail_rollback):
                raw = sqlite3.connect(":memory:", isolation_level=None)
                self.addCleanup(raw.close)
                raw.execute("CREATE TABLE probe(value INTEGER)")
                calls = []

                class Connection:
                    def execute(self, sql, parameters=()):
                        calls.append(sql)
                        if fail_rollback and sql == "ROLLBACK":
                            raise RuntimeError("synthetic rollback failure")
                        return raw.execute(sql, parameters)

                    def close(self):
                        raw.close()

                repository = LibsqlRepository.from_mapping(
                    valid_settings(CHITRAGUPTA_PHASE1B_MAX_REQUESTS=str(budget)),
                    connector=lambda *a, **k: Connection(),
                )
                def work():
                    with repository.transaction():
                        repository.connection.execute("INSERT INTO probe VALUES (1)")
                        if fail_rollback:
                            raise ValueError("synthetic body failure")
                if fail_rollback:
                    with self.assertRaisesRegex(SafeError, "^remote_rollback_unknown$"):
                        work()
                    before = list(calls)
                    with self.assertRaisesRegex(SafeError, "^remote_rollback_unknown$"):
                        repository.connection.execute("INSERT INTO probe VALUES (2)")
                    self.assertEqual(calls, before)
                    self.assertTrue(repository.connection.transaction_unknown)
                    raw.rollback()  # Dispose of the known in-memory fixture only.
                elif budget == 4:
                    with self.assertRaisesRegex(SafeError, "^remote_request_limit$"):
                        work()
                    self.assertFalse(raw.in_transaction)
                    self.assertEqual(raw.execute("SELECT count(*) FROM probe").fetchone()[0], 0)
                    self.assertEqual(calls[-1], "ROLLBACK")
                else:
                    work()
                    self.assertFalse(raw.in_transaction)
                    self.assertEqual(raw.execute("SELECT count(*) FROM probe").fetchone()[0], 1)
                    self.assertEqual(calls[-1], "COMMIT")
                self.assertLessEqual(len(calls), budget)

    def test_all_result_boundaries_redact_client_failures(self):
        marker = "invented-secret-result-sentinel"
        config = Phase1BConfig.from_mapping(valid_settings())
        for boundary in ("description", "rowcount", "fetchone", "fetchall", "iteration", "next", "conversion"):
            with self.subTest(boundary=boundary):
                class BadRow:
                    def __iter__(self):
                        raise SafeError(marker)

                class Cursor:
                    @property
                    def description(self):
                        if boundary == "description":
                            raise SafeError(marker)
                        return (("value",),)

                    @property
                    def rowcount(self):
                        raise SafeError(marker)

                    def fetchone(self):
                        if boundary == "conversion":
                            return BadRow()
                        raise SafeError(marker)

                    def fetchall(self):
                        raise SafeError(marker)

                    def __iter__(self):
                        if boundary == "next":
                            return self
                        raise SafeError(marker)

                    def __next__(self):
                        raise SafeError(marker)

                connection = Mock()
                connection.execute.return_value = Cursor()
                adapter = LibsqlConnectionAdapter(connection, config, clock=lambda: 0.0)
                with self.assertRaisesRegex(SafeError, "^remote_result_failed$") as caught:
                    result = adapter.execute("SELECT 1")
                    if boundary == "rowcount":
                        result.rowcount
                    elif boundary == "fetchall":
                        result.fetchall()
                    elif boundary in {"iteration", "next"}:
                        list(result)
                    else:
                        result.fetchone()
                self.assertNotIn(marker, "".join(traceback.format_exception(caught.exception)))

    def test_client_lifecycle_redaction_preserves_uncertain_commit_on_close(self):
        marker = "invented-secret-client-sentinel"
        for boundary in ("connect", "execute", "fetch", "close", "commit-and-close"):
            with self.subTest(boundary=boundary):
                raw = sqlite3.connect(":memory:", isolation_level=None)
                self.addCleanup(raw.close)

                class Connection:
                    def execute(self, sql, parameters=()):
                        if boundary == "execute" or (boundary == "commit-and-close" and sql == "COMMIT"):
                            raise SafeError(marker)
                        if boundary == "fetch":
                            cursor = Mock(description=(("foreign_keys",),))
                            cursor.fetchone.side_effect = SafeError(marker)
                            return cursor
                        return raw.execute(sql, parameters)

                    def close(self):
                        if boundary in {"close", "commit-and-close"}:
                            raise SafeError(marker)
                        raw.close()

                def connect(*_args, **_kwargs):
                    if boundary == "connect":
                        raise SafeError(marker)
                    return Connection()

                code = {"connect": "libsql_connection_failed", "execute": "remote_operation_failed",
                        "fetch": "remote_result_failed", "close": "remote_close_failed",
                        "commit-and-close": "remote_commit_unknown"}[boundary]
                with self.assertRaisesRegex(SafeError, "^" + code + "$") as caught:
                    with open_libsql_repository(valid_settings(), connector=connect) as repository:
                        if boundary == "commit-and-close":
                            with repository.transaction():
                                repository.connection.execute("CREATE TABLE probe(value INTEGER)")
                self.assertNotIn(marker, "".join(traceback.format_exception(caught.exception)))

    def test_test_doubles_stay_offline_and_late_results_never_succeed(self):
        connector = Mock(side_effect=sqlite_connector([]))
        with self.subTest(boundary="injected-connector-cannot-enable-real-target"):
            with self.assertRaisesRegex(SafeError, "^remote_test_double_refused$"):
                LibsqlRepository.from_mapping(valid_settings(
                    CHITRAGUPTA_TURSO_DATABASE_URL="libsql://synthetic-dev.example.test",
                    CHITRAGUPTA_TURSO_EXPECTED_HOST="synthetic-dev.example.test",
                ), connector=connector)
            connector.assert_not_called()

        for boundary in ("connect", "execute", "fetch"):
            with self.subTest(boundary=boundary):
                ticks = [0.0]
                raw = sqlite3.connect(":memory:", isolation_level=None)
                self.addCleanup(raw.close)

                class Cursor:
                    description = (("value",),)
                    def fetchone(self):
                        ticks[0] = 10.0
                        return (1,)

                class Connection:
                    def execute(self, *args):
                        if boundary == "execute":
                            ticks[0] = 10.0
                        return Cursor() if boundary == "fetch" else raw.execute(*args)
                    def close(self):
                        raw.close()

                config = Phase1BConfig.from_mapping(valid_settings(CHITRAGUPTA_PHASE1B_MAX_SECONDS="1"))
                with self.assertRaisesRegex(SafeError, "^remote_time_limit$"):
                    if boundary == "connect":
                        def late_connect(*a, **k):
                            ticks[0] = 10.0
                            return Connection()
                        LibsqlRepository(config, connector=late_connect,
                                         clock=lambda: ticks[0])
                    else:
                        adapter = LibsqlConnectionAdapter(Connection(), config, clock=lambda: ticks[0])
                        adapter.execute("SELECT 1").fetchone()

        # A deadline cannot be extended to send cleanup SQL. Unproved rollback
        # becomes terminal, rather than claiming that an open transaction ended.
        ticks = [0.0]
        raw = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(raw.close)
        repository = LibsqlRepository.from_mapping(
            valid_settings(CHITRAGUPTA_PHASE1B_MAX_SECONDS="1"),
            connector=lambda *a, **k: raw,
            clock=lambda: ticks[0],
        )
        with self.assertRaisesRegex(SafeError, "^remote_transaction_unknown$"):
            with repository.transaction():
                repository.connection.execute("CREATE TABLE probe(value INTEGER)")
                ticks[0] = 1.0
        self.assertTrue(raw.in_transaction)
        self.assertTrue(repository.connection.transaction_unknown)
        count = repository.connection.request_count
        with self.assertRaisesRegex(SafeError, "^remote_transaction_unknown$"):
            repository.connection.execute("ROLLBACK")
        self.assertEqual(repository.connection.request_count, count)
        raw.rollback()  # Explicit disposal of this in-memory test fixture.

    def test_offline_repository_runs_migrations_commit_and_replay(self):
        calls = []
        with LibsqlRepository.from_mapping(
            valid_settings(),
            connector=sqlite_connector(calls),
        ) as repository:
            repository.migrate()
            source = read_export(self.export(envelope(record(), record(2, text=""))))
            first = repository.commit_export(source, owner_id="phase1b:00000000-0000-4000-8000-000000000001")
            second = repository.commit_export(source, owner_id="phase1b:00000000-0000-4000-8000-000000000001")
            versions = [row[0] for row in repository.connection.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()]
        self.assertEqual(first.status, "completed")
        self.assertEqual(second.status, "replayed")
        self.assertEqual(versions, [
            "0001_import_foundation",
            "0001a_observation_integrity",
            "0001b_capture_sealing",
            "0001c_run_status_transitions",
            "0001d_run_completion_evidence",
            "0001e_current_selection_binding",
            "0001f_insert_delete_guards",
            "0001g_current_revision_required",
        ])
        self.assertEqual(calls, [(
            "libsql://synthetic-dev.example.invalid", "synthetic-token-never-sent"
        )])

    @unittest.skipUnless(importlib.util.find_spec("libsql"), "libsql client not installed")
    def test_native_in_memory_client_runs_migrations_commit_and_replay(self):
        # The installed native cursor has no __iter__; migration-ledger reads
        # must use its supported fetch API. Literal :memory:, no URL or token.
        import libsql

        def connect(_url, *, auth_token):
            return libsql.connect(":memory:", isolation_level=None)

        owner = "phase1b:00000000-0000-4000-8000-000000000001"
        with LibsqlRepository.from_mapping(
            valid_settings(), connector=connect,
        ) as repository:
            repository.migrate()
            repository.migrate()
            repository.verify()
            source = read_export(self.export(envelope(record(), record(2, text=""))))
            first = repository.commit_export(source, owner_id=owner)
            second = repository.commit_export(source, owner_id=owner)
            ledger = dict(repository.connection.execute(
                "SELECT version, checksum FROM schema_migrations"
            ))
        self.assertEqual((first.status, second.status), ("completed", "replayed"))
        self.assertEqual(ledger, {
            name: hashlib.sha256(sql.encode()).hexdigest() for name, sql in migration_files()
        })

    def test_request_and_time_bounds_refuse_before_underlying_execute(self):
        config = Phase1BConfig.from_mapping(valid_settings(
            CHITRAGUPTA_PHASE1B_MAX_REQUESTS="1",
            CHITRAGUPTA_PHASE1B_MAX_SECONDS="1",
        ))
        connection = Mock()
        connection.execute.return_value = sqlite3.connect(":memory:").execute("SELECT 1")
        adapter = LibsqlConnectionAdapter(connection, config, clock=lambda: 0.0)
        adapter.execute("SELECT 1")
        with self.assertRaisesRegex(SafeError, "remote_request_limit"):
            adapter.execute("SELECT 2")
        self.assertEqual(connection.execute.call_count, 1)

        times = iter((0.0, 2.0))
        timed = LibsqlConnectionAdapter(connection, config, clock=lambda: next(times))
        with self.assertRaisesRegex(SafeError, "remote_time_limit"):
            timed.execute("SELECT 1")
        self.assertEqual(connection.execute.call_count, 1)

    def test_body_failure_rolls_back_but_unknown_commit_never_retries(self):
        calls = []

        class Connection:
            def execute(self, statement, parameters=()):
                calls.append(statement)
                if statement == "COMMIT":
                    raise RuntimeError("synthetic secret must be redacted")
                return sqlite3.connect(":memory:").execute("SELECT 1")

            def close(self):
                pass

        config = Phase1BConfig.from_mapping(valid_settings())
        adapter = LibsqlConnectionAdapter(Connection(), config, clock=lambda: 0.0)
        adapter.execute("BEGIN IMMEDIATE")
        with self.assertRaisesRegex(SafeError, "remote_commit_unknown") as caught:
            adapter.execute("COMMIT")
        self.assertEqual(str(caught.exception), "remote_commit_unknown")
        self.assertTrue(adapter.commit_unknown)
        self.assertFalse(adapter.in_transaction)
        self.assertEqual(calls, ["BEGIN IMMEDIATE", "COMMIT"])

        rollback_calls = []

        class RollbackConnection:
            def execute(self, statement, parameters=()):
                rollback_calls.append(statement)
                if statement == "SELECT failure":
                    raise RuntimeError("private diagnostic")
                return sqlite3.connect(":memory:").execute("SELECT 1")

            def close(self):
                pass

        adapter = LibsqlConnectionAdapter(RollbackConnection(), config, clock=lambda: 0.0)
        adapter.execute("BEGIN IMMEDIATE")
        with self.assertRaisesRegex(SafeError, "remote_operation_failed"):
            try:
                adapter.execute("SELECT failure")
            except SafeError:
                if adapter.in_transaction:
                    adapter.execute("ROLLBACK")
                raise
        self.assertEqual(rollback_calls, ["BEGIN IMMEDIATE", "SELECT failure", "ROLLBACK"])


if __name__ == "__main__":
    unittest.main()
