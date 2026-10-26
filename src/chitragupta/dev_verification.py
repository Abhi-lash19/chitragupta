"""One explicit, aggregate-only Dev verification. Never run at API startup."""
import json
from pathlib import Path
import sqlite3

from .contracts import SafeError
from .dev_database import load_dev_config, TursoLibraryRepository
from .ingestion import parse_export_bytes
from .storage import migration_files, statements


RECEIPT = Path(__file__).resolve().parents[2] / "tmp" / "dev-db-verification.json"


def schema_for(count):
    """Expected schema from unchanged accepted migrations, using no persistent data."""
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE TABLE schema_migrations (version TEXT NOT NULL PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)")
        for _name, script in migration_files(library=True)[:count]:
            for sql in statements(script):
                connection.execute(sql)
        return {(r[0], r[1]): r[2] for r in connection.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
    finally:
        connection.close()


def preflight(repo):
    """Read metadata and counts only. Refuse ambiguous history and populated upgrades."""
    connection = repo.connection
    connection.execute("BEGIN")
    try:
        schema = {(r[0], r[1]): r[2] for r in connection.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if not schema:
            return {"applied": 0, "items": 0, "runs": 0, "empty": True}
        if ("table", "schema_migrations") not in schema:
            raise SafeError("dev_schema_unrecognized")
        expected, applied = repo._verify(migration_files(library=True))
        if schema != schema_for(len(applied)):
            raise SafeError("dev_schema_mismatch")
        counts = repo._batch([("SELECT count(*) FROM items", ()), ("SELECT count(*) FROM import_runs", ())])
        items, runs = counts[0][0][0], counts[1][0][0]
        if len(applied) < len(expected) and (items or runs):
            raise SafeError("dev_populated_upgrade_requires_backup")
        return {"applied": len(applied), "items": items, "runs": runs, "empty": False}
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")


def verify_dev(repo, report):
    """Exactly one synthetic item, one note; retain under a distinct run owner."""
    before = preflight(repo)
    report["preflight"] = before
    if before["applied"] != len(migration_files(library=True)):
        repo.migrate()
    report["schema_ready"] = True
    owner = "dev-check:" + repo.connection._config.run_id
    report["synthetic_owner"] = owner
    # No owner data is read; collision refusal before any application write.
    if repo.connection.execute("SELECT 1 FROM collections WHERE owner_id=? LIMIT 1", (owner,)).fetchone():
        raise SafeError("dev_owner_collision")
    raw = json.dumps({"generatedAt": "2026-10-21T00:00:00Z", "count": 1,
        "tweets": [{"id": "990000000000000001", "text": "Invented devcheckquasar evidence",
                       "url": "https://x.com/invented/status/990000000000000001"}]}).encode()
    source = parse_export_bytes(raw)
    if len(source.records) != 1 or source.records[0].item is None:
        raise SafeError("dev_fixture_invalid")
    result = repo.commit_export(source, owner_id=owner)
    if result.status != "completed":
        raise SafeError("dev_verification_failed")
    report["synthetic_import"] = "completed"
    item = repo.connection.execute("SELECT id FROM items WHERE owner_id=?", (owner,)).fetchone()[0]
    note = repo.update_annotation(owner, item, {"note": "Invented development verification note"}, 0)
    if note["version"] != 1:
        raise SafeError("dev_verification_failed")
    report["note"] = "persisted"
    detail = repo.get_item(owner, item)
    if detail["text"] != "Invented devcheckquasar evidence" or detail["annotation"]["note"] != note["note"]:
        raise SafeError("dev_verification_failed")
    if repo.list_items(owner, q="devcheckquasar")["total"] != 1:
        raise SafeError("dev_verification_failed")
    if len(repo.get_provenance(owner, item)["observations"]) != 1:
        raise SafeError("dev_verification_failed")
    with repo.snapshot():
        checks = repo._batch([("SELECT count(*) FROM items", ()), ("SELECT count(*) FROM import_runs", ()),
                             ("PRAGMA foreign_key_check", ()), ("PRAGMA integrity_check", ())])
    if (checks[0][0][0] != before["items"] + 1 or checks[1][0][0] != before["runs"] + 1
            or checks[2] or [r[0] for r in checks[3]] != ["ok"]):
        raise SafeError("dev_unexpected_mutation")
    repo.verify()
    report["checks"] = ["detail", "search", "provenance", "foreign_keys", "integrity", "migration_ledger", "aggregate_delta"]
    report["synthetic_data_retained"] = True


def run_verification():
    # One shared transport for preflight, migrations, checks and close: no reset,
    # reconnection budget or retry can multiply the 100-request approval.
    config = load_dev_config(max_requests=100)
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    report = {"status": "started", "request_limit": 100, "requests": 0}
    try:
        with RECEIPT.open("x", encoding="utf-8") as stream:
            json.dump(report, stream)
    except FileExistsError:
        raise SafeError("dev_verification_already_attempted") from None
    transports = []
    repo = None
    try:
        repo = TursoLibraryRepository(config, on_transport=transports.append)
        verify_dev(repo, report)
        report["status"] = "PASS"
    except SafeError as error:
        report.update(status="BLOCKED", error=error.code)
    except Exception:
        report.update(status="BLOCKED", error="dev_verification_failed")
    finally:
        if repo is not None:
            try:
                repo.close()
            except SafeError:
                report.update(status="BLOCKED", error="remote_close_failed")
        report["requests"] = sum(transport.request_count for transport in transports)
        RECEIPT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
