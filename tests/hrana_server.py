"""Synthetic Hrana 3 HTTP server on 127.0.0.1 for offline transport tests.

Each stream is one real sqlite3 connection, so per-connection state (PRAGMA
foreign_keys, open transactions) behaves like a libSQL server stream. ``fault``
lets a test script per-request misbehavior. Test-only TLS material lives in
tests/fixtures/tls (throwaway CA; never trusted outside these tests).
"""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socket
import socketserver
import sqlite3
import ssl
import threading

TLS = Path(__file__).with_name("fixtures") / "tls"
HOST = "synthetic-dev.example.invalid"


def client_context() -> ssl.SSLContext:
    # With cafile given, only the throwaway test CA is trusted (no system store).
    return ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(TLS / "ca.pem"))


def _encode(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, bytes):
        return {"type": "blob", "base64": base64.b64encode(value).decode()}
    return {"type": "text", "value": value}


def _decode(value):
    kind = value["type"]
    if kind == "null":
        return None
    if kind == "integer":
        return int(value["value"])
    if kind == "float":
        return float(value["value"])
    if kind == "blob":
        return base64.b64decode(value["base64"])
    return value["value"]


class HranaTestServer:
    def __init__(self, database: Path, *, fault=None, error_marker: str = "", idle_close_after: int | None = None):
        self.database = str(database)
        self.fault = fault or (lambda index, request: None)
        self.error_marker = error_marker
        # Turso-like: close a stream (null baton) once it has answered this many
        # pipelines and holds no transaction. New streams start with foreign
        # keys off, like any fresh SQLite connection.
        self.idle_close_after = idle_close_after
        self.served: dict[int, int] = {}
        # A server whose connections cannot enable foreign keys.
        self.ignore_foreign_keys_on = False
        self.requests: list[dict] = []
        self.tls_failures = 0
        self.streams: dict[str, sqlite3.Connection] = {}
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(TLS / "server.pem"))
        owner = self

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def server_bind(self):  # Skip HTTPServer's reverse-DNS getfqdn().
                socketserver.TCPServer.server_bind(self)
                self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

            def finish_request(self, request, client_address):
                request.settimeout(5)
                try:
                    request = context.wrap_socket(request, server_side=True)
                except (ssl.SSLError, OSError):
                    owner.tls_failures += 1
                    return
                try:
                    Handler(request, client_address, self)
                finally:
                    request.close()

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args):
                pass

            def do_POST(self):
                owner._handle(self)

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.address = self.httpd.server_address[:2]
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.httpd.shutdown()
        self.httpd.server_close()
        with self.lock:
            for connection in self.streams.values():
                connection.close()
            self.streams.clear()

    # -- request handling ----------------------------------------------------

    def _run(self, connection, stmt):
        if self.ignore_foreign_keys_on and stmt["sql"] == "PRAGMA foreign_keys = ON":
            return {"cols": [], "rows": [], "affected_row_count": 0, "last_insert_rowid": None,
                    "rows_read": 0, "rows_written": 0, "query_duration_ms": 0.0}, None
        try:
            cursor = connection.execute(stmt["sql"], [_decode(v) for v in stmt.get("args", [])])
            cols = [{"name": d[0], "decltype": None} for d in cursor.description or ()]
            rows = [[_encode(v) for v in row] for row in cursor.fetchall()]
            return {"cols": cols, "rows": rows,
                    "affected_row_count": max(cursor.rowcount, 0) if not cols else 0,
                    "last_insert_rowid": None if cursor.lastrowid is None else str(cursor.lastrowid),
                    "rows_read": 0, "rows_written": 0, "query_duration_ms": 0.0}, None
        except sqlite3.Error as error:
            return None, {"message": f"{error} {self.error_marker}", "code": "SQLITE_ERROR"}

    def _holds(self, condition, outcomes, errors, connection) -> bool:
        """Hrana 3 BatchCond, evaluated like the server: a skipped step is neither ok nor error."""
        if condition is None:
            return True
        kind = condition["type"]
        if kind == "ok":
            return outcomes[condition["step"]] is not None
        if kind == "error":
            return errors[condition["step"]] is not None
        if kind == "not":
            return not self._holds(condition["cond"], outcomes, errors, connection)
        if kind == "and":
            return all(self._holds(c, outcomes, errors, connection) for c in condition["conds"])
        if kind == "or":
            return any(self._holds(c, outcomes, errors, connection) for c in condition["conds"])
        if kind == "is_autocommit":
            return not connection.in_transaction
        raise ValueError(kind)

    def _send(self, handler, status, body: bytes, content_type="application/json", extra=()):
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(body)))
        for name, value in extra:
            handler.send_header(name, value)
        handler.end_headers()
        handler.wfile.write(body)

    def _handle(self, handler):
        length = int(handler.headers.get("Content-Length", "0"))
        payload = json.loads(handler.rfile.read(length)) if length else {}
        requests = payload.get("requests", [])
        steps = [s for r in requests if r.get("type") == "batch" for s in r["batch"]["steps"]]
        entry = {
            "path": handler.path,
            "host": handler.headers.get("Host"),
            "authorization": handler.headers.get("Authorization"),
            "baton": payload.get("baton"),
            "bytes": length,
            "types": [r.get("type") for r in requests],
            # Every statement the request carries, batch steps included.
            "sql": [r["stmt"]["sql"] for r in requests if r.get("type") == "execute"]
                   + [s["stmt"]["sql"] for s in steps],
            "conditions": [s.get("condition") for s in steps],
        }
        with self.lock:
            self.requests.append(entry)
            index = len(self.requests) - 1
        action = self.fault(index, entry) or {}
        if "status" in action:
            self._send(handler, action["status"], action.get("body", b""), extra=action.get("headers", ()))
            return
        if "raw_body" in action:
            self._send(handler, 200, action["raw_body"])
            return
        if action.get("hang"):
            self.stopping.wait(30)
            return
        if action.get("drip"):
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", "1000000")
            handler.end_headers()
            while not self.stopping.wait(0.05):
                try:
                    handler.wfile.write(b" ")
                    handler.wfile.flush()
                except OSError:
                    return
            return
        if "declared_length" in action:
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(action["declared_length"]))
            handler.end_headers()
            return
        if "chunked_bytes" in action:
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Transfer-Encoding", "chunked")
            handler.end_headers()
            chunk = b" " * 65536
            sent = 0
            try:
                while sent < action["chunked_bytes"]:
                    handler.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                    sent += len(chunk)
                handler.wfile.write(b"0\r\n\r\n")
            except OSError:
                pass
            return

        baton_in = payload.get("baton")
        with self.lock:
            if baton_in is None:
                connection = sqlite3.connect(self.database, isolation_level=None,
                                             check_same_thread=False, timeout=5)
            else:
                connection = self.streams.pop(baton_in, None)
        if connection is None:
            self._send(handler, 400, json.dumps({"message": "stream expired " + self.error_marker}).encode())
            return
        if action.get("end_transaction") and connection.in_transaction:
            # The server ends the stream's transaction (as a timeout or lock
            # steal would) before this request runs.
            connection.execute("ROLLBACK")
        results, closed = [], False
        for request in requests:
            kind = request.get("type")
            if kind == "close":
                connection.close()
                closed = True
                results.append({"type": "ok", "response": {"type": "close"}})
                continue
            if kind == "batch":
                outcomes, errors = [], []
                for step in request["batch"]["steps"]:
                    if self._holds(step.get("condition"), outcomes, errors, connection):
                        result, error = self._run(connection, step["stmt"])
                    else:
                        result = error = None  # Skipped.
                    outcomes.append(result)
                    errors.append(error)
                results.append({"type": "ok", "response": {"type": "batch", "result": {
                    "step_results": outcomes, "step_errors": errors}}})
                continue
            result, error = self._run(connection, request["stmt"])
            if error is None:
                results.append({"type": "ok", "response": {"type": "execute", "result": result}})
            else:
                results.append({"type": "error", "error": error})
        if action.get("drop_response"):
            # The work is applied but the reply is lost: close the socket.
            with self.lock:
                self.streams[secrets.token_hex(16)] = connection
            handler.close_connection = True
            handler.connection.shutdown(socket.SHUT_RDWR)
            return
        if not closed and self.idle_close_after is not None:
            served = self.served.pop(id(connection), 0) + 1
            if served >= self.idle_close_after and not connection.in_transaction:
                connection.close()
                closed = True
            else:
                self.served[id(connection)] = served
        baton = None if closed else secrets.token_urlsafe(24)
        if not closed:
            with self.lock:
                self.streams[baton] = connection
        if "baton" in action:
            baton = action["baton"](baton_in, baton) if callable(action["baton"]) else action["baton"]
        document = {"baton": baton, "base_url": action.get("base_url"), "results": results}
        body = json.dumps(document).encode()
        if action.get("close_delimited"):
            # No Content-Length: the body ends when the server closes (RFC 9112).
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Connection", "close")
            handler.end_headers()
            handler.wfile.write(body + b" " * action.get("padding", 0))
            handler.close_connection = True
            return
        self._send(handler, 200, body, extra=action.get("headers", ()))
