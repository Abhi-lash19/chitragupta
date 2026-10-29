"""Phase 3 Dev verification ``phase3-final-synthetic-v1`` (plan 10.3, as amended by D-70). Never run at startup.

One invocation over one bounded Hrana transport (180 requests / 600 s including close; a step starts
only while 20 requests and 30 seconds remain). The exclusive receipt in ``tmp/`` is written before any
request and never overwritten to allow a rerun.

Fixed plan (``PLAN``): read-only schema preflight -> controlled forward migration of exactly the
checksummed pending migrations (D-70 waives only the backup/restore prerequisite) -> exact schema check ->
isolated synthetic writes/reads under a fresh ``synthetic-phase3-<uuid>`` owner -> denial probes as
``synthetic-phase3-negative-<uuid>`` -> aggregate/foreign-key checks. Hrana costs per step were measured
in the loopback rehearsal; the plan is the subset that fits the unchanged 180-request bound (plan 10.3:
trim, never raise maxima). No existing-owner content is read, nothing is deleted, and no provider, search
or public URL is contacted (fake provider; injected fetch and extraction). Uncertainty stops without retry.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import time
from uuid import uuid4

from .contracts import SafeError
from .dev_database import TursoLibraryRepository, load_dev_config
from .dev_verification import schema_for
from .ingestion import parse_export_bytes
from .storage import migration_files

TASK = "phase3-final-synthetic-v1"
APPROVAL = "D-68 plan 10.3 as amended by D-70 (backup/restore prerequisite waived; Dev data disposable)"
REPO = Path(__file__).resolve().parents[2]
RECEIPT = REPO / "tmp" / f"{TASK}.json"
MAX_REQUESTS, MAX_SECONDS = 180, 600
RESERVE_REQUESTS, RESERVE_SECONDS = 20, 30
TOKEN = "devcheckphase3zircon"


def _schema(connection) -> dict:
    return {(r[0], r[1]): r[2] for r in connection.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}


def preflight(repo) -> dict:
    """Metadata and aggregate counts only; the pending list must be an exact forward suffix."""
    connection = repo.connection
    connection.execute("BEGIN")
    try:
        schema = _schema(connection)
        if ("table", "schema_migrations") not in schema:
            raise SafeError("dev_schema_unrecognized")
        migrations = migration_files(library=True)
        _, applied = repo._verify(migrations)               # unknown versions, gaps or changed checksums refuse
        if schema != schema_for(len(applied)):
            raise SafeError("dev_schema_mismatch")
        items = repo._batch([("SELECT count(*) FROM items", ())])[0][0][0]
        return {"applied": len(applied), "pending": [name for name, _ in migrations[len(applied):]], "items": items}
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")


class Run:
    def __init__(self, repo, transports, report, clock=time.monotonic):
        self.repo, self.transports, self.report, self.clock = repo, transports, report, clock
        self.started = clock()
        self.ctx: dict = {}

    @property
    def used(self) -> int:
        return sum(t.request_count for t in self.transports)

    def step(self, name):
        """Start a step only with the termination reserve intact; record its starting request count."""
        if self.used > MAX_REQUESTS - RESERVE_REQUESTS or self.clock() - self.started > MAX_SECONDS - RESERVE_SECONDS:
            raise SafeError("dev_budget_reserve_reached")
        self.report["steps"].append(name)
        self.report.setdefault("requests_before_step", {})[name] = self.used


# --- Steps ------------------------------------------------------------------------------------------

def schema(run):
    repo, report = run.repo, run.report
    before = report["preflight"] = preflight(repo)
    if before["pending"]:
        repo.migrate()                                       # exactly the checksummed pending suffix, one transaction
        report["migrated"] = before["pending"]
    repo.verify()
    if _schema(repo.connection) != schema_for(len(migration_files(library=True))):
        raise SafeError("dev_schema_mismatch")
    report["schema_ready"] = True
    suffix = uuid4().hex
    owner, negative = f"synthetic-phase3-{suffix}", f"synthetic-phase3-negative-{suffix}"
    for probe in (owner, negative):
        if repo._batch([("SELECT 1 FROM collections WHERE owner_id=? LIMIT 1", (probe,)),
                        ("SELECT 1 FROM analysis_policies WHERE owner_id=? LIMIT 1", (probe,))]) != [[], []]:
            raise SafeError("dev_owner_collision")
    run.ctx.update(owner=owner, negative=negative, items_before=before["items"], items_added=0)
    report["synthetic_owners"] = [owner, negative]


def policy(run):
    from .learning import jobs
    jobs.set_policy(run.repo, run.ctx["owner"], {
        "provider": "fake", "currency": "USD", "price_in_mtok_micros": 1_000_000, "price_out_mtok_micros": 2_000_000,
        "margin_percent": 10, "max_input_tokens": 8000, "max_output_tokens": 1500, "day_cap_micros": 10**8,
        "batch_cap_micros": 10**8, "session_cap_micros": 10**8, "day_request_cap": 20,
        "expires_at": jobs.iso(jobs.utcnow().replace(microsecond=0) + timedelta(days=1)),
        "disclose_source": True, "persist_cards": True, "persist_categories": True}, 0, allowed_providers={"fake"})


def synthetic_import(run):
    repo, owner = run.repo, run.ctx["owner"]
    rows = [{"id": "990300000000000001", "url": "https://x.com/synthetic_dev/status/990300000000000001",
             "author": "synthetic_dev", "authorName": "Synthetic Dev", "createdAt": "2026-10-30T00:00:00Z",
             "text": f"Invented {TOKEN} note. Idempotent retries reuse one key."}]
    source = parse_export_bytes(json.dumps({"generatedAt": "2026-10-30T00:00:00Z", "count": 1, "tweets": rows}).encode())
    if repo.commit_export(source, owner_id=owner).status != "completed":
        raise SafeError("dev_verification_failed")
    page = repo.list_items(owner, q=TOKEN)
    if page["total"] != 1:
        raise SafeError("dev_verification_failed")
    run.ctx.update(item=page["items"][0]["id"], items_added=1)


def fake_card(run):
    from .learning import jobs, worker
    from .learning.providers import fake_provider
    jobs.reconcile(run.repo, run.ctx["owner"], limit=1)
    provider = fake_provider()
    try:
        cards = worker.run(run.repo, run.ctx["owner"], provider, max_jobs=1, max_seconds=120)
    finally:
        provider.close()
    run.report["learning"] = cards["states"]
    if cards["states"] != {"completed": 1}:
        raise SafeError("dev_verification_failed")


def research(run):
    from .research import fetch, reports, sessions
    from .research.extract import Extract
    repo, owner = run.repo, run.ctx["owner"]
    session = sessions.create_session(repo, owner, question="How do idempotent retries work?",
                                      client_operation_id="dev-research-op-1")
    resource = sessions.add_resource(repo, owner, session["id"], url="https://example.org/synthetic-dev-check")
    sessions.set_permissions(repo, owner, session["id"], expected_version=0, grant=[
        {"action": a, "resource_id": resource["id"]} for a in ("fetch_exact_url", "save_evidence")]
        + [{"action": "save_report", "resource_id": None}])
    text = f"Invented examined {TOKEN} text for the Dev check."

    def fetcher(_url):                                       # injected: no public URL is contacted
        return fetch.FetchResult("completed", "ok", 200, "text/html", b"<p>synthetic</p>", "d" * 64,
                                 address="93.184.216.34", charset="utf-8")
    sessions.run_fetch(repo, owner, session["id"], resource["id"], fetcher=fetcher,
                       extractor=lambda *_a: Extract("Synthetic", text, False, 0, "e" * 64))
    [evidence] = sessions.get_session(repo, owner, session["id"])["evidence"]
    reports.assess(repo, owner, session["id"], claim="Retries reuse one key.", label="supported",
                   citations=[{"evidence_id": evidence["id"], "start": 0, "end": 8, "quote": text[:8]}])
    if len(reports.save_report(repo, owner, session["id"], body="Synthetic report.", expected_number=0)["versions"]) != 1:
        raise SafeError("dev_verification_failed")
    run.ctx["session"] = session["id"]


def plan_draft(run):
    from . import action_plans
    from .learning import assist, worker
    from .learning.providers import fake_provider
    repo, owner = run.repo, run.ctx["owner"]
    plan = action_plans.create_plan(repo, owner, body={"goal": "Try idempotent retries"},
                                    client_operation_id="dev-plan-op-1")
    queued = assist.queue(repo, owner, "plan", plan["id"], client_operation_id="dev-draft-op-1")
    provider = fake_provider()
    try:
        drafts = worker.run_workflows(repo, owner, provider, max_jobs=1, max_seconds=60, drafts=True)
    finally:
        provider.close()
    adopted = assist.adopt(repo, owner, queued["run_id"], expected_version=1)
    if drafts["states"] != {"completed": 1} or adopted["versions"][-1]["author"] != "model":
        raise SafeError("dev_verification_failed")
    run.ctx["plan"] = plan["id"]


def denial(run):
    from . import action_plans
    from .research import sessions
    repo, negative, ctx = run.repo, run.ctx["negative"], run.ctx
    reads = []
    if "item" in ctx:
        reads.append(lambda: repo.get_item(negative, ctx["item"]))
    if "plan" in ctx:
        reads.append(lambda: action_plans.get_plan(repo, negative, ctx["plan"]))
    if "session" in ctx:
        reads.append(lambda: sessions.get_session(repo, negative, ctx["session"]))
    for read in reads:
        try:
            read()
        except SafeError as error:
            if error.code != "not_found":
                raise
        else:
            raise SafeError("dev_isolation_failed")
    if repo._batch([("SELECT count(*) FROM items WHERE owner_id=?", (negative,))])[0][0][0]:
        raise SafeError("dev_isolation_failed")


def aggregate(run):
    repo, ctx = run.repo, run.ctx
    with repo.snapshot():
        counts = repo._batch([("SELECT count(*) FROM items", ()),
                              ("SELECT count(*) FROM items WHERE owner_id=?", (ctx["owner"],)),
                              ("PRAGMA foreign_key_check", ())])
    if counts[0][0][0] != ctx["items_before"] + ctx["items_added"] or counts[1][0][0] != ctx["items_added"] \
            or counts[2]:
        raise SafeError("dev_unexpected_mutation")
    repo.verify()
    run.report["synthetic_data_retained"] = True


STEPS = {"schema": schema, "policy": policy, "synthetic_import": synthetic_import, "fake_card": fake_card,
         "research": research, "plan_draft": plan_draft, "denial": denial, "aggregate": aggregate}
# The live plan: the subset that fits 180 requests in the rehearsal (see docs/phase3-dev-verification.md).
PLAN = ("schema", "policy", "plan_draft", "denial", "aggregate")


def verify(run: Run, plan=PLAN) -> None:
    for name in plan:
        run.step(name)
        STEPS[name](run)
    run.report["checks"] = list(plan)


def run_verification(*, clock=time.monotonic, plan=PLAN) -> dict:
    config = load_dev_config(max_requests=MAX_REQUESTS, max_seconds=MAX_SECONDS)
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    report = {"task": TASK, "approval": APPROVAL, "status": "started", "request_limit": MAX_REQUESTS,
              "second_limit": MAX_SECONDS, "requests": 0, "plan": list(plan), "steps": [],
              "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    try:
        with RECEIPT.open("x", encoding="utf-8") as stream:   # exclusive: a receipt is never reused
            json.dump(report, stream)
    except FileExistsError:
        raise SafeError("dev_verification_already_attempted") from None
    transports, repo, run = [], None, None
    try:
        repo = TursoLibraryRepository(config, on_transport=transports.append)
        run = Run(repo, transports, report, clock)
        verify(run, plan)
        report["status"] = "PASS"
    except SafeError as error:
        report.update(status="BLOCKED", error=error.code)
    except Exception as error:   # noqa: BLE001 - the receipt records a fixed code, never a message
        report.update(status="BLOCKED", error="dev_verification_failed", error_type=type(error).__name__)
    finally:
        if repo is not None:
            try:
                repo.close()
            except SafeError:
                report.update(status="BLOCKED", error="remote_close_failed")
        report["requests"] = sum(t.request_count for t in transports)
        report["seconds"] = round(clock() - run.started, 1) if run else None
        RECEIPT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
