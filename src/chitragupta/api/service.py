"""Request-scoped storage; remote operations serialize and stop after uncertainty."""
from pathlib import Path
import sqlite3
import threading

from ..contracts import SafeError
from ..dev_database import open_library
from .errors import ApiError, STATUS
from .security import Sessions

READS = {"list_items", "search_items", "get_item", "list_revisions", "get_revision", "get_provenance",
         "list_imports", "get_import", "preview_erasure", "preview_import"}


def safe_failure(error):
    if isinstance(error, SafeError):
        if error.code.startswith(("remote_", "libsql_")) or error.code == "foreign_keys_unavailable":
            return ApiError("database_unavailable")
        if error.code in STATUS:
            return ApiError(error.code)
        if error.code in {"invalid_database_schema", "unknown_schema_version", "migration_checksum_mismatch", "migration_history_gap",
                          "database_not_private", "unsafe_database_path", "library_repository_required"}:
            return ApiError("database_unavailable")
        if error.code in {"duplicate_json_key", "nonfinite_number", "input_too_deep"}:
            return ApiError("invalid_json")
    if isinstance(error, sqlite3.Error):
        return ApiError("database_unavailable")
    return ApiError("internal_error")


class LocalService:
    def __init__(self, settings, *, sessions=None):
        self.settings = settings
        self.sessions = sessions or Sessions(settings)
        self.write_lock = threading.RLock()
        self.import_lock = threading.Lock()
        self.epoch = 0
        self.remote_stopped = False

    def bind(self, request):
        return BoundService(self, request)

    def call(self, request, operation, **arguments):
        if self.settings.backend == "turso":
            # A later request must not reconnect after an uncertain mutation.
            with self.write_lock:
                return self._call(request, operation, **arguments)
        return self._call(request, operation, **arguments)

    def _call(self, request, operation, **arguments):
        if operation in ("create_session", "get_session", "delete_session"):
            raise ApiError("internal_error")  # Cookie handling stays in the thin HTTP routes.
        try:
            if self.remote_stopped:
                raise ApiError("database_unavailable")
            if operation == "health":
                with open_library(self.settings, readonly=True) as repository:
                    try:
                        repository.verify()
                    except SafeError as error:
                        if error.code == "migration_required":
                            return {"status": "migration_required"}
                        raise
                return {"status": "ok"}
            owner = request.state.session.owner
            if owner != self.settings.owner_id:
                raise ApiError("unauthenticated")
            if operation in READS:
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    method = "list_items" if operation == "search_items" else operation
                    return getattr(repository, method)(owner, **arguments)
            with self.write_lock:
                if operation == "commit_import" and request.state.epoch != self.epoch:
                    raise ApiError("import_in_progress")
                if operation == "erase_library":
                    # Invalidate already-received uploads even if erasure later fails closed.
                    self.epoch += 1
                # Never create a DB from an HTTP request. Only explicit CLI migration may do so.
                if self.settings.backend == "local" and not Path(self.settings.database).is_file():
                    raise ApiError("database_unavailable")
                with open_library(self.settings) as repository:
                    repository.verify()
                    if operation in ("commit_import", "set_removed"):
                        arguments["collection"] = self.settings.collection
                    if operation not in {"commit_import", "set_removed", "update_annotation", "select_current_revision", "erase_library"}:
                        raise ApiError("internal_error")
                    return getattr(repository, operation)(owner, **arguments)
        except (SafeError, sqlite3.Error) as error:
            if self.settings.backend == "turso" and isinstance(error, SafeError) and error.code in {
                "remote_commit_unknown", "remote_rollback_unknown", "remote_transaction_unknown"}:
                self.remote_stopped = True
            raise safe_failure(error) from None


class BoundService:
    def __init__(self, service, request):
        self.service, self.request = service, request

    def call(self, operation, **arguments):
        body = arguments.pop("body", None)
        if body is not None:
            if operation == "update_annotation":
                arguments["body"] = body.model_dump()
            else:
                arguments.update(body.model_dump())
        return self.service.call(self.request, operation, **arguments)
