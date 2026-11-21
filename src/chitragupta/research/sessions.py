"""Research sessions, exact-URL resources, the permission ledger and approved fetches (plan M5).

A session is one explicit question with a finite lifetime (24 hours). Resources are exact URLs the
user supplied (optionally from a saved item) or a redirect target reported by an approved fetch; none
is fetched automatically. A permission binds owner, session, action, resource and *versions*: a changed
question or resource silently invalidates earlier approvals. Approvals expire with the session.
Revocation is checked before dispatch and again at commit: a fetch that raced a revocation is recorded
but its text is not saved. Discovery stays manual: no search adapter is configured (plan M5 search
selection), so no query ever leaves the application.
"""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from ..contracts import SafeError
from ..library import identifier
from ..learning.jobs import iso, parse_iso, utcnow
from . import extract as extraction, fetch as fetching

SESSION_HOURS = 24
MAX_RESOURCES = 50
MAX_HOPS = 3
ACTIONS = ("disclose_search_query", "fetch_exact_url", "disclose_evidence_to_model", "save_evidence", "save_report")
RESOURCE_ACTIONS = frozenset({"fetch_exact_url", "disclose_evidence_to_model", "save_evidence"})


def _text(value, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise SafeError("invalid_request")
    return value.strip()


def _session(repo, owner, session_id, *, at=None, open_only=False):
    rows = repo._batch([("SELECT * FROM research_sessions WHERE owner_id=? AND id=?",
                         (owner, identifier(session_id)))])[0]
    if not rows:
        raise SafeError("not_found")
    session = rows[0]
    if open_only and (session["state"] != "open" or parse_iso(session["expires_at"]) <= (at or utcnow())):
        raise SafeError("session_closed")
    return session


def _resource(repo, owner, session_id, resource_id):
    rows = repo._batch([("SELECT * FROM research_resources WHERE owner_id=? AND session_id=? AND id=?",
                         (owner, session_id, identifier(resource_id)))])[0]
    if not rows:
        raise SafeError("not_found")
    return rows[0]


def _check_anchor(repo, owner, item_id):
    """A session may start from a saved X post or a saved GitHub repository of this owner."""
    rows = repo._batch([("SELECT namespace FROM items WHERE owner_id=? AND id=?", (owner, item_id))])[0]
    if rows and rows[0][0] == "github":
        if not repo._batch([("SELECT 1 FROM github_repos WHERE owner_id=? AND item_id=?", (owner, item_id))])[0]:
            raise SafeError("not_found")
        return
    repo.get_item(owner, item_id)


def source_refs(repo, owner, session_id, *, require_current=False):
    from ..organize import store
    from .assist import anchor_summary
    live = store.visible(repo, owner)
    rows = repo._batch([("SELECT item_id, revision FROM research_source_refs WHERE owner_id=? AND session_id=? "
                         "ORDER BY ordinal", (owner, session_id))])[0]
    out = []
    for r in rows:
        current = live.get(r["item_id"]) == r["revision"]
        if require_current and not current:
            raise SafeError("stale_input")
        summary = anchor_summary(repo, owner, r["item_id"]) if current else None
        out.append({"item_id": r["item_id"], "revision": r["revision"], "current": current,
                    "label": summary["label"] if summary else "Changed or removed source",
                    "source": summary["source"] if summary else "x"})
    return out


def selected_context(repo, owner, session_id):
    from .assist import anchor_context
    return [{"reference": f"K{n+1}", "item_id": s["item_id"], "revision": s["revision"],
             "evidence_status": "internal saved source; not external verification",
             "source": anchor_context(repo, owner, s["item_id"])}
            for n, s in enumerate(source_refs(repo, owner, session_id, require_current=True))]


def create_session(repo, owner, *, question, client_operation_id, anchor_item_id=None, sources=(), at=None) -> dict:
    at = at or utcnow()
    question = _text(question, 1000)
    sources = [dict(s) for s in sources]
    if len(sources) > 8 or len({s.get("item_id") for s in sources}) != len(sources):
        raise SafeError("invalid_request")
    with repo.transaction():
        prior = repo._batch([("SELECT * FROM research_sessions WHERE owner_id=? AND client_operation_id=?",
                              (owner, client_operation_id))])[0]
        if prior:
            if prior[0]["question"] != question or prior[0]["anchor_item_id"] != anchor_item_id:
                raise SafeError("idempotency_conflict")
            previous = [{"item_id": s["item_id"], "revision": s["revision"]}
                        for s in source_refs(repo, owner, prior[0]["id"])]
            if previous != sources:
                raise SafeError("idempotency_conflict")
            return get_session(repo, owner, prior[0]["id"], at=at)
        if anchor_item_id is not None:
            _check_anchor(repo, owner, identifier(anchor_item_id))    # not_found for another owner's item
        from ..organize import store
        live = store.visible(repo, owner)
        for s in sources:
            if identifier(s.get("item_id")) not in live:
                raise SafeError("not_found")
            if live[s["item_id"]] != s.get("revision"):
                raise SafeError("stale_input")
        if sources and anchor_item_id != sources[0]["item_id"]:
            raise SafeError("invalid_request")
        session_id = uuid4().hex
        repo._batch([("INSERT INTO research_sessions VALUES (?,?,?,?,1,0,'open',?,?,?,?)",
                      (owner, session_id, question, anchor_item_id, iso(at + timedelta(hours=SESSION_HOURS)),
                       client_operation_id, iso(at), iso(at)))])
        repo._batch([("INSERT INTO research_source_refs VALUES (?,?,?,?,?)",
                      (owner, session_id, n, s["item_id"], s["revision"])) for n, s in enumerate(sources)])
        return get_session(repo, owner, session_id, at=at)


def update_question(repo, owner, session_id, *, question, expected_version, at=None) -> dict:
    """A new question version invalidates every earlier approval (they bind the old version)."""
    at = at or utcnow()
    question = _text(question, 1000)
    with repo.transaction():
        session = _session(repo, owner, session_id, at=at, open_only=True)
        if session["question_version"] != expected_version:
            raise SafeError("version_mismatch")
        repo._batch([("UPDATE research_sessions SET question=?, question_version=question_version+1, updated_at=? "
                      "WHERE owner_id=? AND id=?", (question, iso(at), owner, session["id"]))])
        return get_session(repo, owner, session["id"], at=at)


def close_session(repo, owner, session_id, *, at=None) -> dict:
    at = at or utcnow()
    with repo.transaction():
        session = _session(repo, owner, session_id)
        repo._batch([("UPDATE research_sessions SET state='closed', updated_at=? WHERE owner_id=? AND id=?",
                      (iso(at), owner, session["id"])),
                     ("UPDATE research_permissions SET revoked_at=? WHERE owner_id=? AND session_id=? "
                      "AND revoked_at IS NULL", (iso(at), owner, session["id"]))])
        return get_session(repo, owner, session["id"], at=at)


def add_resource(repo, owner, session_id, *, url, item_id=None, at=None) -> dict:
    """Propose one exact URL. From a saved item it must be that item's own URL or one of its links."""
    at = at or utcnow()
    target = fetching.parse_target(url)     # url_invalid / url_port_refused before anything is stored
    with repo.transaction():
        session = _session(repo, owner, session_id, at=at, open_only=True)
        origin = "user"
        if item_id is not None:
            item = repo.get_item(owner, identifier(item_id))
            links = {item.get("canonical_url"), item.get("source_url")} | {
                link.get("url") for link in (item.get("links") or []) if isinstance(link, dict)}
            if target.url not in links:
                raise SafeError("resource_not_in_item")
            origin = "saved_item"
        existing = repo._batch([("SELECT id FROM research_resources WHERE owner_id=? AND session_id=? AND url=?",
                                 (owner, session["id"], target.url))])[0]
        if existing:
            return _public_resource(_resource(repo, owner, session["id"], existing[0][0]))
        count = repo._batch([("SELECT count(*) FROM research_resources WHERE owner_id=? AND session_id=?",
                              (owner, session["id"]))])[0][0][0]
        if count >= MAX_RESOURCES:
            raise SafeError("too_many_resources")
        resource_id = uuid4().hex
        repo._batch([("INSERT INTO research_resources VALUES (?,?,?,?,?,NULL,0,1,?)",
                      (owner, resource_id, session["id"], target.url, origin, iso(at)))])
        return _public_resource(_resource(repo, owner, session["id"], resource_id))


def set_permissions(repo, owner, session_id, *, expected_version, grant=(), revoke=(), purpose="research",
                    at=None) -> dict:
    """Grant a displayed set of (action, resource) pairs and/or revoke permission IDs, atomically."""
    at = at or utcnow()
    purpose = _text(purpose, 64)
    with repo.transaction():
        session = _session(repo, owner, session_id, at=at, open_only=True)
        if session["permission_version"] != expected_version:
            raise SafeError("version_mismatch")
        expires = min(parse_iso(session["expires_at"]), at + timedelta(hours=SESSION_HOURS))
        steps = []
        for entry in grant:
            action, resource_id = entry.get("action"), entry.get("resource_id")
            if action not in ACTIONS or (action in RESOURCE_ACTIONS) != (resource_id is not None):
                raise SafeError("invalid_request")
            version = _resource(repo, owner, session["id"], resource_id)["version"] if resource_id else None
            steps.append(("INSERT INTO research_permissions VALUES (?,?,?,?,?,?,?,?,?,?,NULL)",
                          (owner, uuid4().hex, session["id"], action, resource_id, session["question_version"],
                           version, purpose, iso(at), iso(expires))))
        for permission_id in revoke:
            rows = repo._batch([("SELECT id FROM research_permissions WHERE owner_id=? AND session_id=? AND id=?",
                                 (owner, session["id"], identifier(permission_id)))])[0]
            if not rows:
                raise SafeError("not_found")
            steps.append(("UPDATE research_permissions SET revoked_at=? WHERE owner_id=? AND id=? AND revoked_at IS NULL",
                          (iso(at), owner, permission_id)))
        steps.append(("UPDATE research_sessions SET permission_version=permission_version+1, updated_at=? "
                      "WHERE owner_id=? AND id=?", (iso(at), owner, session["id"])))
        repo._batch(steps)
        return get_session(repo, owner, session["id"], at=at)


def active_permission(repo, owner, session, action, resource=None, *, at):
    """The newest permission still binding this exact question/resource version, or None."""
    rows = repo._batch([(
        "SELECT * FROM research_permissions WHERE owner_id=? AND session_id=? AND action=? AND revoked_at IS NULL "
        "AND expires_at>? AND question_version=? AND resource_id IS ? AND resource_version IS ? "
        "ORDER BY granted_at DESC, id LIMIT 1",
        (owner, session["id"], action, iso(at), session["question_version"],
         resource["id"] if resource else None, resource["version"] if resource else None))])[0]
    return rows[0] if rows else None


def run_fetch(repo, owner, session_id, resource_id, *, fetcher=fetching.fetch, extractor=extraction.extract,
              clock=utcnow) -> dict:
    """One approved fetch: check → dispatch outside the transaction → recheck and record."""
    prepared = fetch_prepare(repo, owner, session_id, resource_id, clock=clock)
    outcome = fetch_dispatch(prepared, fetcher=fetcher, extractor=extractor)
    return fetch_record(repo, owner, prepared, outcome, clock=clock)


def fetch_prepare(repo, owner, session_id, resource_id, *, clock=utcnow) -> dict:
    """Phase 1 (one short transaction): permission check and the 'dispatching' record."""
    at = clock()
    with repo.transaction():
        session = _session(repo, owner, session_id, at=at, open_only=True)
        resource = _resource(repo, owner, session["id"], resource_id)
        permission = active_permission(repo, owner, session, "fetch_exact_url", resource, at=at)
        if permission is None:
            raise SafeError("permission_required")
        fetch_id = uuid4().hex
        repo._batch([("INSERT INTO research_fetches VALUES (?,?,?,?,?,'dispatching','dispatching',NULL,NULL,NULL,NULL,?,NULL)",
                      (owner, fetch_id, session["id"], resource["id"], permission["id"], iso(at)))])
        wants_text = active_permission(repo, owner, session, "save_evidence", resource, at=at) is not None
    return {"session": dict(session), "resource": dict(resource), "fetch_id": fetch_id, "wants_text": wants_text}


def fetch_dispatch(prepared: dict, *, fetcher=fetching.fetch, extractor=extraction.extract):
    """Phase 2 (no database access, no lock needed): the network fetch and the sandboxed extraction."""
    try:
        result = fetcher(prepared["resource"]["url"])
    except SafeError as error:
        result = fetching.FetchResult("refused", error.code)
    except Exception:   # never leave a dispatch looking clean if anything unexpected happened after sending
        result = fetching.FetchResult("uncertain", "unexpected_error")
    extracted, reason = None, result.reason
    if result.outcome == "completed" and prepared["wants_text"]:
        try:
            extracted = extractor(result.body, result.content_type, result.charset)
        except SafeError as error:
            reason = error.code
    return result, extracted, reason


def fetch_record(repo, owner, prepared: dict, outcome, *, clock=utcnow) -> dict:
    """Phase 3 (one short transaction): recheck permissions and record the fetch (and its evidence)."""
    session, resource, fetch_id = prepared["session"], prepared["resource"], prepared["fetch_id"]
    result, extracted, reason = outcome
    done = clock()
    with repo.transaction():
        session = _session(repo, owner, session["id"])
        still = (session["state"] == "open"
                 and active_permission(repo, owner, session, "fetch_exact_url", resource, at=done) is not None)
        save = (extracted is not None and extracted.text and still
                and active_permission(repo, owner, session, "save_evidence", resource, at=done) is not None)
        if extracted is not None and not save:
            reason = "revoked_before_commit" if not still else "save_not_permitted"
        steps = [("UPDATE research_fetches SET outcome=?, reason=?, status=?, content_type=?, body_digest=?, address=?, "
                  "finished_at=? WHERE owner_id=? AND id=?",
                  (result.outcome, reason[:40], result.status, result.content_type, result.digest, result.address,
                   iso(done), owner, fetch_id))]
        if save:
            steps.append(("INSERT INTO research_evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (owner, uuid4().hex, session["id"], resource["id"], fetch_id, resource["url"], iso(done),
                           result.digest, extracted.extractor, extracted.extractor_version, extracted.title,
                           extracted.text, extracted.digest, int(extracted.truncated), iso(done))))
        if result.outcome == "redirect" and result.redirect_to and still:
            steps += _redirect_steps(repo, owner, session, resource, result.redirect_to, done)
        repo._batch(steps)
        return _public_fetch(repo._batch([("SELECT * FROM research_fetches WHERE owner_id=? AND id=?",
                                           (owner, fetch_id))])[0][0])


def _redirect_steps(repo, owner, session, resource, url, at):
    """A redirect target becomes a new proposed resource (never fetched), up to three hops."""
    if resource["hop"] >= MAX_HOPS:
        return []
    try:
        target = fetching.parse_target(url)
    except SafeError:
        return []
    exists = repo._batch([("SELECT 1 FROM research_resources WHERE owner_id=? AND session_id=? AND url=?",
                           (owner, session["id"], target.url))])[0]
    if exists:
        return []
    return [("INSERT INTO research_resources VALUES (?,?,?,?,'redirect',?,?,1,?)",
             (owner, uuid4().hex, session["id"], target.url, resource["id"], resource["hop"] + 1, iso(at)))]


# --- Read model ---------------------------------------------------------------

def _public_resource(row) -> dict:
    return {"id": row["id"], "url": row["url"], "origin": row["origin"], "parent_id": row["parent_id"],
            "hop": row["hop"], "version": row["version"], "created_at": row["created_at"]}


def _public_fetch(row) -> dict:
    return {"id": row["id"], "resource_id": row["resource_id"], "outcome": row["outcome"], "reason": row["reason"],
            "status": row["status"], "content_type": row["content_type"], "body_digest": row["body_digest"],
            "started_at": row["started_at"], "finished_at": row["finished_at"]}


def get_session(repo, owner, session_id, *, at=None) -> dict:
    at = at or utcnow()
    session = _session(repo, owner, session_id)
    resources, permissions, fetches, evidence = repo._batch([
        ("SELECT * FROM research_resources WHERE owner_id=? AND session_id=? ORDER BY created_at, id",
         (owner, session["id"])),
        ("SELECT * FROM research_permissions WHERE owner_id=? AND session_id=? ORDER BY granted_at, id",
         (owner, session["id"])),
        ("SELECT * FROM research_fetches WHERE owner_id=? AND session_id=? ORDER BY started_at, id",
         (owner, session["id"])),
        ("SELECT id, resource_id, fetch_id, requested_url, retrieved_at, title, text_digest, truncated, extractor, "
         "extractor_version, length(text) AS chars FROM research_evidence WHERE owner_id=? AND session_id=? "
         "ORDER BY created_at, id", (owner, session["id"]))])
    by_id = {r["id"]: r for r in resources}

    def current(p):
        resource = by_id.get(p["resource_id"])
        return (p["revoked_at"] is None and parse_iso(p["expires_at"]) > at
                and p["question_version"] == session["question_version"]
                and (resource is None or p["resource_version"] == resource["version"]))
    open_ = session["state"] == "open" and parse_iso(session["expires_at"]) > at
    return {"id": session["id"], "question": session["question"], "anchor_item_id": session["anchor_item_id"],
            "sources": source_refs(repo, owner, session["id"]),
            "question_version": session["question_version"], "permission_version": session["permission_version"],
            "state": "open" if open_ else "closed", "expires_at": session["expires_at"],
            "created_at": session["created_at"], "updated_at": session["updated_at"],
            "resources": [_public_resource(r) for r in resources],
            "permissions": [{"id": p["id"], "action": p["action"], "resource_id": p["resource_id"],
                             "question_version": p["question_version"], "resource_version": p["resource_version"],
                             "purpose": p["purpose"], "granted_at": p["granted_at"], "expires_at": p["expires_at"],
                             "revoked_at": p["revoked_at"], "active": open_ and current(p)} for p in permissions],
            "fetches": [_public_fetch(f) for f in fetches],
            "evidence": [{"id": e["id"], "resource_id": e["resource_id"], "fetch_id": e["fetch_id"],
                          "requested_url": e["requested_url"], "retrieved_at": e["retrieved_at"], "title": e["title"],
                          "text_digest": e["text_digest"], "truncated": bool(e["truncated"]), "chars": e["chars"],
                          "extractor": f"{e['extractor']}/{e['extractor_version']}"} for e in evidence]}


def list_sessions(repo, owner, *, at=None, anchor_item_id=None) -> list[dict]:
    at = at or utcnow()
    where, args = "owner_id=?", [owner]
    if anchor_item_id is not None:
        where, args = where + " AND anchor_item_id=?", args + [identifier(anchor_item_id)]
    rows = repo._batch([("SELECT id, question, state, expires_at, updated_at, anchor_item_id FROM research_sessions "
                         f"WHERE {where} ORDER BY updated_at DESC, id LIMIT 50", tuple(args))])[0]
    return [{"id": r["id"], "question": r["question"], "updated_at": r["updated_at"], "anchor_item_id": r["anchor_item_id"],
             "state": "open" if r["state"] == "open" and parse_iso(r["expires_at"]) > at else "closed"} for r in rows]


def get_evidence(repo, owner, session_id, evidence_id) -> dict:
    session = _session(repo, owner, session_id)
    rows = repo._batch([("SELECT * FROM research_evidence WHERE owner_id=? AND session_id=? AND id=?",
                         (owner, session["id"], identifier(evidence_id)))])[0]
    if not rows:
        raise SafeError("not_found")
    e = rows[0]
    return {"id": e["id"], "resource_id": e["resource_id"], "requested_url": e["requested_url"],
            "retrieved_at": e["retrieved_at"], "body_digest": e["body_digest"], "title": e["title"], "text": e["text"],
            "text_digest": e["text_digest"], "truncated": bool(e["truncated"]),
            "extractor": f"{e['extractor']}/{e['extractor_version']}"}


def delete_evidence(repo, owner, session_id, evidence_id):
    """Explicit privacy deletion: the only way examined evidence leaves before erasure."""
    with repo.transaction():
        session = _session(repo, owner, session_id)
        repo._erasure_owner = owner
        try:
            # Assessments keep their versions; losing these citations shows them as weakened.
            deleted = repo._batch([("DELETE FROM assessment_citations WHERE owner_id=? AND evidence_id=? AND "
                                    "evidence_id IN (SELECT id FROM research_evidence WHERE owner_id=? AND session_id=?)",
                                    (owner, identifier(evidence_id), owner, session["id"])),
                                   ("DELETE FROM research_evidence WHERE owner_id=? AND session_id=? AND id=? "
                                    "RETURNING id", (owner, session["id"], identifier(evidence_id))),
                                   # model drafts may quote the deleted extract: they go too
                                   ("DELETE FROM assist_proposals WHERE owner_id=? AND kind='research_draft' "
                                    "AND parent_id=?", (owner, session["id"]))])[1]
        finally:
            repo._erasure_owner = None
        if not deleted:
            raise SafeError("not_found")
        from ..knowledge import index
        index.forget(repo, owner, "evidence", [deleted[0][0]])      # its indexed passages go with it


def delete_session(repo, owner, session_id):
    """Remove the session and everything derived from it; a fetch still in flight cannot record afterwards."""
    with repo.transaction():
        session = _session(repo, owner, session_id)
        sid = session["id"]
        from ..knowledge import index
        index.forget_session(repo, owner, sid)                       # indexed evidence and reports first
        runs = "IN (SELECT id FROM research_investigations WHERE owner_id=? AND session_id=?)"
        repo._batch([(f"DELETE FROM {table} WHERE owner_id=? AND run_id {runs}", (owner, owner, sid))
                     for table in ("research_learnings", "research_candidates", "research_queries")]
                    + [("DELETE FROM research_investigations WHERE owner_id=? AND session_id=?", (owner, sid))])
        in_session = "IN (SELECT id FROM research_assessments WHERE owner_id=? AND session_id=?)"
        versions = ("IN (SELECT v.id FROM report_versions v JOIN research_reports r ON r.owner_id=v.owner_id "
                    "AND r.id=v.report_id WHERE v.owner_id=? AND r.session_id=?)")
        repo._erasure_owner = owner
        try:
            repo._batch([
                (f"DELETE FROM report_reviews WHERE owner_id=? AND version_id {versions}", (owner, owner, sid)),
                (f"DELETE FROM report_versions WHERE owner_id=? AND id {versions}", (owner, owner, sid)),
                ("DELETE FROM research_reports WHERE owner_id=? AND session_id=?", (owner, sid)),
                (f"DELETE FROM assessment_citations WHERE owner_id=? AND assessment_id {in_session}",
                 (owner, owner, sid)),
                ("DELETE FROM research_assessments WHERE owner_id=? AND session_id=?", (owner, sid)),
                ("DELETE FROM assist_proposals WHERE owner_id=? AND kind='research_draft' AND parent_id=?", (owner, sid)),
                *((f"DELETE FROM {table} WHERE owner_id=? AND session_id=?", (owner, sid)) for table in (
                    "research_suggestions", "research_runs",
                    "research_evidence", "research_fetches", "research_permissions", "research_resources")),
                ("DELETE FROM research_sessions WHERE owner_id=? AND id=?", (owner, sid))])
        finally:
            repo._erasure_owner = None


def erase(repo, owner) -> tuple[str, ...]:
    """Owner erasure of every research row (caller arms the erasure capability)."""
    from .reports import ERASE_TABLES
    from .investigate import erase_tables
    tables = (*ERASE_TABLES, *erase_tables(), "research_source_refs", "research_suggestions", "research_runs", "research_evidence",
              "research_fetches",
              "research_permissions", "research_resources", "research_sessions")
    repo._batch([(f"DELETE FROM {table} WHERE owner_id=?", (owner,)) for table in tables])
    return tables

