"""Explicit local operations; only `serve` prints an ephemeral launch token."""
import argparse
import getpass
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
    secret = commands.add_parser("set-passphrase", help="Set or change the owner passphrase (asked twice, never shown); "
                                 "signs out every session.")
    secret.add_argument("--database", required=True)
    secret.add_argument("--owner", default="local")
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
    # No provider unless chosen: "fake" is the offline, visibly labelled stand-in and must be explicit.
    # "openrouter" only lets a policy name the pinned route; serve never dispatches or reads the key.
    serve.add_argument("--learning-provider", choices=["disabled", "fake", "openrouter"], default="disabled")
    serve.add_argument("--research-fetch", choices=["disabled", "enabled"], default="disabled")
    # Learn answers the owner's explicit questions about one post with Sarvam. Nothing is sent until the
    # ignored key file holds SARVAM_API_KEY and SARVAM_DATA_RETENTION=none, and the owner asks a question.
    serve.add_argument("--learn", choices=["disabled", "sarvam"], default="sarvam")
    commands.add_parser("verify-dev", help="One approved Dev preflight/migration/synthetic check, at most 100 HTTP requests.")
    status = commands.add_parser("learning-status", help="Read-only routine-learning coverage, holds and policy state.")
    status.add_argument("--database", required=True)
    status.add_argument("--owner", default="local")
    reconcile = commands.add_parser("learning-reconcile", help="Queue at most --limit current items lacking routine work.")
    reconcile.add_argument("--database", required=True)
    reconcile.add_argument("--owner", default="local")
    reconcile.add_argument("--limit", type=int, required=True)
    run = commands.add_parser("learning-run", help="One explicit, finite single-worker run; no schedule or resume.")
    run.add_argument("--database")
    run.add_argument("--backend", choices=["local", "turso"], default="local")
    run.add_argument("--owner", default="local")
    run.add_argument("--max-jobs", type=int, required=True)
    run.add_argument("--max-seconds", type=int, required=True)
    run.add_argument("--provider", required=True,
                     help="'fake' (offline) or 'openrouter' (pinned zero-price route only; refused until pinned).")
    run.add_argument("--work", choices=["cards", "workflows", "drafts"], default="cards",
                     help="'cards' (routine cards/categories), 'workflows' (queued lesson, tutor and memory runs) or "
                          "'drafts' (queued research drafts); the last two use the fake provider only.")
    run.add_argument("--diagnostic-log", metavar="PATH",
                     help="Opt-in JSON-lines provider diagnostics under the ignored tmp/ directory (fixed fields only; "
                          "never prompts, content, responses or keys).")
    return result


def learning(args):
    """Explicit local learning commands. Output is counts/states only, never source text."""
    from .learning import jobs, worker
    if args.command == "learning-run":
        if args.backend != "local":
            raise SafeError("remote_learning_not_authorized")
        if args.provider not in ("fake", "openrouter"):
            raise SafeError("provider_not_verified")
        if args.work != "cards" and args.provider != "fake":
            raise SafeError("provider_not_verified")   # no real route is approved for lessons, tutor, memory or drafts
        if not (1 <= args.max_jobs <= worker.MAX_JOBS and 1 <= args.max_seconds <= worker.MAX_SECONDS):
            raise SafeError("invalid_arguments")
    if args.command == "learning-reconcile" and not 1 <= args.limit <= jobs.MAX_BATCH:
        raise SafeError("invalid_arguments")
    if args.database is None:
        raise SafeError("database_required")
    if not local_path(args.database).exists():
        raise SafeError("database_not_found")   # never create a database here
    readonly = args.command == "learning-status"
    with Repository(args.database, readonly=readonly) as repository:
        repository.verify()                     # never migrates implicitly
        if args.command == "learning-status":
            return jobs.coverage(repository, args.owner), 0
        if args.command == "learning-reconcile":
            return jobs.reconcile(repository, args.owner, limit=args.limit), 0
        extra = {"provider": args.provider, "fake": args.provider == "fake", "work": args.work}
        from .learning.diagnostics import log_under_tmp
        log = log_under_tmp(args.diagnostic_log) if args.diagnostic_log else None
        if args.provider == "fake":
            from .learning.providers import fake_provider
            provider = fake_provider(log=log) if log else fake_provider()
        else:
            # Pin, policy, isolation preflight and key file are checked locally before the one catalog request.
            from .learning import openrouter
            if openrouter.PINNED_ROUTE is None:
                raise SafeError("provider_not_verified")
            policy = jobs.usable_policy(repository, args.owner, jobs.utcnow())
            if policy is None or policy["provider"] != "openrouter":
                raise SafeError("policy_required")
            provider, evidence = openrouter.activate(at=jobs.utcnow(), log=log)
            extra["route_evidence"] = evidence.digest
        try:
            # Same finite single-worker contract for both: claim, recheck policy/budget, reserve, dispatch, fence.
            bounds = {"max_jobs": args.max_jobs, "max_seconds": args.max_seconds}
            if args.work == "cards":
                summary = worker.run(repository, args.owner, provider, **bounds)
            else:
                summary = worker.run_workflows(repository, args.owner, provider, drafts=args.work == "drafts", **bounds)
        finally:
            provider.close()
        return summary | extra, 0


def set_passphrase(args) -> dict:
    """D-83: store the owner passphrase as a scrypt hash (never echoed or printed) and revoke all sessions."""
    from . import access
    context_value(args.owner)
    if not local_path(args.database).exists():
        raise SafeError("database_not_found")       # never create a database here
    first = getpass.getpass(f"New passphrase ({access.MIN_CHARS}+ characters): ")
    if getpass.getpass("Repeat it: ") != first:
        raise SafeError("passphrase_mismatch")
    with Repository(args.database) as repository:
        repository.verify()                         # never migrates implicitly
        access.set_passphrase(repository, args.owner, first)
    return {"status": "passphrase_set", "sessions": "signed_out"}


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
                            backend=args.backend, remote=remote, learning_provider=args.learning_provider,
                            research_fetch=args.research_fetch == "enabled",
                            learn_provider=args.learn if args.backend == "local" else "disabled")
        with open_library(settings, readonly=True) as repository:
            repository.verify()
        app = create_app(settings=settings, start_background=True)
        print("One-time local launch token: " + app.state.service.sessions.launch_token, flush=True)
        print(f"Paste it at http://127.0.0.1:{settings.frontend_port}/unlock (it works once).", flush=True)
        if settings.learn_provider == "sarvam":
            learn = app.state.service.learn
            issue = learn.setup_issue()   # a fixed code only; the key is never printed
            if issue is None:
                from .learn import sarvam
                print(f"Learn: ready (Sarvam sarvam-105b, up to {sarvam.call_limit(learn.key_path)} output tokens "
                      "per call; long answers continue automatically).", flush=True)
            else:
                print(f"Learn: not set up ({issue}); see docs/learn.md. Nothing will be sent.", flush=True)
        uvicorn.run(app, host=settings.host, port=settings.port, workers=1, access_log=False,
                    proxy_headers=False, log_level="warning")
        return {"status": "stopped"}, 0
    if args.command == "migrate":
        with Repository(args.database) as repository:
            repository.migrate()
        return {"status": "completed"}, 0
    if args.command == "set-passphrase":
        return set_passphrase(args), 0
    if args.command == "reindex":
        with Repository(args.database, readonly=args.check) as repository:
            result = repository.reindex(check_only=args.check)
        return result, 2 if result["mismatches"] else 0
    context_value(args.owner)
    if args.command.startswith("learning-"):
        return learning(args)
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
