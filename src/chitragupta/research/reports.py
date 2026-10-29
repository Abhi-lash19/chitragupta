"""Qualified claim assessments and durable, human-reviewed report versions (plan M6).

Citations resolve deterministically against the immutable examined extract: the quoted text must equal
the extract at the given code-point span. Snippets, model knowledge or unfetched pages cannot be cited.
Identical extracts reached through different URLs count once (``independent_extracts``): repetition is
not corroboration. Assessments and report versions are append-only; a report version records the
manifest of assessments and evidence it was written from and is saved only under ``save_report``.
"""
from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from ..contracts import SafeError
from ..library import identifier
from ..learning.jobs import iso, utcnow
from . import sessions

LABELS = ("supported", "contradicted", "qualified", "insufficient")
MAX_CITATIONS = 8


def _evidence_rows(repo, owner, session_id, ids):
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = repo._batch([(f"SELECT id, text, text_digest FROM research_evidence WHERE owner_id=? AND session_id=? "
                         f"AND id IN ({marks})", (owner, session_id, *ids))])[0]
    return {r["id"]: r for r in rows}


def assess(repo, owner, session_id, *, claim, label, citations=(), note=None, claim_key=None,
           expected_version=None, author="user", fake=False, at=None) -> dict:
    """Append one assessment version. Citations must quote examined evidence of this session exactly."""
    at = at or utcnow()
    if label not in LABELS or not isinstance(claim, str) or not 1 <= len(claim.strip()) <= 500 \
            or (note is not None and (not isinstance(note, str) or len(note) > 1000)) \
            or len(citations) > MAX_CITATIONS or (label != "insufficient" and not citations):
        raise SafeError("invalid_request")
    with repo.transaction():
        return _assess(repo, owner, session_id, claim=claim, label=label, citations=citations, note=note,
                       claim_key=claim_key, expected_version=expected_version, author=author, fake=fake, at=at)


def _assess(repo, owner, session_id, *, claim, label, citations, note, claim_key, expected_version, author, fake, at):
    """``assess`` inside the caller's transaction (also used when adopting a model draft)."""
    session = sessions._session(repo, owner, session_id)
    evidence = _evidence_rows(repo, owner, session["id"], sorted({identifier(c["evidence_id"]) for c in citations}))
    resolved = []
    for ordinal, c in enumerate(citations, 1):
        row = evidence.get(c["evidence_id"])
        start, end, quote = c.get("start"), c.get("end"), c.get("quote")
        if row is None or type(start) is not int or type(end) is not int or not 0 <= start < end <= len(row["text"]) \
                or row["text"][start:end] != quote:
            raise SafeError("citation_mismatch")
        resolved.append((ordinal, row["id"], start, end, hashlib.sha256(quote.encode("utf-8")).hexdigest()))
    if claim_key is None:
        key, version = uuid4().hex, 1
    else:
        latest = repo._batch([("SELECT max(version) FROM research_assessments WHERE owner_id=? AND session_id=? "
                               "AND claim_key=?", (owner, session["id"], identifier(claim_key)))])[0][0][0]
        if latest is None:
            raise SafeError("not_found")
        if latest != expected_version:
            raise SafeError("version_mismatch")
        key, version = claim_key, latest + 1
    assessment_id = uuid4().hex
    repo._batch([("INSERT INTO research_assessments VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (owner, assessment_id, session["id"], key, version, claim.strip(), label, note, author,
                   int(fake), len(resolved), iso(at)))]
                + [("INSERT INTO assessment_citations VALUES (?,?,?,?,?,?,?)", (owner, assessment_id, *r))
                   for r in resolved])
    return next(a for a in assessments(repo, owner, session["id"]) if a["claim_key"] == key)


def assessments(repo, owner, session_id) -> list[dict]:
    """Latest version of each claim with its citations; history depth and evidence weakening are explicit."""
    session = sessions._session(repo, owner, session_id)
    rows, cites = repo._batch([
        ("SELECT * FROM research_assessments WHERE owner_id=? AND session_id=? ORDER BY claim_key, version",
         (owner, session["id"])),
        ("SELECT c.*, e.text_digest FROM assessment_citations c JOIN research_evidence e ON e.owner_id=c.owner_id "
         "AND e.id=c.evidence_id WHERE c.owner_id=? AND c.assessment_id IN (SELECT id FROM research_assessments "
         "WHERE owner_id=? AND session_id=?) ORDER BY c.assessment_id, c.ordinal", (owner, owner, session["id"]))])
    latest = {}
    for r in rows:
        latest[r["claim_key"]] = r
    result = []
    for r in sorted(latest.values(), key=lambda r: (r["created_at"], r["id"])):
        own = [c for c in cites if c["assessment_id"] == r["id"]]
        result.append({"id": r["id"], "claim_key": r["claim_key"], "version": r["version"], "claim": r["claim"],
                       "label": r["label"], "note": r["note"], "author": r["author"], "fake": bool(r["fake"]),
                       "created_at": r["created_at"],
                       "citations": [{"evidence_id": c["evidence_id"], "start": c["start_cp"], "end": c["end_cp"],
                                      "quote_digest": c["quote_digest"]} for c in own],
                       "independent_extracts": len({c["text_digest"] for c in own}),
                       "weakened": len(own) < r["citation_count"]})
    return result


def _manifest(repo, owner, session_id) -> dict:
    current = assessments(repo, owner, session_id)
    evidence = repo._batch([("SELECT id, text_digest FROM research_evidence WHERE owner_id=? AND session_id=? "
                             "ORDER BY id", (owner, session_id))])[0]
    return {"assessments": [[a["id"], a["version"]] for a in current],
            "evidence": [[e["id"], e["text_digest"]] for e in evidence]}


def save_report(repo, owner, session_id, *, body, expected_number, author="user", fake=False, at=None) -> dict:
    """Append one report version from the current assessments/evidence; needs ``save_report``."""
    at = at or utcnow()
    if not isinstance(body, str) or not 1 <= len(body.strip()) <= 20000:
        raise SafeError("invalid_request")
    with repo.transaction():
        return _save_report(repo, owner, session_id, body=body, expected_number=expected_number, author=author,
                            fake=fake, at=at)


def _save_report(repo, owner, session_id, *, body, expected_number, author, fake, at):
    session = sessions._session(repo, owner, session_id, at=at, open_only=True)
    if sessions.active_permission(repo, owner, session, "save_report", at=at) is None:
        raise SafeError("permission_required")
    report = repo._batch([("SELECT id FROM research_reports WHERE owner_id=? AND session_id=?",
                           (owner, session["id"]))])[0]
    report_id = report[0][0] if report else uuid4().hex
    latest = repo._batch([("SELECT max(number) FROM report_versions WHERE owner_id=? AND report_id=?",
                           (owner, report_id))])[0][0][0] or 0
    if latest != expected_number:
        raise SafeError("version_mismatch")
    manifest = json.dumps(_manifest(repo, owner, session["id"]), sort_keys=True, separators=(",", ":"))
    steps = [] if report else [("INSERT INTO research_reports VALUES (?,?,?,?)",
                                (owner, report_id, session["id"], iso(at)))]
    steps.append(("INSERT INTO report_versions VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (owner, uuid4().hex, report_id, latest + 1, author, int(fake), body.strip(), manifest,
                   hashlib.sha256(manifest.encode()).hexdigest(), iso(at))))
    repo._batch(steps)
    return get_report(repo, owner, session["id"])


def review_report(repo, owner, session_id, version_id, *, decision, note=None, at=None) -> dict:
    """The human review of one version: once, immutable; it never edits the reviewed text."""
    at = at or utcnow()
    if decision not in ("accepted", "changes_requested") or (note is not None and len(note) > 1000):
        raise SafeError("invalid_request")
    with repo.transaction():
        session = sessions._session(repo, owner, session_id)
        rows = repo._batch([("SELECT v.id FROM report_versions v JOIN research_reports r ON r.owner_id=v.owner_id "
                             "AND r.id=v.report_id WHERE v.owner_id=? AND r.session_id=? AND v.id=?",
                             (owner, session["id"], identifier(version_id)))])[0]
        if not rows:
            raise SafeError("not_found")
        reviewed = repo._batch([("SELECT 1 FROM report_reviews WHERE owner_id=? AND version_id=?",
                                 (owner, version_id))])[0]
        if reviewed:
            raise SafeError("invalid_state")
        repo._batch([("INSERT INTO report_reviews VALUES (?,?,?,?,?)", (owner, version_id, decision, note, iso(at)))])
        return get_report(repo, owner, session["id"])


def get_report(repo, owner, session_id) -> dict:
    session = sessions._session(repo, owner, session_id)
    versions = repo._batch([(
        "SELECT v.*, w.decision, w.note AS review_note, w.created_at AS reviewed_at FROM report_versions v "
        "JOIN research_reports r ON r.owner_id=v.owner_id AND r.id=v.report_id LEFT JOIN report_reviews w "
        "ON w.owner_id=v.owner_id AND w.version_id=v.id WHERE v.owner_id=? AND r.session_id=? ORDER BY v.number",
        (owner, session["id"]))])[0]
    current = _manifest(repo, owner, session["id"])
    return {"session_id": session["id"], "versions": [
        {"id": v["id"], "number": v["number"], "author": v["author"], "fake": bool(v["fake"]), "body": v["body"],
         "manifest_digest": v["manifest_digest"], "created_at": v["created_at"],
         "stale": json.loads(v["manifest_json"]) != current,          # evidence or assessments changed since
         "review": None if v["decision"] is None else {"decision": v["decision"], "note": v["review_note"],
                                                        "created_at": v["reviewed_at"]}} for v in versions]}


ERASE_TABLES = ("report_reviews", "report_versions", "research_reports", "assessment_citations",
                "research_assessments")
