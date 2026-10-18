"""Bounded Hrana-over-HTTP transport against synthetic loopback servers.

Sockets may connect only to 127.0.0.1. Servers use a throwaway test CA and
real sqlite3 connections per stream, so results are compared with a native
local Repository run. All data, hosts and tokens are invented.
"""
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import ssl
import tempfile
import threading
import time
import traceback
import unittest
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta.hrana_http import (
    MAX_REQUEST_BYTES,
    MAX_RESPONSE_BYTES,
    HranaHttpConnection,
    HranaTransportError,
)
from chitragupta.ingestion import read_export
from chitragupta.libsql_compat import LibsqlRepository, Phase1BConfig
from chitragupta.storage import Repository
from tests.hrana_server import HOST, HranaTestServer, client_context
from tests.helpers import envelope, record
from tests.test_libsql_compat import valid_settings

TOKEN = "synthetic-token-never-sent"
OWNERS = ("phase1b:00000000-0000-4000-8000-000000000001", "phase1b:00000000-0000-4000-8000-000000000002")
MARKER = "invented-server-diagnostic-sentinel"
UUID_HEX = re.compile(r"\b[0-9a-f]{32}\b")
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z")


def logical_dump(path):
    """Schema plus every row, with random ids/timestamps mapped stably."""
    connection = sqlite3.connect(path)
    ids = {}

    def normalize(value):
        if isinstance(value, str):
            value = STAMP.sub("<ts>", value)
            value = UUID_HEX.sub(lambda m: ids.setdefault(m.group(0), f"<id{len(ids)}>"), value)
        return value

    try:
        schema = sorted(connection.execute(
            "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall())
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        data = {table: [tuple(normalize(v) for v in row)
                        for row in connection.execute(f'SELECT * FROM "{table}" ORDER BY rowid')]
                for table in tables}
    finally:
        connection.close()
    return schema, data


def exception_chain_text(error):
    """Everything reachable from an exception, even suppressed contexts."""
    parts, seen = [], set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        parts += [repr(error), repr(getattr(error, "__dict__", {}))]
        error = error.__cause__ or error.__context__
    return "".join(parts)


class LoopbackCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        if os.name == "nt":
            from chitragupta.windows_security import protect_private_path
            protect_private_path(self.root)
        real_connect, real_lookup = socket.socket.connect, socket.getaddrinfo

        def connect(sock, address):
            if address[0] != "127.0.0.1":
                raise AssertionError("Only loopback connections are allowed")
            return real_connect(sock, address)

        def lookup(host, *args, **kwargs):
            if host != "127.0.0.1":
                raise AssertionError("Only loopback lookups are allowed")
            return real_lookup(host, *args, **kwargs)

        for patched in (patch.object(socket.socket, "connect", connect), patch("socket.getaddrinfo", lookup)):
            patched.start()
            self.addCleanup(patched.stop)

    def export(self, payload, name="synthetic.json"):
        path = self.root / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def server(self, name="remote.db", **options):
        server = HranaTestServer(self.root / name, **options)
        self.addCleanup(server.stop)
        return server

    def config(self, **changes):
        return Phase1BConfig.from_mapping(valid_settings(**changes))

    def transport(self, server, config=None, context=None):
        return HranaHttpConnection(config or self.config(), _address=server.address,
                                   _ssl_context=context or client_context())

    def remote(self, server, **changes):
        config = self.config(**changes)
        return LibsqlRepository(config, connector=lambda *_a, **_k: self.transport(server, config))


class HranaTransportTests(LoopbackCase):
    def test_repository_contract_matches_native_local_sqlite(self):
        server = self.server()
        source = read_export(self.export(envelope(record(), record(2, text=""), record(3, enriched=True))))
        later = read_export(self.export(envelope(record(), record(4)), name="later.json"))

        # Each step is one session, as a bounded live run would be split.
        steps = (
            lambda r: [r.migrate(), r.migrate(), r.verify()],
            lambda r: [r.commit_export(source, owner_id=OWNERS[0]).to_dict(),
                       r.commit_export(source, owner_id=OWNERS[0]).to_dict()],
            lambda r: [r.commit_export(source, owner_id=OWNERS[1]).to_dict(),
                       r.commit_export(source, owner_id=OWNERS[1]).to_dict()],
            lambda r: [r.preview(later, owner_id=OWNERS[1]).to_dict(),
                       r.commit_export(later, owner_id=OWNERS[0]).to_dict(),
                       r.cleanup_staging(owner_id=OWNERS[0]),
                       r.cleanup_staging(owner_id=OWNERS[0], commit=True)],
        )
        expected, actual, sessions = [], [], []
        for step in steps:
            with Repository(self.root / "local.db") as local:
                expected.append(step(local))
            before = len(server.requests)
            with self.remote(server) as remote:
                actual.append(step(remote))
                dispatched = remote.connection.request_count
            session = server.requests[before:]
            sessions.append(len(session))
            # One SQL statement = one HTTP request, plus the stream close; each
            # session is one baton chain carrying the exact host and token.
            self.assertEqual(len(session), dispatched + 1)
            self.assertEqual(session[-1]["types"], ["close"])
            self.assertIsNone(session[0]["baton"])
            self.assertTrue(all(r["baton"] for r in session[1:]))
        self.assertEqual(actual, expected)
        self.assertEqual(logical_dump(self.root / "remote.db"), logical_dump(self.root / "local.db"))
        self.assertEqual({(r["path"], r["host"], r["authorization"]) for r in server.requests},
                         {("/v3/pipeline", HOST, f"Bearer {TOKEN}")})
        self.assertTrue(all(count <= 200 for count in sessions), sessions)
        print(f"\n[hrana] HTTP requests per session: {sessions}")

    def test_values_round_trip_like_native_sqlite_and_unsupported_values_never_send(self):
        server = self.server()
        transport = self.transport(server)
        values = (None, -(1 << 63), (1 << 63) - 1, 0, "Unicode ✓ 𝄞 नमस्ते", "123456789012345678901234567890", 1.5, "")
        sql = "SELECT " + ", ".join("?" for _ in values) + ", x'00ff'"
        local = sqlite3.connect(":memory:")
        self.addCleanup(local.close)
        self.assertEqual(transport.execute(sql, values).fetchone(), local.execute(sql, values).fetchone())
        sent = len(server.requests)
        for parameters in ((True,), (b"x",), (1 << 63,), (float("nan"),), ("\ud800",), {"a": 1}):
            with self.subTest(parameters=repr(parameters)[:20]), self.assertRaises(SafeError):
                transport.execute("SELECT ?", parameters)
        self.assertEqual(len(server.requests), sent)
        self.assertEqual(transport.execute("SELECT 1").fetchone(), (1,))

    def test_statement_errors_keep_the_stream_and_roll_back_with_redaction(self):
        server = self.server(error_marker=MARKER)
        with self.remote(server) as remote:
            remote.migrate()
            values = ("c" * 32, OWNERS[0], "synthetic", "synthetic", "2025-01-01T00:00:00.000000Z")
            with self.assertRaisesRegex(SafeError, "^remote_operation_failed$") as caught:
                with remote.transaction():
                    remote.connection.execute("INSERT INTO collections VALUES (?, ?, 'x', ?, NULL, ?, ?)", values)
                    remote.connection.execute("INSERT INTO collections VALUES (?, ?, 'x', ?, NULL, ?, ?)", values)
            self.assertNotIn(MARKER, "".join(traceback.format_exception(caught.exception)))
            self.assertEqual(remote.connection.execute("SELECT count(*) FROM collections").fetchone()[0], 0)
            # The same stream (and its per-connection pragma) is still in use.
            self.assertEqual(remote.connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.assertIn("ROLLBACK", [sql for r in server.requests for sql in r["sql"]])
        self.assertTrue(all(r["baton"] for r in server.requests[1:]))

    def test_tls_requires_a_trusted_certificate_for_the_exact_host(self):
        server = self.server()
        with self.subTest("untrusted issuer"):
            transport = self.transport(server, context=ssl.create_default_context())
            with self.assertRaises(HranaTransportError) as caught:
                transport.execute("SELECT 1")
            self.assertEqual(caught.exception.code, "remote_tls_failed")
        with self.subTest("hostname mismatch"):
            other = self.config(CHITRAGUPTA_TURSO_DATABASE_URL="libsql://other-dev.example.invalid",
                                CHITRAGUPTA_TURSO_EXPECTED_HOST="other-dev.example.invalid")
            with self.assertRaises(HranaTransportError) as caught:
                self.transport(server, other).execute("SELECT 1")
            self.assertEqual(caught.exception.code, "remote_tls_failed")
        # A failed handshake means no HTTP request, so the token never left.
        self.assertEqual(server.requests, [])

        for weaken in ("check_hostname", "verify_mode"):
            with self.subTest(weaken=weaken):
                context = client_context()
                context.check_hostname = False
                if weaken == "verify_mode":
                    context.verify_mode = ssl.CERT_NONE
                with self.assertRaisesRegex(SafeError, "^invalid_remote_tls_context$"):
                    self.transport(server, context=context)
        real = self.config(CHITRAGUPTA_TURSO_DATABASE_URL="libsql://synthetic-dev.example.test",
                           CHITRAGUPTA_TURSO_EXPECTED_HOST="synthetic-dev.example.test")
        with self.assertRaisesRegex(SafeError, "^remote_test_hook_refused$"):
            self.transport(server, real)
        self.assertNotIn(TOKEN, repr(self.transport(server)))

    def test_batons_and_server_routing_fail_closed_without_contacting_other_hosts(self):
        foreign = self.server("foreign.db")
        port = foreign.address[1]
        cases = {
            "foreign host": ({"base_url": f"https://other-dev.example.invalid:{port}/"}, "remote_routing_refused"),
            "foreign port": ({"base_url": f"https://{HOST}:{port}/"}, "remote_routing_refused"),
            "http downgrade": ({"base_url": f"http://{HOST}/"}, "remote_routing_refused"),
            "userinfo": ({"base_url": f"https://user@{HOST}/"}, "remote_routing_refused"),
            "query": ({"base_url": f"https://{HOST}/?redirect=1"}, "remote_routing_refused"),
            "stream closed": ({"baton": None}, "remote_stream_lost"),
            "non-string baton": ({"baton": 7}, "remote_protocol_error"),
            "oversized baton": ({"baton": "b" * 5000}, "remote_protocol_error"),
            "baton with space": ({"baton": "b b"}, "remote_protocol_error"),
        }
        for name, (action, code) in cases.items():
            with self.subTest(name):
                server = self.server(f"{abs(hash(name))}.db", fault=lambda i, _e, a=action: a if i == 0 else None)
                transport = self.transport(server)
                self.assertEqual(transport.execute("SELECT 1").fetchone(), (1,))  # Authoritative reply.
                with self.assertRaises(HranaTransportError) as caught:
                    transport.execute("SELECT 2")
                self.assertEqual(caught.exception.code, code)
                transport.close()
                self.assertEqual(len(server.requests), 1)
        with self.subTest("reused baton"):
            server = self.server("reuse.db", fault=lambda i, _e: {"baton": lambda old, _new: old} if i == 1 else None)
            transport = self.transport(server)
            transport.execute("SELECT 1")
            transport.execute("SELECT 2")
            with self.assertRaises(HranaTransportError) as caught:
                transport.execute("SELECT 3")
            self.assertEqual(caught.exception.code, "remote_protocol_error")
        with self.subTest("same-origin routing is followed"):
            server = self.server("route.db", fault=lambda i, _e: {"base_url": f"https://{HOST}/routed/"} if i == 0 else None)
            transport = self.transport(server)
            transport.execute("SELECT 1")
            self.assertEqual(transport.execute("SELECT 2").fetchone(), (2,))
            self.assertEqual([r["path"] for r in server.requests], ["/v3/pipeline", "/routed/v3/pipeline"])
        with self.subTest("foreign routing inside a transaction"):
            target = f"https://other-dev.example.invalid:{port}/"
            server = self.server("txn.db", fault=lambda _i, e: {"base_url": target}
                                 if "BEGIN IMMEDIATE" in e["sql"] else None)
            with self.assertRaisesRegex(SafeError, "^remote_transaction_unknown$"):
                with self.remote(server) as remote:
                    with remote.transaction():
                        remote.connection.execute("SELECT 1")
            self.assertIn("BEGIN IMMEDIATE", server.requests[-1]["sql"])  # No rollback, no close, no retry.
        self.assertEqual(foreign.requests, [])
        self.assertEqual(foreign.tls_failures, 0)

    def test_total_deadline_bounds_silent_dripping_and_unresolvable_servers(self):
        for name, action in (("silent", {"hang": True}), ("drip", {"drip": True})):
            with self.subTest(name):
                server = self.server(f"{name}.db", fault=lambda _i, _e, a=action: a)
                transport = self.transport(server, self.config(CHITRAGUPTA_PHASE1B_MAX_SECONDS="1"))
                started = time.monotonic()
                with self.assertRaises(HranaTransportError) as caught:
                    transport.execute("SELECT 1")
                self.assertEqual(caught.exception.code, "remote_time_limit")
                self.assertLess(time.monotonic() - started, 2.5)
        with self.subTest("dns"):
            release = threading.Event()
            self.addCleanup(release.set)
            real = self.config(CHITRAGUPTA_TURSO_DATABASE_URL="libsql://synthetic-dev.example.test",
                               CHITRAGUPTA_TURSO_EXPECTED_HOST="synthetic-dev.example.test",
                               CHITRAGUPTA_PHASE1B_MAX_SECONDS="1")
            started = time.monotonic()
            with patch("socket.getaddrinfo", side_effect=lambda *_a, **_k: release.wait(30) and []):
                with self.assertRaises(HranaTransportError) as caught:
                    HranaHttpConnection(real).execute("SELECT 1")
            self.assertEqual(caught.exception.code, "remote_time_limit")
            self.assertLess(time.monotonic() - started, 2.5)

    def test_connection_close_replies_are_delivered(self):
        # Independent review: http.client closes the connection object for
        # `Connection: close` framing, which must not close the TLS socket
        # before the body is read. The transport itself asks for close.
        for name, action in (("connection close header", {"headers": (("Connection", "close"),)}),
                             ("close-delimited body", {"close_delimited": True})):
            with self.subTest(name):
                server = self.server(f"{name[:5]}.db", fault=lambda _i, _e, a=action: a)
                transport = self.transport(server)
                self.assertEqual(transport.execute("SELECT ?", ("x" * 20000,)).fetchone(), ("x" * 20000,))
                self.assertEqual(transport.execute("SELECT 2").fetchone(), (2,))
                self.assertEqual(len(server.requests), 2)

    def test_request_and_response_sizes_are_capped_before_buffering(self):
        padding = tuple((f"X-Pad-{i}", "a" * 60000) for i in range(80))  # Headers count too.
        for name, action in (("declared", {"declared_length": MAX_RESPONSE_BYTES + 1}),
                             ("chunked", {"chunked_bytes": MAX_RESPONSE_BYTES + 65536}),
                             ("headers", {"headers": padding}),
                             ("close-delimited", {"close_delimited": True, "padding": MAX_RESPONSE_BYTES})):
            with self.subTest(name):
                server = self.server(f"{name}.db", fault=lambda _i, _e, a=action: a)
                with self.assertRaises(HranaTransportError) as caught:
                    self.transport(server).execute("SELECT 1")
                self.assertEqual(caught.exception.code, "remote_response_too_large")
        server = self.server("request.db")
        transport = self.transport(server)
        with self.assertRaisesRegex(SafeError, "^remote_request_too_large$"):
            transport.execute("SELECT ?", ("x" * MAX_REQUEST_BYTES,))
        self.assertEqual(server.requests, [])
        self.assertEqual(transport.execute("SELECT 1").fetchone(), (1,))

    def test_http_requests_are_counted_and_never_retried_or_redirected(self):
        foreign = self.server("foreign.db")
        with self.subTest("malformed reply"):
            server = self.server("malformed.db", fault=lambda _i, _e: {"raw_body": f'{{"{MARKER}"'.encode()})
            with self.assertRaises(HranaTransportError) as caught:
                self.transport(server).execute("SELECT 1")
            self.assertEqual(caught.exception.code, "remote_protocol_error")
            self.assertNotIn(MARKER, exception_chain_text(caught.exception))
        with self.subTest("unpaired surrogate text"):
            # Native sqlite3 refuses invalid UTF-8 text; so must the transport.
            result = {"cols": [{"name": "v", "decltype": None}],
                      "rows": [[{"type": "text", "value": "\ud800"}]],
                      "affected_row_count": 0, "last_insert_rowid": None}
            reply = json.dumps({"baton": "b1", "base_url": None, "results": [
                {"type": "ok", "response": {"type": "execute", "result": result}}]}).encode()
            server = self.server("surrogate.db", fault=lambda _i, _e: {"raw_body": reply})
            with self.assertRaises(HranaTransportError) as caught:
                self.transport(server).execute("SELECT 1")
            self.assertEqual(caught.exception.code, "remote_protocol_error")
        for name, action in (("server error", {"status": 500, "body": MARKER.encode()}),
                             ("redirect", {"status": 307, "headers": (
                                 ("Location", f"https://{HOST}:{foreign.address[1]}/v3/pipeline"),)})):
            with self.subTest(name):
                server = self.server(f"{name}.db", fault=lambda _i, _e, a=action: a)
                transport = self.transport(server)
                for _ in range(2):  # The second call is refused locally.
                    with self.assertRaises(HranaTransportError) as caught:
                        transport.execute("SELECT 1")
                    self.assertEqual(caught.exception.code, "remote_http_status")
                    self.assertNotIn(MARKER, "".join(traceback.format_exception(caught.exception)))
                self.assertEqual(len(server.requests), 1)
        self.assertEqual(foreign.requests, [])
        server = self.server("budget.db")
        transport = self.transport(server, self.config(CHITRAGUPTA_PHASE1B_MAX_REQUESTS="2"))
        transport.execute("SELECT 1")
        transport.execute("SELECT 2")
        with self.assertRaises(HranaTransportError) as caught:
            transport.execute("SELECT 3")
        self.assertEqual(caught.exception.code, "remote_request_limit")
        transport.close()  # Best-effort close never exceeds the budget.
        self.assertEqual((len(server.requests), transport.request_count), (2, 2))

    def test_lost_commit_acknowledgement_is_terminal_and_replay_reconciles(self):
        source = read_export(self.export(envelope(record(), record(2, text=""))))
        for lost, expected in ((2, "completed"), (3, "replayed")):  # Staging, then finalize COMMIT.
            with self.subTest(lost_commit=lost):
                commits = []

                def fault(_index, entry):
                    if entry["sql"] == ["COMMIT"]:
                        commits.append(1)
                        if len(commits) == lost:
                            return {"drop_response": True}
                    return None

                server = self.server(f"commit{lost}.db", fault=fault)
                with self.assertRaisesRegex(SafeError, "^remote_commit_unknown$"):
                    with self.remote(server) as remote:
                        remote.migrate()
                        try:
                            remote.commit_export(source, owner_id=OWNERS[0])
                        finally:
                            sent = len(server.requests)
                            with self.assertRaisesRegex(SafeError, "^remote_commit_unknown$"):
                                remote.connection.execute("SELECT 1")
                self.assertEqual(len(server.requests), sent)  # No retry, rollback or close.
                server.fault = lambda *_args: None
                with self.remote(server) as remote:
                    self.assertEqual(remote.commit_export(source, owner_id=OWNERS[0]).status, expected)
                    counts = remote.connection.execute(
                        "SELECT (SELECT count(*) FROM import_runs WHERE status='completed'), "
                        "(SELECT count(*) FROM import_runs), (SELECT count(*) FROM items), "
                        "(SELECT count(*) FROM import_records)").fetchone()
                self.assertEqual(tuple(counts), (1, 1, 2, 2))


class ServerStreamClosureTests(LoopbackCase):
    """Hrana 3: a null response baton means the server closed the stream.

    Live D1-01 (redacted): the second autocommit reply closed the stream and the
    session stopped with remote_stream_lost. Closure is followed only outside a
    transaction; foreign keys are re-established on each transaction's stream.
    """

    def parent_child(self, server):
        connection = sqlite3.connect(server.database)
        try:
            connection.executescript("CREATE TABLE parent(id INTEGER PRIMARY KEY);"
                                     "CREATE TABLE child(parent_id INTEGER NOT NULL REFERENCES parent(id));")
        finally:
            connection.close()

    def child_rows(self, server):
        connection = sqlite3.connect(server.database)
        try:
            return connection.execute("SELECT count(*) FROM child").fetchone()[0]
        finally:
            connection.close()

    def test_closed_idle_streams_are_replaced_and_transactions_still_enforce_foreign_keys(self):
        server = self.server(idle_close_after=1)  # Every autocommit reply closes its stream.
        self.parent_child(server)
        with self.remote(server) as remote:
            with self.assertRaisesRegex(SafeError, "^remote_operation_failed$"):
                with remote.transaction():  # On a fresh stream whose connection starts with FKs off.
                    remote.connection.execute("INSERT INTO child VALUES (7)")
            with remote.transaction():
                remote.connection.execute("INSERT INTO parent VALUES (7)")
                remote.connection.execute("INSERT INTO child VALUES (7)")
            self.assertEqual(remote.connection.execute("SELECT count(*) FROM child").fetchone()[0], 1)
            closures = remote.connection.transport_server_closures
        self.assertEqual(self.child_rows(server), 1)
        self.assertGreaterEqual(closures, 3)
        # A new stream starts only with a null baton; each transaction stays on one stream.
        inside = False
        for entry in server.requests:
            if "BEGIN IMMEDIATE" in entry["sql"]:
                inside = True
            elif inside:
                self.assertTrue(entry["baton"])
                inside = entry["sql"] not in (["COMMIT"], ["ROLLBACK"])

    def test_closure_inside_a_transaction_is_terminal_and_nothing_is_resent(self):
        for name, marker in (("BEGIN reply", "BEGIN IMMEDIATE"), ("statement reply", "INSERT INTO parent VALUES (1)")):
            with self.subTest(name):
                server = self.server(f"{name[:5]}.db", fault=lambda _i, e, m=marker: {"baton": None}
                                     if m in e["sql"] else None)
                self.parent_child(server)
                with self.assertRaisesRegex(SafeError, "^remote_transaction_unknown$"):
                    with self.remote(server) as remote:
                        with remote.transaction():
                            remote.connection.execute("INSERT INTO parent VALUES (1)")
                            remote.connection.execute("INSERT INTO parent VALUES (2)")
                self.assertIn(marker, server.requests[-1]["sql"])  # No ROLLBACK, COMMIT, retry or close.
                with server.lock:  # Server-side expiry rolls the abandoned transaction back.
                    for connection in server.streams.values():
                        connection.close()
                    server.streams.clear()
                connection = sqlite3.connect(server.database)
                try:
                    self.assertEqual(connection.execute("SELECT count(*) FROM parent").fetchone()[0], 0)
                finally:
                    connection.close()
        with self.subTest("other transaction control"):  # Opens a transaction the adapter does not track.
            server = self.server("savepoint.db", fault=lambda _i, e: {"baton": None}
                                 if e["sql"] == ["/* invented */ SAVEPOINT s"] else None)
            with self.remote(server) as remote:
                remote.connection.execute("/* invented */ SAVEPOINT s")
                with self.assertRaisesRegex(SafeError, "^remote_stream_lost$"):
                    remote.connection.execute("SELECT 1")
            self.assertEqual(server.requests[-1]["sql"], ["/* invented */ SAVEPOINT s"])

    def test_transaction_without_foreign_keys_is_rolled_back_before_any_write(self):
        server = self.server(idle_close_after=1)
        self.parent_child(server)
        with self.remote(server) as remote:
            server.ignore_foreign_keys_on = True  # The next stream cannot enable them.
            sent = len(server.requests)
            with self.assertRaisesRegex(SafeError, "^foreign_keys_unavailable$"):
                with remote.transaction():
                    remote.connection.execute("INSERT INTO child VALUES (7)")
            with self.assertRaisesRegex(SafeError, "^foreign_keys_unavailable$"):
                remote.connection.execute("SELECT 1")  # Terminal.
        self.assertEqual([entry["sql"][-2:] for entry in server.requests[sent:]],
                         [["BEGIN IMMEDIATE", "PRAGMA foreign_keys"], ["ROLLBACK"]])
        self.assertEqual(self.child_rows(server), 0)

    def test_rollback_to_savepoint_keeps_the_transaction_open(self):
        """D43-R1: ROLLBACK TO is not transaction completion (closure, tracking, final slot)."""
        def body(remote):
            with remote.transaction():
                remote.connection.execute("SAVEPOINT s")
                remote.connection.execute("INSERT INTO parent VALUES (1)")
                remote.connection.execute("ROLLBACK TO s")
                remote.connection.execute("INSERT INTO parent VALUES (9)")

        with self.subTest("closure on the ROLLBACK TO reply"):
            server = self.server("rollback-to.db", fault=lambda _i, e: {"baton": None}
                                 if e["sql"] == ["ROLLBACK TO s"] else None)
            self.parent_child(server)
            with self.assertRaisesRegex(SafeError, "^remote_transaction_unknown$"):
                with self.remote(server) as remote:
                    body(remote)
            self.assertEqual(server.requests[-1]["sql"], ["ROLLBACK TO s"])  # Nothing on a new stream.
            with server.lock:  # Server-side expiry rolls the abandoned transaction back.
                for connection in server.streams.values():
                    connection.close()
                server.streams.clear()
            connection = sqlite3.connect(server.database)
            try:
                self.assertEqual(connection.execute("SELECT count(*) FROM parent").fetchone()[0], 0)
            finally:
                connection.close()
        with self.subTest("the last request stays reserved for ROLLBACK"):
            server = self.server("rollback-to-cap.db")
            self.parent_child(server)
            with self.assertRaisesRegex(SafeError, "^remote_request_limit$"):
                with self.remote(server, CHITRAGUPTA_PHASE1B_MAX_REQUESTS="5") as remote:
                    body(remote)  # Session check, BEGIN, SAVEPOINT, INSERT: ROLLBACK TO needs a sixth.
            self.assertEqual(server.requests[-1]["sql"], ["ROLLBACK"])
            self.assertEqual(len(server.requests), 5)


if __name__ == "__main__":
    unittest.main()
