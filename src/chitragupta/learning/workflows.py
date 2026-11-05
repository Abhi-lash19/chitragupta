"""Durable budgeted lesson/tutor/memory work (plan 2.1 shared helper; I6, I7).

The same protocol as routine cards: explicit idempotent creation under a usable
policy, CAS claim with lease and fresh fence, worst-case hold plus committed
dispatch marker before contact, and a fenced finalize that re-checks deletion and
memory generations and lets the operation validate/publish atomically. Lost or
ambiguous dispatches stay ``uncertain`` with their hold and are never resent.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

from ..contracts import SafeError
from . import budgets, jobs
from .contracts import CHARGED_OUTCOMES, ContractError, decode
from .jobs import iso, owner_state, parse_iso, usable_policy


@dataclass(frozen=True)
class Tables:
    """One run/attempt/budget-link table set; both sets share this exact protocol."""
    runs: str
    attempts: str
    links: str
    kinds: tuple[str, ...]


WORKFLOW = Tables("workflow_runs", "workflow_attempts", "workflow_budget_links", ("lesson", "tutor", "memory"))
# Brainstorm and plan drafts were retired (2026-11-05): their historical runs are never claimed again.
ASSIST = Tables("assist_runs", "assist_attempts", "assist_budget_links", ("research_draft",))
LINKS = WORKFLOW.links
OPEN = ("queued", "budget_paused", "retry_wait")


def memory_generation(repo, owner) -> int:
    rows = repo._batch([("SELECT generation FROM memory_settings WHERE owner_id=?", (owner,))])[0]
    return rows[0][0] if rows else 0


def create(repo, owner, *, kind, lesson_id, client_operation_id, request_digest, message_id=None, at):
    """Queue one run inside the caller's transaction; a repeated key returns the same run."""
    if not isinstance(client_operation_id, str) or not 8 <= len(client_operation_id) <= 64:
        raise SafeError("invalid_request")
    prior = repo._batch([("SELECT * FROM workflow_runs WHERE owner_id=? AND client_operation_id=?",
                          (owner, client_operation_id))])[0]
    if prior:
        if prior[0]["request_digest"] != request_digest or prior[0]["kind"] != kind:
            raise SafeError("idempotency_conflict")
        return prior[0], False
    policy = usable_policy(repo, owner, at)
    if policy is None:
        raise SafeError("policy_required")
    state = owner_state(repo, owner, at)
    run_id = uuid4().hex
    repo._batch([("INSERT INTO workflow_runs VALUES (?,?,?,?,?,?,?,?,?,'queued',NULL,0,?,NULL,NULL,0,?,?,?,?)",
                  (owner, run_id, kind, lesson_id, message_id, policy["config_hash"], policy["id"],
                   client_operation_id, request_digest, iso(at), state["deletion_generation"],
                   memory_generation(repo, owner), iso(at), iso(at)))])
    return repo._batch([("SELECT * FROM workflow_runs WHERE owner_id=? AND id=?", (owner, run_id))])[0][0], True


def _recover(repo, owner, at, t: Tables = WORKFLOW):
    expired = repo._batch([(f"SELECT id, attempts FROM {t.runs} WHERE owner_id=? AND state='leased' "
                            "AND lease_expires_at<=?", (owner, iso(at)))])[0]
    steps = []
    for run in expired:
        if run["attempts"]:
            steps.append((f"UPDATE {t.attempts} SET state='uncertain', reason='lease_expired_after_dispatch' "
                          "WHERE owner_id=? AND run_id=? AND ordinal=? AND state='dispatched'",
                          (owner, run["id"], run["attempts"])))
            steps.append((f"UPDATE {t.runs} SET state='uncertain', reason='lease_expired_after_dispatch', "
                          "lease_owner=NULL, lease_expires_at=NULL, updated_at=? WHERE owner_id=? AND id=?",
                          (iso(at), owner, run["id"])))
        else:
            steps.append((f"UPDATE {t.runs} SET state='queued', lease_owner=NULL, lease_expires_at=NULL, "
                          "updated_at=? WHERE owner_id=? AND id=?", (iso(at), owner, run["id"])))
    repo._batch(steps)


def claim_next(repo, owner, session_id, *, kinds=None, at=None, lease_seconds=jobs.LEASE_SECONDS,
               tables: Tables = WORKFLOW):
    at = at or jobs.utcnow()
    t, kinds = tables, kinds or tables.kinds
    marks = ",".join("?" * len(kinds))
    with repo.transaction():
        _recover(repo, owner, at, t)
        policy = usable_policy(repo, owner, at)
        if policy is None:
            return None
        state = owner_state(repo, owner, at)
        rows = repo._batch([(
            f"SELECT * FROM {t.runs} WHERE owner_id=? AND config_hash=? AND kind IN ({marks}) AND "
            "(state IN ('queued','budget_paused') OR (state='retry_wait' AND next_attempt_at<=?)) "
            "ORDER BY next_attempt_at, created_at, id LIMIT 1", (owner, policy["config_hash"], *kinds, iso(at)))])[0]
        if not rows:
            return None
        run = rows[0]
        if run["deletion_generation"] != state["deletion_generation"]:
            repo._batch([(f"UPDATE {t.runs} SET state='superseded', reason='deleted', updated_at=? "
                          "WHERE owner_id=? AND id=?", (iso(at), owner, run["id"]))])
            return None
        fence = state["fence"] + 1
        repo._batch([
            ("UPDATE owner_learning_state SET fence=?, updated_at=? WHERE owner_id=?", (fence, iso(at), owner)),
            (f"UPDATE {t.runs} SET state='leased', lease_owner=?, lease_expires_at=?, fence=?, updated_at=? "
             "WHERE owner_id=? AND id=? AND state=?",
             (session_id, iso(at + timedelta(seconds=lease_seconds)), fence, iso(at), owner, run["id"], run["state"]))])
        leased = repo._batch([(f"SELECT * FROM {t.runs} WHERE owner_id=? AND id=?", (owner, run["id"]))])[0][0]
        if leased["lease_owner"] != session_id or leased["fence"] != fence:
            raise SafeError("claim_conflict")
        return {"run": leased, "fence": fence, "policy": policy, "session_id": session_id, "tables": t}


def _t(claim) -> Tables:
    return claim.get("tables", WORKFLOW)


def _owns(repo, owner, claim, at):
    rows = repo._batch([(f"SELECT * FROM {_t(claim).runs} WHERE owner_id=? AND id=?", (owner, claim["run"]["id"]))])[0]
    if not rows:
        return False, None
    run = rows[0]
    return (run["state"] == "leased" and run["lease_owner"] == claim["session_id"] and run["fence"] == claim["fence"]
            and parse_iso(run["lease_expires_at"]) > at), run


def release_lease(repo, owner, claim, state, reason, *, at):
    with repo.transaction():
        owned, _ = _owns(repo, owner, claim, at)
        if owned:
            repo._batch([(f"UPDATE {_t(claim).runs} SET state=?, reason=?, lease_owner=NULL, lease_expires_at=NULL, "
                          "updated_at=? WHERE owner_id=? AND id=?", (state, reason, iso(at), owner, claim["run"]["id"]))])


def begin(repo, owner, claim, request, *, at, lease_seconds=jobs.LEASE_SECONDS):
    """Recheck, hold the worst case and commit the dispatch marker; returns the dispatch descriptor."""
    try:
        with repo.transaction():
            owned, run = _owns(repo, owner, claim, at)
            if not owned:
                raise SafeError("lease_lost")
            policy = usable_policy(repo, owner, at)
            if policy is None or policy["config_hash"] != run["config_hash"]:
                raise SafeError("policy_required")
            state = owner_state(repo, owner, at)
            if run["deletion_generation"] != state["deletion_generation"]:
                raise SafeError("deleted")
            if not 0 < request.input_token_estimate <= policy["max_input_tokens"]:
                raise SafeError("context_too_large")
            output_tokens = min(policy["max_output_tokens"], request.max_output_tokens)
            amount = budgets.worst_case_micros(policy, policy["max_input_tokens"], output_tokens)
            ordinal = run["attempts"] + 1
            if ordinal > jobs.MAX_ATTEMPTS:
                raise SafeError("attempts_exhausted")
            t = _t(claim)
            repo._batch([(f"INSERT INTO {t.attempts} VALUES (?,?,?,?,?,'dispatched',NULL,NULL,?,NULL,NULL,NULL,?,NULL)",
                          (owner, run["id"], ordinal, claim["fence"], claim["session_id"], amount, iso(at)))])
            budgets.reserve(repo, owner=owner, run_id=run["id"], ordinal=ordinal, account=state["budget_account"],
                            policy=policy, amount=amount, day=iso(at)[:10], session_id=claim["session_id"],
                            links=t.links)
            repo._batch([(f"UPDATE {t.runs} SET attempts=?, lease_expires_at=?, updated_at=? WHERE owner_id=? "
                          "AND id=?", (ordinal, iso(at + timedelta(seconds=lease_seconds)), iso(at), owner, run["id"]))])
            return {"ordinal": ordinal, "policy": policy, "output_tokens": output_tokens}
    except SafeError as error:
        resolution = {"budget_exhausted": ("budget_paused", "budget_exhausted"),
                      "policy_required": ("approval_paused", "policy_required"),
                      "context_too_large": ("approval_paused", "context_too_large"),
                      "attempts_exhausted": ("failed", "attempts_exhausted"),
                      "deleted": ("superseded", "deleted")}.get(error.code)
        if resolution:
            release_lease(repo, owner, claim, *resolution, at=at)
        raise


def finalize(repo, owner, claim, dispatch, result, *, model, accept, at):
    """Account for one dispatch and let ``accept(run, decoded)`` validate and return publish steps.

    ``accept`` raises ContractError for invalid content or SafeError(<reason>) when its inputs changed
    (e.g. lesson deleted, history cleared, memory generation advanced); both leave nothing published.
    """
    ordinal, policy, t = dispatch["ordinal"], dispatch["policy"], _t(claim)
    with repo.transaction():
        owned, run = _owns(repo, owner, claim, at)
        attempt = repo._batch([(f"SELECT state FROM {t.attempts} WHERE owner_id=? AND run_id=? AND ordinal=?",
                                (owner, claim["run"]["id"], ordinal))])[0]
        if not owned or not attempt or attempt[0]["state"] != "dispatched":
            return "fence_lost"
        outcome, reason, usage, publish = result.outcome, result.reason, result.usage, []
        decoded = None
        if outcome == "completed":
            try:
                decoded = decode(result.content, model)
            except ContractError as error:
                outcome, reason = "invalid_output", error.code
        if outcome in CHARGED_OUTCOMES and (usage is None or usage.input_tokens > policy["max_input_tokens"]
                                            or usage.output_tokens > dispatch["output_tokens"]):
            outcome, reason = "uncertain", "missing_usage" if usage is None else "usage_exceeds_reservation"
        state = owner_state(repo, owner, at)
        stale = None
        if run["deletion_generation"] != state["deletion_generation"]:
            stale = "deleted"
        elif run["kind"] == "memory" and run["memory_generation"] != memory_generation(repo, owner):
            stale = "memory_cleared"
        current = usable_policy(repo, owner, at)
        if stale is None and (current is None or current["config_hash"] != run["config_hash"]):
            stale = "policy_revoked"
        spent = budgets.actual_micros(policy, usage.input_tokens, usage.output_tokens) if usage else None
        if outcome in CHARGED_OUTCOMES:
            budgets.settle(repo, owner, run["id"], ordinal, spent, links=t.links)
            attempt_state = "settled"
            if outcome == "completed" and stale is None:
                try:
                    publish = accept(run, decoded)
                    new_state, new_reason = "completed", None
                except ContractError as error:
                    new_state, new_reason = "failed", error.code
                except SafeError as error:
                    new_state, new_reason = "superseded", error.code
            elif outcome == "completed":
                new_state, new_reason = "superseded", stale
            else:
                new_state, new_reason = "failed", reason
        elif outcome in ("not_sent", "rejected", "cancelled"):
            budgets.release(repo, owner, run["id"], ordinal, links=t.links)
            attempt_state, spent = "released", 0
            retry = outcome == "not_sent" and ordinal < jobs.MAX_ATTEMPTS and stale is None
            new_state, new_reason = ("retry_wait", reason) if retry else (
                "cancelled" if outcome == "cancelled" else "failed", reason)
        else:
            attempt_state, spent, new_state, new_reason = "uncertain", None, "uncertain", reason
        next_at = at + timedelta(seconds=jobs.RETRY_BACKOFF[min(ordinal, len(jobs.RETRY_BACKOFF)) - 1])
        repo._batch([(f"UPDATE {t.attempts} SET state=?, outcome=?, reason=?, spent_micros=?, input_tokens=?, "
                      "output_tokens=?, settled_at=? WHERE owner_id=? AND run_id=? AND ordinal=?",
                      (attempt_state, result.outcome, reason[:64], spent, usage.input_tokens if usage else None,
                       usage.output_tokens if usage else None, iso(at), owner, run["id"], ordinal)),
                     (f"UPDATE {t.runs} SET state=?, reason=?, lease_owner=NULL, lease_expires_at=NULL, "
                      "next_attempt_at=?, updated_at=? WHERE owner_id=? AND id=?",
                      (new_state, new_reason and new_reason[:64], iso(next_at), iso(at), owner, run["id"]))]
                    + publish)
        return new_state


def erase_steps(repo, owner, t: Tables = WORKFLOW):
    holds = repo._batch([(f"SELECT DISTINCT run_id, ordinal FROM {t.links} WHERE owner_id=? AND state='held'",
                          (owner,))])[0]
    for hold in holds:
        budgets.charge_worst_case(repo, owner, hold["run_id"], hold["ordinal"], links=t.links)
    return (t.links, t.attempts, t.runs)
