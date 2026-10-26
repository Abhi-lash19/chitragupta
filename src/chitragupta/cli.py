"""Explicit local operations; only `serve` prints an ephemeral launch token."""
import argparse
import json
import sys

from .contracts import SafeError
from .ingestion import local_path, read_export
from .planning import plan
from .storage import context_value
from .library import LibraryRepository as Repository


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        raise SafeError("invalid_arguments")


def parser():
    result = SafeParser(prog="chitragupta", description="Private local ingestion/library operations and loopback-only API.")
    commands = result.add_subparsers(dest="command", required=True)
    load = commands.add_parser("import", help="Validate/preview a local export; writes require --commit.")
    load.add_argument("file")
    load.add_argument("--database", help="Local SQLite path; required for commit.")
    load.add_argument("--commit", action="store_true")
    load.add_argument("--allow-partial", action="store_true", help="Explicitly retain quarantined rows and commit valid rows.")
    load.add_argument("--owner", default="local", help="Trusted local owner key, never derived from the file.")
    load.add_argument("--collection", default="x-bookmarks")
    cleanup = commands.add_parser("cleanup-staging", help="Preview removal of this owner's unfinished runs older than 24 hours.")
    cleanup.add_argument("--database", required=True)
    cleanup.add_argument("--owner", default="local")
    cleanup.add_argument("--commit", action="store_true")
    migrate = commands.add_parser("migrate", help="Explicitly apply local library migrations; never run by API startup.")
    migrate.add_argument("--database", required=True)
    reindex = commands.add_parser("reindex", help="Rebuild/check the local derived search index.")
    reindex.add_argument("--database", required=True)
    reindex.add_argument("--check", action="store_true")
    serve = commands.add_parser("serve", help="Run the single-process loopback API; never auto-migrates.")
    serve.add_argument("--database")
    serve.add_argument("--backend", choices=["local", "turso"], default="local")
    serve.add_argument("--owner", default="local")
    serve.add_argument("--collection", default="x-bookmarks")
    serve.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1"])
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--frontend-port", type=int, default=3000)
    commands.add_parser("verify-dev", help="One approved Dev preflight/migration/synthetic check, at most 100 HTTP requests.")
    return result


def execute(args):
    if args.command == "verify-dev":
        from .dev_verification import run_verification
        report = run_verification()
        return report, 0 if report["status"] == "PASS" else 2
    if args.command == "serve":
        from .api import create_app
        from .api.settings import Settings
        import uvicorn
        from .dev_database import load_dev_config, open_library
        if (args.backend == "local") != (args.database is not None):
            raise SafeError("invalid_configuration")
        remote = load_dev_config(max_requests=200) if args.backend == "turso" else None
        settings = Settings(args.database, args.owner, args.host, args.port, args.frontend_port, args.collection,
                            backend=args.backend, remote=remote)
        with open_library(settings, readonly=True) as repository:
            repository.verify()
        app = create_app(settings=settings)
        print("One-time local launch token: " + app.state.service.sessions.launch_token, flush=True)
        print(f"Paste it at http://127.0.0.1:{settings.frontend_port}/unlock (it works once).", flush=True)
        uvicorn.run(app, host=settings.host, port=settings.port, workers=1, access_log=False,
                    proxy_headers=False, log_level="warning")
        return {"status": "stopped"}, 0
    if args.command == "migrate":
        with Repository(args.database) as repository:
            repository.migrate()
        return {"status": "completed"}, 0
    if args.command == "reindex":
        with Repository(args.database, readonly=args.check) as repository:
            result = repository.reindex(check_only=args.check)
        return result, 2 if result["mismatches"] else 0
    context_value(args.owner)
    if args.command == "cleanup-staging":
        if not local_path(args.database).exists():
            raise SafeError("database_not_found")
        with Repository(args.database, readonly=not args.commit) as repository:
            return repository.cleanup_staging(owner_id=args.owner, commit=args.commit), 0
    context_value(args.collection)
    envelope = read_export(args.file)
    path = local_path(args.database) if args.database is not None else None
    if args.allow_partial and not args.commit:
        raise SafeError("invalid_arguments")
    if args.commit and path is None:
        raise SafeError("database_required")
    # Refusal is decided before opening a writable connection or applying migrations.
    refused = args.commit and any(r.item is None for r in envelope.records) and not args.allow_partial
    if not args.commit or refused:
        if path is not None and path.exists():
            with Repository(path, readonly=True) as repository:
                summary = repository.preview(envelope, owner_id=args.owner)
        else:
            summary = plan(envelope)[0]
        if refused:
            summary.status = "refused"
        return summary.to_dict(), 2 if refused else 0
    with Repository(path) as repository:
        repository.migrate()
        summary = repository.commit_export(envelope, owner_id=args.owner, collection=args.collection,
                                           allow_partial=args.allow_partial)
    return summary.to_dict(), 0


def main(argv=None):
    try:
        result, code = execute(parser().parse_args(argv))
        print(json.dumps(result, sort_keys=True))
        return code
    except SafeError as exc:
        print(json.dumps({"error": exc.code}), file=sys.stderr)
        return 2
    except Exception:
        # Database/decoder/OS exceptions may contain private values or filesystem paths.
        print(json.dumps({"error": "operation_failed"}), file=sys.stderr)
        return 2
