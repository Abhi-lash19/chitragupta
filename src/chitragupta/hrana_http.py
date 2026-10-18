"""Minimal, bounded Hrana 3 over HTTP client for the Phase 1B dev gate.

Implements only what Repository needs: one ``execute`` or one fail-stop
conditional ``batch`` per JSON pipeline request on a single stream, positional
arguments, typed result decoding and ``close``. Plain multi-request pipelines
are never sent: the server runs every request in them even after an error.
Every request opens a fresh TLS connection to the exact approved
host on port 443 (no keep-alive, redirects, proxies or retries), so the HTTP
request count is exact. Each read/write is limited to the time remaining
before the session deadline, and request/response bodies are capped before
they are buffered.

Fail-closed rules: a 4xx/5xx/3xx status, malformed reply, deadline, cap or
socket failure ends the session (the stream is no longer known). A response
that returns a malformed baton, or names a ``base_url`` other than the same
https origin, is still delivered, but every later request is refused, so the
token never leaves the approved host.

Stream closure (Hrana 3: a null response baton means the server closed the
stream). It ends the session when the caller holds the stream, i.e. while a
transaction is open, including the BEGIN reply itself. Otherwise (autocommit
work, a completed COMMIT/ROLLBACK) the authoritative reply is kept and the
next request opens a new stream on the pinned origin. Nothing is resent.
Per-connection state does not survive that, so each BEGIN travels in one
fixed batch that sets and reads ``foreign_keys`` on the transaction's stream.
Diagnostics are fixed codes; server messages and SQL text are discarded.
"""
from __future__ import annotations

import base64
from collections.abc import Sequence
import http.client
import io
import json
import math
import re
import socket
import ssl
import threading
import time
from typing import Any
from urllib.parse import urljoin, urlsplit

from .contracts import TRANSACTION_CONTROL, SafeError, sql_command

MAX_REQUEST_BYTES = 1 << 20
MAX_RESPONSE_BYTES = 4 << 20  # Owner-approved Phase 1B ceiling (D-30).
HEADER_ALLOWANCE = 64 << 10  # Status line, headers and chunk framing.
MAX_BATON_CHARS = 4096
# Hrana sets no step limit; this bounds the rows one read batch can return.
MAX_BATCH_STEPS = 500
_ENVELOPE_ALLOWANCE = MAX_BATON_CHARS + 512  # Pipeline body around the steps.
PORT = 443
INT64 = (-(1 << 63), (1 << 63) - 1)
_INTEGER = re.compile(r"-?[0-9]{1,19}\Z")
_BATON = re.compile(r"[\x21-\x7e]+\Z")


class HranaTransportError(Exception):
    """Stream-fatal failure; ``code`` is a fixed, non-sensitive diagnostic."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class HranaStatementError(Exception):
    """The server rejected one statement; the stream remains valid."""

    def __init__(self):
        super().__init__("remote_statement_failed")


class _ResponseTooLarge(Exception):
    pass


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("non-finite number")


def _encode_value(value: Any) -> dict:
    if value is None:
        return {"type": "null"}
    if type(value) is int:
        if not INT64[0] <= value <= INT64[1]:
            raise SafeError("invalid_remote_operation")
        return {"type": "integer", "value": str(value)}
    if type(value) is float:
        if not math.isfinite(value):
            raise SafeError("invalid_remote_operation")
        return {"type": "float", "value": value}
    if type(value) is str:
        # Raise outside the handler so no exception chain keeps the value.
        valid = True
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            valid = False
        if not valid:
            raise SafeError("invalid_remote_operation")
        return {"type": "text", "value": value}
    # bool, bytes and other types are not used by Repository; refuse them.
    raise SafeError("invalid_remote_operation")


def _decode_value(value: Any) -> Any:
    if not isinstance(value, dict):
        raise ValueError("value")
    kind = value.get("type")
    if kind == "null" and value.keys() == {"type"}:
        return None
    if kind == "integer" and isinstance(value.get("value"), str) and _INTEGER.match(value["value"]):
        number = int(value["value"])
        if INT64[0] <= number <= INT64[1]:
            return number
    if kind == "float" and type(value.get("value")) in (int, float):
        number = float(value["value"])
        if math.isfinite(number):
            return number
    if kind == "text" and isinstance(value.get("value"), str):
        # JSON escapes can carry unpaired surrogates; Hrana text is UTF-8 and
        # native sqlite3 refuses invalid text, so this raises ValueError.
        value["value"].encode("utf-8")
        return value["value"]
    if kind == "blob" and isinstance(value.get("base64"), str):
        encoded = value["base64"]
        return base64.b64decode(encoded + "=" * (-len(encoded) % 4), validate=True)
    raise ValueError("value")


def _statement(statement: str, parameters: Sequence[Any]) -> dict:
    if not isinstance(statement, str) or not statement.strip():
        raise SafeError("invalid_remote_operation")
    if isinstance(parameters, (str, bytes, dict)) or not isinstance(parameters, Sequence):
        raise SafeError("invalid_remote_operation")
    return {"sql": statement, "args": [_encode_value(value) for value in parameters], "want_rows": True}


def _condition(index: int, in_transaction: bool) -> dict | None:
    """Fail-stop: a step runs only after its predecessor succeeded and, inside a
    transaction, only while the stream is still in it (never as autocommit)."""
    conditions = [{"type": "ok", "step": index - 1}] if index else []
    if in_transaction:
        conditions.append({"type": "not", "cond": {"type": "is_autocommit"}})
    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else {"type": "and", "conds": conditions}


def _step_size(statement: str, parameters: Sequence[Any], in_transaction: bool) -> int:
    step = {"condition": _condition(MAX_BATCH_STEPS, in_transaction), "stmt": _statement(statement, parameters)}
    size = None
    try:
        size = len(json.dumps(step, ensure_ascii=False, allow_nan=False).encode("utf-8")) + 2
    except (ValueError, UnicodeEncodeError):
        pass
    if size is None:
        raise SafeError("invalid_remote_operation")
    return size


def batch_chunks(statements: Sequence[tuple[str, Sequence[Any]]], *, in_transaction: bool,
                 max_steps: int = MAX_BATCH_STEPS, max_bytes: int = MAX_REQUEST_BYTES) -> list[list]:
    """Split statements, in order, into batches that each fit one bounded request.

    Sizes are the exact encoded steps (with worst-case conditions) plus an
    allowance for the pipeline envelope and baton. A statement that cannot fit
    on its own is refused before anything is sent.
    """
    chunks, current, size = [], [], 0
    budget = max_bytes - _ENVELOPE_ALLOWANCE
    for statement, parameters in statements:
        step = _step_size(statement, parameters, in_transaction)
        if step > budget:
            raise SafeError("remote_request_too_large")
        if current and (len(current) >= max_steps or size + step > budget):
            chunks.append(current)
            current, size = [], 0
        current.append((statement, parameters))
        size += step
    if current:
        chunks.append(current)
    return chunks


_FOREIGN_KEYS_ON = "PRAGMA foreign_keys = ON"
_FOREIGN_KEYS = "PRAGMA foreign_keys"
_IN_TRANSACTION = {"type": "not", "cond": {"type": "is_autocommit"}}


def _batch_outcome(result: Any, count: int) -> tuple[list, str | None]:
    """Strictly decode a fail-stop BatchResult: ``ok`` steps, then at most one
    failed or skipped step, then only skipped steps. Anything else is malformed."""
    if not isinstance(result, dict):
        raise ValueError("batch")
    outcomes, errors = result.get("step_results"), result.get("step_errors")
    if (not isinstance(outcomes, list) or not isinstance(errors, list)
            or len(outcomes) != count or len(errors) != count):
        raise ValueError("batch")
    cursors = []
    for index, (outcome, error) in enumerate(zip(outcomes, errors)):
        if outcome is not None:
            if error is not None:
                raise ValueError("step")
            cursors.append(HranaCursor(outcome))
            continue
        if error is not None and not isinstance(error, dict):
            raise ValueError("error")
        if any(o is not None or e is not None for o, e in zip(outcomes[index + 1:], errors[index + 1:])):
            raise ValueError("step after stop")
        return cursors, "failed" if error is not None else "skipped"
    return cursors, None


class HranaCursor:
    """Fully buffered (and size-capped) result; fetching performs no I/O."""

    def __init__(self, result: Any):
        if not isinstance(result, dict):
            raise ValueError("result")
        cols, rows = result.get("cols"), result.get("rows")
        affected = result.get("affected_row_count")
        last_rowid = result.get("last_insert_rowid")
        if (not isinstance(cols, list) or not isinstance(rows, list)
                or type(affected) is not int or affected < 0
                or not (last_rowid is None or (isinstance(last_rowid, str) and _INTEGER.match(last_rowid)))):
            raise ValueError("result")
        names = []
        for col in cols:
            if not isinstance(col, dict) or not (col.get("name") is None or isinstance(col.get("name"), str)):
                raise ValueError("column")
            names.append(col.get("name"))
        decoded = []
        for row in rows:
            if not isinstance(row, list) or len(row) != len(names):
                raise ValueError("row")
            decoded.append(tuple(_decode_value(value) for value in row))
        self.description = tuple((name, None, None, None, None, None, None) for name in names) or None
        self.rowcount = affected
        self.lastrowid = None if last_rowid is None else int(last_rowid)
        self._rows = decoded
        self._position = 0

    def fetchone(self):
        if self._position >= len(self._rows):
            return None
        self._position += 1
        return self._rows[self._position - 1]

    def fetchall(self):
        rows, self._position = self._rows[self._position:], len(self._rows)
        return rows


class _DeadlineReader(io.RawIOBase):
    """Every received byte (headers and framing too) counts toward the cap."""

    def __init__(self, sock: ssl.SSLSocket, deadline: float):
        self._sock, self._deadline, self._received = sock, deadline, 0

    def readable(self):
        return True

    def readinto(self, buffer):
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        if self._received > MAX_RESPONSE_BYTES + HEADER_ALLOWANCE:
            raise _ResponseTooLarge
        self._sock.settimeout(remaining)
        count = self._sock.recv_into(buffer)
        self._received += count
        return count


class _DeadlineSocket:
    """The only socket surface http.client sees: every I/O call is deadline-bound."""

    def __init__(self, sock: ssl.SSLSocket, deadline: float):
        self._sock, self._deadline = sock, deadline

    def sendall(self, data):
        view, sent = memoryview(data), 0
        while sent < len(view):
            remaining = self._deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            self._sock.settimeout(remaining)
            sent += self._sock.send(view[sent:sent + 65536])

    def makefile(self, mode, *_args, **_kwargs):
        if mode != "rb":
            raise ValueError("mode")
        return io.BufferedReader(_DeadlineReader(self._sock, self._deadline))

    def close(self):
        # http.client calls this for `Connection: close` framing *before* the
        # body is read; it must only drop the connection's reference. The TLS
        # socket stays bounded by the deadline reader and is closed by _post.
        pass


class _Connection(http.client.HTTPConnection):
    def __init__(self, host: str, sock: _DeadlineSocket):
        super().__init__(host, PORT)
        self.sock = sock

    def connect(self):  # The socket is supplied; never let http.client reconnect.
        raise OSError("reconnect refused")


def _resolve(host: str, deadline: float) -> list:
    """Bound DNS by the session deadline; a stuck resolver thread cannot send."""
    outcome: dict[str, Any] = {}

    def run():
        try:
            outcome["value"] = socket.getaddrinfo(host, PORT, type=socket.SOCK_STREAM)
        except BaseException:
            outcome["error"] = True

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(max(0.0, deadline - time.monotonic()))
    if worker.is_alive():
        raise TimeoutError
    if "value" not in outcome:
        raise OSError("resolution failed")
    return [info[4][:2] for info in outcome["value"]]


class HranaHttpConnection:
    """One Hrana stream over HTTPS to the exact host in a validated config.

    ``_address`` and ``_ssl_context`` are trusted offline test hooks, accepted
    only for ``.invalid`` targets. An injected context must still require a
    verified certificate for the exact hostname over TLS 1.2 or later.
    """

    def __init__(self, config, *, _address: tuple[str, int] | None = None,
                 _ssl_context: ssl.SSLContext | None = None):
        if (_address is not None or _ssl_context is not None) and not config.expected_host.endswith(".invalid"):
            raise SafeError("remote_test_hook_refused")
        context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH) if _ssl_context is None else _ssl_context
        if (not isinstance(context, ssl.SSLContext) or context.verify_mode != ssl.CERT_REQUIRED
                or not context.check_hostname):
            raise SafeError("invalid_remote_tls_context")
        if context.minimum_version < ssl.TLSVersion.TLSv1_2:
            context.minimum_version = ssl.TLSVersion.TLSv1_2
        self._host = config.expected_host
        self._token = config.auth_token
        self._origin = f"https://{self._host}/"
        self._url = self._origin
        self._deadline = time.monotonic() + config.max_seconds
        self._max_requests = config.max_requests
        self._address = _address
        self._context = context
        self._baton: str | None = None
        self._stream_open = False
        self._failure: str | None = None
        self._closed = False
        self._busy = threading.Lock()
        self.request_count = 0
        self.server_closures = 0  # Streams the server closed outside a transaction.

    def __repr__(self) -> str:
        return f"HranaHttpConnection(requests={self.request_count})"

    # -- public DB-API subset used by LibsqlConnectionAdapter ---------------

    def execute(self, statement: str, parameters: Sequence[Any] = (), *, hold_stream: bool = True) -> HranaCursor:
        """``hold_stream=False`` only when no transaction is open after this statement."""
        stmt = _statement(statement, parameters)
        result = self._pipeline({"type": "execute", "stmt": stmt}, "execute", hold_stream=hold_stream)
        if result is None:
            raise HranaStatementError()
        cursor = None
        try:
            cursor = HranaCursor(result.get("result"))
        except (ValueError, TypeError, AttributeError, OverflowError):
            pass  # Fail outside the handler: no chained server data.
        if cursor is None:
            self._fail("remote_protocol_error")
        return cursor

    def batch(self, statements: Sequence[tuple[str, Sequence[Any]]], *, in_transaction: bool) -> list[HranaCursor]:
        """Run one fail-stop conditional batch as a single pipeline request.

        A failed step raises HranaStatementError: later steps were skipped and
        the stream (with any open transaction) remains for the caller's
        ROLLBACK. Steps skipped without an error mean the transaction ended on
        the server, which ends the session. Transaction control is refused.
        """
        if not isinstance(statements, Sequence) or not 1 <= len(statements) <= MAX_BATCH_STEPS:
            raise SafeError("invalid_remote_operation")
        steps = []
        for index, item in enumerate(statements):
            if not isinstance(item, tuple) or len(item) != 2:
                raise SafeError("invalid_remote_operation")
            stmt = _statement(*item)
            if sql_command(item[0]) in TRANSACTION_CONTROL:
                raise SafeError("invalid_remote_operation")
            steps.append({"condition": _condition(index, in_transaction), "stmt": stmt})
        return self._run_batch(steps, in_transaction)

    def begin(self, statement: str) -> int | None:
        """Open a transaction and return ``foreign_keys`` as read inside it.

        One fixed fail-stop batch sets the pragma, begins and reads it back on
        the same stream, so a stream the server replaced after earlier
        autocommit work still enforces foreign keys before any write.
        """
        if sql_command(statement) != "BEGIN":
            raise SafeError("invalid_remote_operation")
        steps = [{"condition": None, "stmt": _statement(_FOREIGN_KEYS_ON, ())},
                 {"condition": {"type": "ok", "step": 0}, "stmt": _statement(statement, ())},
                 {"condition": {"type": "and", "conds": [{"type": "ok", "step": 1}, _IN_TRANSACTION]},
                  "stmt": _statement(_FOREIGN_KEYS, ())}]
        return self._single_value(self._run_batch(steps, True)[2])

    def foreign_keys(self) -> int | None:
        """Set and read ``foreign_keys`` on one stream (session check, autocommit)."""
        steps = [{"condition": None, "stmt": _statement(_FOREIGN_KEYS_ON, ())},
                 {"condition": {"type": "ok", "step": 0}, "stmt": _statement(_FOREIGN_KEYS, ())}]
        return self._single_value(self._run_batch(steps, False)[1])

    @staticmethod
    def _single_value(cursor: "HranaCursor") -> Any:
        rows = cursor.fetchall()
        return rows[0][0] if len(rows) == 1 and len(rows[0]) == 1 else None

    def _run_batch(self, steps: list, hold_stream: bool) -> list["HranaCursor"]:
        response = self._pipeline({"type": "batch", "batch": {"steps": steps}}, "batch", hold_stream=hold_stream)
        if response is None:
            # A request-level error does not say which steps ran.
            self._fail("remote_batch_rejected")
        cursors, outcome = [], "malformed"
        try:
            cursors, outcome = _batch_outcome(response.get("result"), len(steps))
        except (ValueError, TypeError, AttributeError, OverflowError):
            pass  # Fail outside the handler: no chained server data.
        if outcome == "malformed":
            self._fail("remote_protocol_error")
        if outcome == "skipped":
            self._fail("remote_transaction_lost" if hold_stream else "remote_protocol_error")
        if outcome == "failed":
            raise HranaStatementError()
        return cursors

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        # Closing is best effort and never spends beyond the agreed bounds.
        if (not self._stream_open or self._failure is not None
                or self.request_count >= self._max_requests or time.monotonic() >= self._deadline):
            return
        self._pipeline({"type": "close"}, "close", closing=True)

    # -- protocol -----------------------------------------------------------

    def _fail(self, code: str):
        # Callers raise outside ``except`` blocks, so no original exception
        # (which may hold reply text) is reachable through ``__context__``.
        self._failure = code
        raise HranaTransportError(code) from None

    def _pipeline(self, request: dict, kind: str, *, closing: bool = False, hold_stream: bool = True) -> dict | None:
        if not self._busy.acquire(blocking=False):
            raise HranaTransportError("remote_concurrent_use")
        try:
            if self._failure is not None:
                raise HranaTransportError(self._failure)
            if self._closed and not closing:
                raise HranaTransportError("remote_transport_closed")
            body = None
            try:
                body = json.dumps({"baton": self._baton, "requests": [request]},
                                  ensure_ascii=False, allow_nan=False).encode("utf-8")
            except (ValueError, UnicodeEncodeError):
                pass
            if body is None:
                raise SafeError("invalid_remote_operation")
            if len(body) > MAX_REQUEST_BYTES:
                raise SafeError("remote_request_too_large")
            if self.request_count >= self._max_requests:
                self._fail("remote_request_limit")
            if time.monotonic() >= self._deadline:
                self._fail("remote_time_limit")
            self.request_count += 1
            status, payload = self._post(urljoin(self._url, "v3/pipeline"), body)
            return self._interpret(status, payload, kind, closing, hold_stream)
        finally:
            self._busy.release()

    def _post(self, url: str, body: bytes) -> tuple[int, bytes]:
        deadline = self._deadline
        sock = None
        code = None
        try:
            addresses = [self._address] if self._address is not None else _resolve(self._host, deadline)
            raw = None
            for address in addresses:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                try:
                    raw = socket.create_connection(address, timeout=remaining)
                    break
                except OSError:
                    raw = None
            if raw is None:
                self._fail("remote_connect_failed")
            handshake_failed = False
            try:
                raw.settimeout(max(0.001, deadline - time.monotonic()))
                sock = self._context.wrap_socket(raw, server_hostname=self._host)
            except ssl.SSLError:
                raw.close()
                handshake_failed = True
            if handshake_failed:
                self._fail("remote_tls_failed")
            connection = _Connection(self._host, _DeadlineSocket(sock, deadline))
            path = urlsplit(url).path
            connection.putrequest("POST", path, skip_host=True, skip_accept_encoding=True)
            for name, value in (("Host", self._host), ("Authorization", f"Bearer {self._token}"),
                                ("Content-Type", "application/json"), ("Accept", "application/json"),
                                ("Accept-Encoding", "identity"), ("Connection", "close"),
                                ("Content-Length", str(len(body)))):
                connection.putheader(name, value)
            connection.endheaders(body)
            response = connection.getresponse()
            if response.status != 200:
                return response.status, b""
            declared = response.getheader("Content-Length")
            if declared is not None and (not declared.isdecimal() or int(declared) > MAX_RESPONSE_BYTES):
                self._fail("remote_response_too_large")
            content_type = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self._fail("remote_protocol_error")
            payload = response.read(MAX_RESPONSE_BYTES + 1)
            if len(payload) > MAX_RESPONSE_BYTES:
                self._fail("remote_response_too_large")
            return 200, payload
        except HranaTransportError:
            raise
        except _ResponseTooLarge:
            code = "remote_response_too_large"
        except BaseException:
            code = "remote_time_limit" if time.monotonic() >= deadline else "remote_transport_failed"
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        self._fail(code)

    def _interpret(self, status: int, payload: bytes, kind: str, closing: bool, hold_stream: bool) -> dict | None:
        if status != 200:
            # Hrana: any non-2xx status invalidates the stream. Redirects are
            # never followed and error bodies are never read into diagnostics.
            self._fail("remote_http_status")
        malformed = False
        try:
            document = json.loads(payload.decode("utf-8"), object_pairs_hook=_no_duplicates,
                                  parse_constant=_reject_constant)
            if not isinstance(document, dict):
                raise ValueError("document")
            results, baton, base_url = document.get("results"), document.get("baton"), document.get("base_url")
            if not isinstance(results, list) or len(results) != 1 or not isinstance(results[0], dict):
                raise ValueError("results")
            outcome = results[0]
            if outcome.get("type") == "ok":
                response = outcome.get("response")
                if not isinstance(response, dict) or response.get("type") != kind:
                    raise ValueError("response")
            elif outcome.get("type") == "error":
                if not isinstance(outcome.get("error"), dict):
                    raise ValueError("error")
                response = None
            else:
                raise ValueError("result type")
        except (ValueError, TypeError, UnicodeDecodeError, RecursionError):
            malformed = True
        if malformed:
            self._fail("remote_protocol_error")

        # The reply came from the approved host over verified TLS, so its
        # result is authoritative. Stream-level anomalies only stop later use.
        later, replaced = None, False
        if baton is None:
            self._baton, self._stream_open = None, False
            if closing:
                pass
            elif hold_stream:
                later = "remote_stream_lost"  # The open transaction went with the stream.
            else:
                replaced = True  # Supported closure; the next request opens a new stream.
        elif not isinstance(baton, str) or len(baton) > MAX_BATON_CHARS or not _BATON.match(baton) \
                or baton == self._baton:
            later = "remote_protocol_error"
        else:
            self._baton, self._stream_open = baton, True
        if base_url is not None and later is None:
            later = self._route(base_url)  # Still validated, even for a closed stream.
        if later is not None:
            self._failure = later
        elif replaced:
            # base_url is per stream; a new stream starts at the pinned origin.
            self._url = self._origin
            self.server_closures += 1
        return response

    def _route(self, base_url: Any) -> str | None:
        if not isinstance(base_url, str) or any(ord(char) <= 32 or ord(char) == 127 for char in base_url):
            return "remote_routing_refused"
        try:
            parsed = urlsplit(base_url)
            port = parsed.port
        except ValueError:
            return "remote_routing_refused"
        if (parsed.scheme != "https" or parsed.hostname != self._host or port not in (None, PORT)
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or not (parsed.path or "/").startswith("/")):
            return "remote_routing_refused"
        self._url = f"https://{self._host}{parsed.path or '/'}"
        return None
