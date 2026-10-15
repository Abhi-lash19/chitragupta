"""Explicit local operations and aggregate-only JSON output."""
import argparse
import json
import sys

from .contracts import SafeError
from .ingestion import local_path, read_export
from .planning import plan
from .storage import Repository, context_value


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        raise SafeError("invalid_arguments")


def parser():
    result = SafeParser(prog="chitragupta", description="Offline private JSON ingestion; no network operations.")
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
    return result


def execute(args):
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
