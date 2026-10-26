"""Fail-closed, dev-only classic-libSQL compatibility boundary.

This module never connects during import.  Callers must supply a fully validated
configuration and explicitly open the repository. The only real transport is
the bounded stdlib Hrana client in ``hrana_http``; the native libsql 0.1.11
client is never used remotely because it cannot enforce the required bounds
(docs/phase1b-readiness.md). Tests may inject offline DB-API connections for
.invalid targets only.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import re
import time
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from .contracts import READ_COMMANDS, TRANSACTION_CONTROL, SafeError, sql_command
from .hrana_http import HranaHttpConnection, HranaTransportError, batch_chunks
from .storage import Repository


MAX_SECONDS = 900
MAX_REQUESTS = 200
REMOTE_OPT_IN = "YES_PHASE1B_DEV_ONLY"
# Only these forms end the transaction. ROLLBACK TO keeps it open, and any
# other spelling is treated as not ending it, which fails closed.
_COMPLETION = re.compile(r"\s*(COMMIT|ROLLBACK)(?:\s+TRANSACTION)?\s*;?\s*\Z", re.I)

_HOST = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z"
)


def _required(settings: Mapping[str, str], name: str, code: str) -> str:
    value = settings.get(name)
    if not isinstance(value, str) or not value:
        raise SafeError(code)
    return value


def _positive_bound(value: str, maximum: int) -> int:
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
        raise SafeError("invalid_remote_bounds")
    parsed = int(value)
    if parsed < 1 or parsed > maximum:
        raise SafeError("invalid_remote_bounds")
    return parsed


@dataclass(frozen=True, repr=False)
class Phase1BConfig:
    environment: str = field(repr=False)
    database_name: str = field(repr=False)
    engine: str = field(repr=False)
    remote_opt_in: str = field(repr=False)
    database_url: str = field(repr=False)
    expected_host: str = field(repr=False)
    auth_token: str = field(repr=False)
    run_id: str
    max_seconds: int
    max_requests: int

    def __repr__(self) -> str:
        return (
            "Phase1BConfig(database_url=<redacted>, expected_host=<redacted>, "
            f"auth_token=<redacted>, run_id={self.run_id!r}, "
            f"max_seconds={self.max_seconds!r}, max_requests={self.max_requests!r})"
        )

    def __post_init__(self) -> None:
        if self.remote_opt_in != REMOTE_OPT_IN:
            raise SafeError("remote_not_authorized")
        if self.environment != "dev":
            raise SafeError("invalid_remote_environment")
        if self.database_name != "chitragupta-dev":
            raise SafeError("invalid_remote_database")
        if self.engine != "libsql":
            raise SafeError("invalid_remote_engine")
        if (not isinstance(self.expected_host, str)
                or self.expected_host != self.expected_host.strip().lower().rstrip(".")
                or not _HOST.fullmatch(self.expected_host)):
            raise SafeError("invalid_remote_target")
        if not isinstance(self.database_url, str):
            raise SafeError("invalid_remote_target")
        try:
            parsed = urlsplit(self.database_url)
            port = parsed.port
        except ValueError:
            raise SafeError("invalid_remote_target") from None
        if (
            not self.database_url.startswith("libsql://")
            or any(ord(char) <= 32 or ord(char) == 127 for char in self.database_url)
            or parsed.scheme != "libsql"
            or parsed.hostname != self.expected_host
            or port is not None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or "personal" in self.database_url.casefold()
        ):
            raise SafeError("invalid_remote_target")
        if (not isinstance(self.auth_token, str) or not self.auth_token
                or len(self.auth_token) > 8192 or self.auth_token != self.auth_token.strip()
                or any(ord(char) < 32 for char in self.auth_token)):
            raise SafeError("remote_credentials_missing")
        try:
            canonical_run_id = str(UUID(self.run_id))
        except (ValueError, AttributeError):
            raise SafeError("invalid_remote_run_id") from None
        if canonical_run_id != self.run_id:
            raise SafeError("invalid_remote_run_id")
        if (type(self.max_seconds) is not int or not 1 <= self.max_seconds <= MAX_SECONDS
                or type(self.max_requests) is not int or not 1 <= self.max_requests <= MAX_REQUESTS):
            raise SafeError("invalid_remote_bounds")

    @property
    def target_fingerprint(self) -> str:
        return hashlib.sha256(
            f"libsql\0chitragupta-dev\0{self.expected_host}".encode("utf-8")
        ).hexdigest()

    @classmethod
    def from_mapping(cls, settings: Mapping[str, str]) -> "Phase1BConfig":
        if settings.get("CHITRAGUPTA_PHASE1B_ALLOW_REMOTE") != REMOTE_OPT_IN:
            raise SafeError("remote_not_authorized")
        if settings.get("CHITRAGUPTA_DB_ENV") != "dev":
            raise SafeError("invalid_remote_environment")
        if settings.get("CHITRAGUPTA_TURSO_DATABASE_NAME") != "chitragupta-dev":
            raise SafeError("invalid_remote_database")
        if settings.get("CHITRAGUPTA_TURSO_ENGINE") != "libsql":
            raise SafeError("invalid_remote_engine")

        url = _required(settings, "CHITRAGUPTA_TURSO_DATABASE_URL", "invalid_remote_target")
        expected = _required(settings, "CHITRAGUPTA_TURSO_EXPECTED_HOST", "invalid_remote_target")
        if expected != expected.strip().lower().rstrip(".") or not _HOST.fullmatch(expected):
            raise SafeError("invalid_remote_target")
        try:
            parsed = urlsplit(url)
            port = parsed.port
        except ValueError:
            raise SafeError("invalid_remote_target") from None
        if (
            not url.startswith("libsql://")
            or parsed.scheme != "libsql"
            or parsed.hostname != expected
            or port is not None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or "personal" in url.casefold()
        ):
            raise SafeError("invalid_remote_target")

        token = _required(settings, "CHITRAGUPTA_TURSO_AUTH_TOKEN", "remote_credentials_missing")
        if len(token) > 8192 or token != token.strip() or any(ord(char) < 32 for char in token):
            raise SafeError("remote_credentials_missing")
        run_value = _required(settings, "CHITRAGUPTA_PHASE1B_RUN_ID", "invalid_remote_run_id")
        try:
            run_id = str(UUID(run_value))
        except (ValueError, AttributeError):
            raise SafeError("invalid_remote_run_id") from None
        if run_id != run_value:
            raise SafeError("invalid_remote_run_id")

        return cls(
            environment=settings.get("CHITRAGUPTA_DB_ENV", ""),
            database_name=settings.get("CHITRAGUPTA_TURSO_DATABASE_NAME", ""),
            engine=settings.get("CHITRAGUPTA_TURSO_ENGINE", ""),
            remote_opt_in=settings.get("CHITRAGUPTA_PHASE1B_ALLOW_REMOTE", ""),
            database_url=url,
            expected_host=expected,
            auth_token=token,
            run_id=run_id,
            max_seconds=_positive_bound(
                settings.get("CHITRAGUPTA_PHASE1B_MAX_SECONDS", ""), MAX_SECONDS
            ),
            max_requests=_positive_bound(
                settings.get("CHITRAGUPTA_PHASE1B_MAX_REQUESTS", ""), MAX_REQUESTS
            ),
        )


@dataclass(frozen=True)
class CompatRow(Sequence[Any]):
    columns: tuple[str, ...]
    values: tuple[Any, ...]

    def __getitem__(self, key):
        if isinstance(key, str):
            try:
                key = self.columns.index(key)
            except ValueError:
                raise KeyError(key) from None
        return self.values[key]

    def __len__(self) -> int:
        return len(self.values)

    def __iter__(self) -> Iterator[Any]:
        return iter(self.values)


class CompatResult:
    """Keep every cursor interaction inside the adapter's diagnostic boundary."""

    def __init__(self, cursor: Any, adapter: LibsqlConnectionAdapter, command: str):
        self._cursor = cursor
        self._adapter = adapter
        self._command = command
        self._columns = self._call(lambda: tuple(
            column[0] for column in (getattr(cursor, "description", None) or ())
        ))

    def _call(self, operation: Callable[[], Any]) -> Any:
        return self._adapter._result_call(operation, self._command)

    @property
    def rowcount(self) -> int:
        return self._call(lambda: int(getattr(self._cursor, "rowcount", -1)))

    def _row(self, row: Any) -> CompatRow | None:
        if row is None:
            return None
        return CompatRow(self._columns, tuple(row))

    def fetchone(self) -> CompatRow | None:
        return self._call(lambda: self._row(self._cursor.fetchone()))

    def fetchall(self) -> list[CompatRow]:
        return self._call(lambda: [self._row(row) for row in self._cursor.fetchall()])

    def __iter__(self) -> Iterator[CompatRow]:
        # libsql 0.1.11 cursors are not iterable; fetch one row per bounded,
        # redacted call through the DB-API method both clients support.
        while True:
            row = self.fetchone()
            if row is None:
                return
            yield row


class LibsqlConnectionAdapter:
    """Offline contract surface; not proof of bounded remote transport.

    Terminal connections cannot be reset/retried. Reconcile on a separately
    approved read-only connection before creating another write session.
    """

    def __init__(self, connection: Any, config: Phase1BConfig, *,
                 clock: Callable[[], float] = time.monotonic, started: float | None = None):
        # Only the bounded Hrana transport may reach a real host. Other
        # injected objects are trusted offline test doubles for .invalid.
        if not (isinstance(connection, HranaHttpConnection) or config.expected_host.endswith(".invalid")):
            raise SafeError("remote_test_double_refused")
        self._connection = connection
        self._config = config
        self._clock = clock
        self._started = clock() if started is None else started
        self._requests = 0
        self._in_transaction = False
        self._commit_unknown = False
        self._transaction_unknown = False
        self._terminal_error: str | None = None
        self._closed = False

    @property
    def in_transaction(self) -> bool:
        return self._in_transaction

    @property
    def commit_unknown(self) -> bool:
        return self._commit_unknown

    @property
    def transaction_unknown(self) -> bool:
        return self._transaction_unknown

    @property
    def request_count(self) -> int:
        return self._requests

    @property
    def transport_request_count(self) -> int | None:
        """Exact HTTP requests (including close) sent by the Hrana transport."""
        if isinstance(self._connection, HranaHttpConnection):
            return self._connection.request_count
        return None

    @property
    def transport_server_closures(self) -> int | None:
        """Streams the server closed outside a transaction (each replaced by a new one)."""
        if isinstance(self._connection, HranaHttpConnection):
            return self._connection.server_closures
        return None

    def _ensure_usable(self) -> None:
        if self._terminal_error is not None:
            raise SafeError(self._terminal_error)
        if self._closed:
            raise SafeError("remote_connection_closed")

    def _stop(self, code: str) -> None:
        self._terminal_error = code
        self._commit_unknown = code == "remote_commit_unknown"
        self._transaction_unknown = code in {
            "remote_commit_unknown", "remote_rollback_unknown", "remote_transaction_unknown"
        }
        # This property governs Repository's automatic rollback attempt, not
        # a claim that the server has ended an uncertain transaction.
        self._in_transaction = False
        raise SafeError(code) from None

    def _check_deadline(self, command: str = "") -> None:
        if self._clock() - self._started >= self._config.max_seconds:
            if command == "COMMIT":
                self._stop("remote_commit_unknown")
            if command == "ROLLBACK":
                self._stop("remote_rollback_unknown")
            if self._in_transaction:
                self._stop("remote_transaction_unknown")
            self._stop("remote_time_limit")

    def _consume(self, command: str, ends: bool = False) -> None:
        self._ensure_usable()
        self._check_deadline()
        # BEGIN and transaction-body statements (ROLLBACK TO included) must
        # leave one slot for COMMIT or ROLLBACK. Failed dispatches count, and
        # no rollback bypasses the cap.
        reserve = int(command == "BEGIN" or (self._in_transaction and not ends))
        if self._requests + 1 + reserve > self._config.max_requests:
            raise SafeError("remote_request_limit")
        self._requests += 1

    def _client_failure(self, command: str, code: str, stream_lost: str | None = None) -> None:
        if command == "COMMIT":
            self._stop("remote_commit_unknown")
        if command == "ROLLBACK":
            self._stop("remote_rollback_unknown")
        if command == "BEGIN":
            self._stop("remote_transaction_unknown")
        if stream_lost is not None:
            # The Hrana stream (and any server transaction on it) is gone or
            # unknown: never send cleanup SQL on a replacement stream.
            self._stop("remote_transaction_unknown" if self._in_transaction else stream_lost)
        raise SafeError(code) from None

    def _result_call(self, operation: Callable[[], Any], command: str) -> Any:
        self._ensure_usable()
        self._check_deadline(command)
        try:
            value = operation()
        except BaseException:
            # A client-raised SafeError is still untrusted; never pass it on.
            self._client_failure(command, "remote_result_failed")
        self._check_deadline(command)
        return value

    def execute(self, statement: str, parameters: Any = ()) -> CompatResult:
        self._ensure_usable()
        if not isinstance(statement, str) or not statement.strip():
            raise SafeError("invalid_remote_operation")
        command = statement.lstrip().split(None, 1)[0].rstrip(";").upper()
        remote = isinstance(self._connection, HranaHttpConnection)
        if remote and command == "BEGIN":
            return self._begin(statement)
        completion = _COMPLETION.match(statement)
        ends = completion is not None and completion.group(1).upper() == command
        self._consume(command, ends)
        try:
            if remote:
                # The server may close the stream only when no transaction is
                # open after this statement; anywhere else that is terminal.
                # Other transaction control (SAVEPOINT, END, ROLLBACK TO...)
                # always holds it.
                keyword = sql_command(statement)
                hold = not ends and (self._in_transaction or keyword in TRANSACTION_CONTROL)
                cursor = self._connection.execute(statement, parameters, hold_stream=hold)
            else:
                cursor = self._connection.execute(statement, parameters)
        except HranaTransportError as error:
            # Fixed transport codes are safe to keep; nothing else is.
            self._client_failure(command, "remote_operation_failed", error.code)
        except BaseException:
            self._client_failure(command, "remote_operation_failed")
        if command == "BEGIN":
            self._in_transaction = True
        elif ends:
            self._in_transaction = False
        self._check_deadline(command)
        return CompatResult(cursor, self, command)

    def _begin(self, statement: str) -> None:
        """BEGIN over Hrana: one fixed batch sets and reads ``foreign_keys`` on
        the transaction's own stream. Failure handling matches ``execute``;
        without enforcement the transaction is rolled back before any write."""
        self._consume("BEGIN")
        enabled = None
        try:
            enabled = self._connection.begin(statement)
        except HranaTransportError as error:
            self._client_failure("BEGIN", "remote_operation_failed", error.code)
        except BaseException:
            self._client_failure("BEGIN", "remote_operation_failed")
        self._in_transaction = True
        self._check_deadline("BEGIN")
        if enabled != 1:
            self.execute("ROLLBACK")
            self._stop("foreign_keys_unavailable")

    def foreign_keys_enabled(self) -> bool:
        """Enable and check ``foreign_keys``; over Hrana as one request on one stream."""
        if not isinstance(self._connection, HranaHttpConnection):
            self.execute("PRAGMA foreign_keys = ON")
            enabled = self.execute("PRAGMA foreign_keys").fetchone()
            return enabled is not None and enabled[0] == 1
        self._consume("PRAGMA")
        enabled = None
        try:
            enabled = self._connection.foreign_keys()
        except HranaTransportError as error:
            self._client_failure("PRAGMA", "remote_operation_failed", error.code)
        except BaseException:
            self._client_failure("PRAGMA", "remote_operation_failed")
        self._check_deadline("PRAGMA")
        return enabled == 1

    def batch(self, statements: Sequence[tuple[str, Sequence[Any]]]) -> list[list[CompatRow]]:
        """Run statements in order, fail-stop, and return each statement's rows.

        Over Hrana each bounded chunk is one conditional batch request on the
        session stream, charged and deadline-checked like one statement (and,
        inside a transaction, leaving the termination slot). Every failure is
        classified exactly as for ``execute``. Writes are accepted only inside a
        transaction, so a multi-request batch is still one atomic unit; offline
        doubles run the same statements one by one.
        """
        self._ensure_usable()
        items = list(statements) if isinstance(statements, (list, tuple)) else []
        if not items or any(not isinstance(item, tuple) or len(item) != 2 or not isinstance(item[0], str)
                            for item in items):
            raise SafeError("invalid_remote_operation")
        commands = [sql_command(statement) for statement, _parameters in items]
        if (any(command in TRANSACTION_CONTROL for command in commands)
                or (not self._in_transaction and any(command not in READ_COMMANDS for command in commands))):
            raise SafeError("invalid_remote_operation")
        if not isinstance(self._connection, HranaHttpConnection):
            results = []
            for (statement, parameters), command in zip(items, commands):
                result = self.execute(statement, parameters)
                # Only reads return rows; native libsql cursors refuse fetches after writes.
                results.append(result.fetchall() if command in READ_COMMANDS else [])
            return results
        rows: list[list[CompatRow]] = []
        for chunk in batch_chunks(items, in_transaction=self._in_transaction):  # Sizes refused before sending.
            self._consume("BATCH")
            try:
                cursors = self._connection.batch(chunk, in_transaction=self._in_transaction)
            except HranaTransportError as error:
                self._client_failure("BATCH", "remote_operation_failed", error.code)
            except BaseException:
                self._client_failure("BATCH", "remote_operation_failed")
            self._check_deadline("BATCH")
            rows.extend(CompatResult(cursor, self, "BATCH").fetchall() for cursor in cursors)
        return rows

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._connection.close()
        except BaseException:
            raise SafeError("remote_close_failed") from None


class LibsqlRepository(Repository):
    """Phase 1A repository contract over the bounded Hrana transport.

    The default transport opens no socket until the first statement. Explicit
    ``connector`` doubles are accepted only for .invalid test targets.
    """

    def __init__(
        self,
        config: Phase1BConfig,
        *,
        connector: Callable[..., Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        on_transport: Callable[[Any], None] | None = None,
    ):
        if not isinstance(config, Phase1BConfig):
            raise SafeError("invalid_remote_configuration")
        started = clock()
        if connector is None:
            connector = lambda _url, *, auth_token: HranaHttpConnection(config)  # noqa: E731
        elif not config.expected_host.endswith(".invalid"):
            raise SafeError("remote_test_double_refused")
        if clock() - started >= config.max_seconds:
            raise SafeError("remote_time_limit")
        try:
            connection = connector(config.database_url, auth_token=config.auth_token)
        except BaseException:
            raise SafeError("libsql_connection_failed") from None
        self.path = None
        self.readonly = False
        self.connection = LibsqlConnectionAdapter(connection, config, clock=clock, started=started)
        try:
            if on_transport is not None:
                on_transport(connection)
            if not self.connection.foreign_keys_enabled():
                raise SafeError("foreign_keys_unavailable")
        except BaseException:
            try:
                self.connection.close()
            except SafeError:
                pass
            raise

    def _execute_batch(self, steps):
        return self.connection.batch(steps)

    def __exit__(self, exc_type, _exc, _traceback):
        try:
            self.close()
        except SafeError:
            # Preserve the original failure, especially commit/rollback
            # uncertainty, if best-effort connection disposal also fails.
            if exc_type is None:
                raise

    @classmethod
    def from_mapping(cls, settings: Mapping[str, str], **kwargs) -> "LibsqlRepository":
        config = Phase1BConfig.from_mapping(settings)
        return cls(config, **kwargs)


@contextmanager
def open_libsql_repository(settings: Mapping[str, str], **kwargs) -> Iterator[LibsqlRepository]:
    with LibsqlRepository.from_mapping(settings, **kwargs) as repository:
        yield repository
