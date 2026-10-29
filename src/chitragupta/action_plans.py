"""Explicit brainstorms and editable, versioned action plans (plan M7).

A brainstorm starts from an explicit question and an explicit same-owner selection (≤ 8 items); its
versions record uses, alternatives, assumptions, missing evidence and risks, always labelled
speculative. A plan has a bounded body (goal, references, assumptions, prerequisites, risks, success
criteria, ≤ 30 steps with stable IDs). Every edit, reorder or step status change appends an attributed
version under If-Match; a stale write is ``version_mismatch``. Nothing here executes a step: there is
no purchase, message, submission or deployment path.
"""
from __future__ import annotations

import json
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, StringConstraints, ValidationError

from .contracts import SafeError
from .learning.contracts import Strict
from .learning.jobs import iso, utcnow
from .library import identifier

Line = Annotated[str, StringConstraints(min_length=1, max_length=300)]
Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
StepStatus = Literal["todo", "doing", "done", "skipped"]


class Step(Strict):
    id: Id
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    detail: Annotated[str, StringConstraints(max_length=1000)] = ""
    status: StepStatus = "todo"


class PlanBody(Strict):
    goal: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    references: list[Id] = Field(default_factory=list, max_length=20)
    assumptions: list[Line] = Field(default_factory=list, max_length=10)
    prerequisites: list[Line] = Field(default_factory=list, max_length=10)
    risks: list[Line] = Field(default_factory=list, max_length=10)
    success_criteria: list[Line] = Field(default_factory=list, max_length=10)
    steps: list[Step] = Field(default_factory=list, max_length=30)


class BrainstormBody(Strict):
    uses: list[Line] = Field(default_factory=list, max_length=10)
    alternatives: list[Line] = Field(default_factory=list, max_length=10)
    assumptions: list[Line] = Field(default_factory=list, max_length=10)
    missing_evidence: list[Line] = Field(default_factory=list, max_length=10)
    risks: list[Line] = Field(default_factory=list, max_length=10)


def _model(model, value):
    try:
        return model.model_validate(value)
    except ValidationError:
        raise SafeError("invalid_request") from None


def _live_items(repo, owner, item_ids) -> None:
    for item_id in item_ids:
        repo.get_item(owner, identifier(item_id))     # not_found: another owner's, unknown or removed-hidden


def _available(repo, owner, item_ids) -> dict:
    if not item_ids:
        return {}
    marks = ",".join("?" * len(item_ids))
    live = {r[0] for r in repo._batch([(
        f"SELECT e.item_id FROM library_entries e WHERE e.owner_id=? AND e.item_id IN ({marks}) AND EXISTS (SELECT 1 "
        "FROM collection_items m WHERE m.owner_id=e.owner_id AND m.item_id=e.item_id AND m.user_removed_at IS NULL)",
        (owner, *item_ids))])[0]}
    return {i: i in live for i in item_ids}


# --- Brainstorms ------------------------------------------------------------------

def create_brainstorm(repo, owner, *, question, item_ids, client_operation_id, at=None) -> dict:
    at = at or utcnow()
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500 or not isinstance(item_ids, list) \
            or not 1 <= len(item_ids) <= 8 or len(set(item_ids)) != len(item_ids):
        raise SafeError("invalid_request")
    with repo.transaction():
        prior = repo._batch([("SELECT * FROM brainstorms WHERE owner_id=? AND client_operation_id=?",
                              (owner, client_operation_id))])[0]
        if prior:
            if prior[0]["question"] != question.strip() or json.loads(prior[0]["item_ids_json"]) != item_ids:
                raise SafeError("idempotency_conflict")
            return get_brainstorm(repo, owner, prior[0]["id"])
        _live_items(repo, owner, item_ids)
        brainstorm_id = uuid4().hex
        repo._batch([("INSERT INTO brainstorms VALUES (?,?,?,?,?,?)",
                      (owner, brainstorm_id, question.strip(), json.dumps(item_ids), client_operation_id, iso(at)))])
        return get_brainstorm(repo, owner, brainstorm_id)


def add_brainstorm_version(repo, owner, brainstorm_id, *, body, expected_number, author="user", fake=False,
                           at=None) -> dict:
    at = at or utcnow()
    body = _model(BrainstormBody, body)
    with repo.transaction():
        return _brainstorm_version(repo, owner, brainstorm_id, body, expected_number, author, fake, at)


def _brainstorm_version(repo, owner, brainstorm_id, body: BrainstormBody, expected_number, author, fake, at) -> dict:
    """Append inside the caller's transaction (also used when adopting a model draft)."""
    brainstorm_id = get_brainstorm(repo, owner, brainstorm_id)["id"]
    latest = repo._batch([("SELECT max(number) FROM brainstorm_versions WHERE owner_id=? AND brainstorm_id=?",
                           (owner, brainstorm_id))])[0][0][0] or 0
    if latest != expected_number:
        raise SafeError("version_mismatch")
    repo._batch([("INSERT INTO brainstorm_versions VALUES (?,?,?,?,?,?,?,?)",
                  (owner, uuid4().hex, brainstorm_id, latest + 1, author, int(fake), body.model_dump_json(), iso(at)))])
    return get_brainstorm(repo, owner, brainstorm_id)


def get_brainstorm(repo, owner, brainstorm_id) -> dict:
    rows = repo._batch([("SELECT * FROM brainstorms WHERE owner_id=? AND id=?", (owner, identifier(brainstorm_id)))])[0]
    if not rows:
        raise SafeError("not_found")
    b = rows[0]
    items = json.loads(b["item_ids_json"])
    versions = repo._batch([("SELECT * FROM brainstorm_versions WHERE owner_id=? AND brainstorm_id=? ORDER BY number",
                             (owner, b["id"]))])[0]
    return {"id": b["id"], "question": b["question"], "created_at": b["created_at"], "speculative": True,
            "items": [{"item_id": i, "available": ok} for i, ok in _available(repo, owner, items).items()],
            "versions": [{"id": v["id"], "number": v["number"], "author": v["author"], "fake": bool(v["fake"]),
                          "created_at": v["created_at"], **json.loads(v["body_json"])} for v in versions]}


def list_brainstorms(repo, owner) -> list[dict]:
    rows = repo._batch([("SELECT b.id, b.question, b.created_at, (SELECT count(*) FROM brainstorm_versions v "
                         "WHERE v.owner_id=b.owner_id AND v.brainstorm_id=b.id) n FROM brainstorms b WHERE b.owner_id=? "
                         "ORDER BY b.created_at DESC, b.id LIMIT 100", (owner,))])[0]
    return [{"id": r["id"], "question": r["question"], "created_at": r["created_at"], "versions": r["n"]} for r in rows]


def delete_brainstorm(repo, owner, brainstorm_id) -> None:
    with repo.transaction():
        b = get_brainstorm(repo, owner, brainstorm_id)
        repo._batch([("UPDATE action_plans SET brainstorm_id=NULL WHERE owner_id=? AND brainstorm_id=?", (owner, b["id"])),
                     ("DELETE FROM assist_proposals WHERE owner_id=? AND kind='brainstorm' AND parent_id=?",
                      (owner, b["id"])),
                     ("DELETE FROM brainstorm_versions WHERE owner_id=? AND brainstorm_id=?", (owner, b["id"])),
                     ("DELETE FROM brainstorms WHERE owner_id=? AND id=?", (owner, b["id"]))])


# --- Plans --------------------------------------------------------------------------

def _plan(repo, owner, plan_id):
    rows = repo._batch([("SELECT * FROM action_plans WHERE owner_id=? AND id=?", (owner, identifier(plan_id)))])[0]
    if not rows:
        raise SafeError("not_found")
    return rows[0]


def _current_body(repo, owner, plan_id) -> dict:
    return json.loads(repo._batch([("SELECT body_json FROM plan_versions WHERE owner_id=? AND plan_id=? "
                                    "ORDER BY number DESC LIMIT 1", (owner, plan_id))])[0][0][0])


def _append(repo, owner, plan, body: PlanBody, *, author, fake, at, state=None):
    if len({s.id for s in body.steps}) != len(body.steps):
        raise SafeError("invalid_request")
    number = repo._batch([("SELECT max(number) FROM plan_versions WHERE owner_id=? AND plan_id=?",
                           (owner, plan["id"]))])[0][0][0] or 0
    repo._batch([("INSERT INTO plan_versions VALUES (?,?,?,?,?,?,?,?)",
                  (owner, uuid4().hex, plan["id"], number + 1, author, int(fake), body.model_dump_json(), iso(at))),
                 ("UPDATE action_plans SET version=version+1, state=?, updated_at=? WHERE owner_id=? AND id=?",
                  (state or plan["state"], iso(at), owner, plan["id"]))])


def create_plan(repo, owner, *, body, client_operation_id, brainstorm_id=None, at=None) -> dict:
    at = at or utcnow()
    body = _model(PlanBody, body)
    with repo.transaction():
        prior = repo._batch([("SELECT id FROM action_plans WHERE owner_id=? AND client_operation_id=?",
                              (owner, client_operation_id))])[0]
        if prior:
            plan = get_plan(repo, owner, prior[0][0])
            if plan["body"] != body.model_dump():
                raise SafeError("idempotency_conflict")
            return plan
        _live_items(repo, owner, body.references)
        if brainstorm_id is not None:
            get_brainstorm(repo, owner, brainstorm_id)
        plan_id = uuid4().hex
        repo._batch([("INSERT INTO action_plans VALUES (?,?,'active',0,?,?,?,?)",
                      (owner, plan_id, brainstorm_id, client_operation_id, iso(at), iso(at)))])
        _append(repo, owner, _plan(repo, owner, plan_id), body, author="user", fake=False, at=at)
        return get_plan(repo, owner, plan_id)


def update_plan(repo, owner, plan_id, *, body, expected_version, at=None) -> dict:
    """Edit, reorder or delete steps: a new user version. A stale version never overwrites."""
    at = at or utcnow()
    body = _model(PlanBody, body)
    with repo.transaction():
        plan = _plan(repo, owner, plan_id)
        if plan["version"] != expected_version:
            raise SafeError("version_mismatch")
        if plan["state"] == "abandoned":
            raise SafeError("invalid_state")
        new_refs = set(body.references) - set(_current_body(repo, owner, plan["id"])["references"])
        _live_items(repo, owner, sorted(new_refs))
        _append(repo, owner, plan, body, author="user", fake=False, at=at)
        return get_plan(repo, owner, plan["id"])


def set_step(repo, owner, plan_id, step_id, *, status, expected_version, at=None) -> dict:
    at = at or utcnow()
    with repo.transaction():
        plan = _plan(repo, owner, plan_id)
        if plan["version"] != expected_version:
            raise SafeError("version_mismatch")
        if plan["state"] == "abandoned":
            raise SafeError("invalid_state")
        body = _current_body(repo, owner, plan["id"])
        steps = [s for s in body["steps"] if s["id"] == step_id]
        if not steps:
            raise SafeError("not_found")
        steps[0]["status"] = status
        _append(repo, owner, plan, _model(PlanBody, body), author="user", fake=False, at=at)
        return get_plan(repo, owner, plan["id"])


def control(repo, owner, plan_id, *, action, expected_version, at=None) -> dict:
    at = at or utcnow()
    target = {"pause": "paused", "resume": "active", "abandon": "abandoned"}.get(action)
    if target is None:
        raise SafeError("invalid_request")
    with repo.transaction():
        plan = _plan(repo, owner, plan_id)
        if plan["version"] != expected_version:
            raise SafeError("version_mismatch")
        if plan["state"] == "abandoned" or plan["state"] == target:
            raise SafeError("invalid_state")
        repo._batch([("UPDATE action_plans SET state=?, version=version+1, updated_at=? WHERE owner_id=? AND id=?",
                      (target, iso(at), owner, plan["id"]))])
        return get_plan(repo, owner, plan["id"])


def get_plan(repo, owner, plan_id) -> dict:
    plan = _plan(repo, owner, plan_id)
    versions = repo._batch([("SELECT id, number, author, fake, created_at FROM plan_versions WHERE owner_id=? "
                             "AND plan_id=? ORDER BY number", (owner, plan["id"]))])[0]
    body = _current_body(repo, owner, plan["id"])
    return {"id": plan["id"], "state": plan["state"], "version": plan["version"], "brainstorm_id": plan["brainstorm_id"],
            "created_at": plan["created_at"], "updated_at": plan["updated_at"], "body": body,
            "references": [{"item_id": i, "available": ok} for i, ok in _available(repo, owner, body["references"]).items()],
            "versions": [{"id": v["id"], "number": v["number"], "author": v["author"], "fake": bool(v["fake"]),
                          "created_at": v["created_at"]} for v in versions]}


def plan_version(repo, owner, plan_id, version_id) -> dict:
    plan = _plan(repo, owner, plan_id)
    rows = repo._batch([("SELECT * FROM plan_versions WHERE owner_id=? AND plan_id=? AND id=?",
                         (owner, plan["id"], identifier(version_id)))])[0]
    if not rows:
        raise SafeError("not_found")
    v = rows[0]
    return {"id": v["id"], "number": v["number"], "author": v["author"], "fake": bool(v["fake"]),
            "created_at": v["created_at"], "body": json.loads(v["body_json"])}


def list_plans(repo, owner) -> list[dict]:
    rows = repo._batch([("SELECT id, state, version, updated_at FROM action_plans WHERE owner_id=? "
                         "ORDER BY updated_at DESC, id LIMIT 100", (owner,))])[0]
    return [{"id": r["id"], "state": r["state"], "version": r["version"], "updated_at": r["updated_at"],
             "goal": _current_body(repo, owner, r["id"])["goal"]} for r in rows]


def delete_plan(repo, owner, plan_id) -> None:
    with repo.transaction():
        plan = _plan(repo, owner, plan_id)
        repo._batch([("DELETE FROM assist_proposals WHERE owner_id=? AND kind='plan' AND parent_id=?",
                      (owner, plan["id"])),
                     ("DELETE FROM plan_versions WHERE owner_id=? AND plan_id=?", (owner, plan["id"])),
                     ("DELETE FROM action_plans WHERE owner_id=? AND id=?", (owner, plan["id"]))])


ERASE_TABLES = ("plan_versions", "action_plans", "brainstorm_versions", "brainstorms", "connection_dismissals")


def erase(repo, owner) -> tuple[str, ...]:
    repo._batch([(f"DELETE FROM {table} WHERE owner_id=?", (owner,)) for table in ERASE_TABLES])
    return ERASE_TABLES
