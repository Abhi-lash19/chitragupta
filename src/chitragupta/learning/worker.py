"""Explicit, finite single-worker run (plan M1 CLI ``learning-run``; P3-02, P3-06).

No schedule, service or implicit startup: a caller runs at most ``max_jobs`` within
``max_seconds`` with concurrency one, then stops and reports. Every dispatch passes
through ``jobs.begin_dispatch`` (recheck + worst-case hold + committed marker) and
``jobs.finalize`` (fenced commit). Unexpected adapter errors count as uncertain.
"""
from __future__ import annotations

import time
from uuid import uuid4

from ..contracts import SafeError
from . import jobs
from .context import card_request
from .contracts import DispatchResult

MAX_JOBS = 620
MAX_SECONDS = 900


def _validated(provider, operation, state):
    """Opt-in diagnostics: the fenced, contract-validated final state (never the content)."""
    from .diagnostics import emit
    emit(getattr(provider, "log", None), "validation", operation=operation, state=state)


def _diagnose(summary, result):
    """Count redacted provider failure facts (status/code/upstream only); absent when nothing failed."""
    d = getattr(result, "diagnostic", None)
    if d:
        key = f"http_{d['status']}/code_{d['code'] or '-'}/{d['upstream'] or '-'}"
        failures = summary.setdefault("diagnostics", {})
        failures[key] = failures.get(key, 0) + 1


def run_workflows(repo, owner, provider, *, max_jobs: int, max_seconds: int, clock=jobs.utcnow, drafts=False):
    """The same finite single-worker loop for lesson/tutor/memory runs or (``drafts``) assist drafts."""
    from . import assist, lessons, memory, workflows
    from .contracts import LessonOutput, TutorOutput
    tables = workflows.ASSIST if drafts else workflows.WORKFLOW
    if type(max_jobs) is not int or not 1 <= max_jobs <= MAX_JOBS or type(max_seconds) is not int \
            or not 1 <= max_seconds <= MAX_SECONDS:
        raise SafeError("invalid_request")
    method = getattr(getattr(provider, "profile", None), "token_estimate", "utf8_bytes")
    session, deadline = uuid4().hex, time.monotonic() + max_seconds
    summary = {"session_id": session, "claimed": 0, "dispatched": 0, "states": {}, "stopped": "max_jobs"}
    while summary["claimed"] < max_jobs:
        if time.monotonic() >= deadline:
            summary["stopped"] = "max_seconds"
            break
        claim = workflows.claim_next(repo, owner, session, at=clock(), tables=tables)
        if claim is None:
            summary["stopped"] = "no_due_work"
            break
        summary["claimed"] += 1
        run, fake = claim["run"], bool(claim["policy"]["fake"])
        if provider.name != claim["policy"]["provider"] or bool(getattr(provider, "fake", False)) != fake:
            workflows.release_lease(repo, owner, claim, "approval_paused", "provider_mismatch", at=clock())
            summary["stopped"] = "provider_mismatch"
            break
        try:
            if drafts:
                request, model, accept = (assist.build_request(repo, owner, run, method=method, at=clock()),
                                          assist.MODELS[run["kind"]], assist.accept(repo, owner, fake, clock()))
            elif run["kind"] == "memory":
                request, model, accept = (memory.build_request(repo, owner, run, method=method, at=clock()),
                                          memory.MemoryOutput, memory.accept(repo, owner, clock()))
            else:
                request = lessons.build_request(repo, owner, run, method=method)
                model, accept = ((LessonOutput, lessons.accept_lesson(repo, owner, fake, clock())) if run["kind"] == "lesson"
                                 else (TutorOutput, lessons.accept_tutor(repo, owner, fake, clock())))
            dispatch = workflows.begin(repo, owner, claim, request, at=clock())
        except SafeError as error:
            if error.code in ("context_too_large", "not_found", "history_cleared", "session_closed",
                              "permission_required", "invalid_state"):
                workflows.release_lease(repo, owner, claim, "approval_paused" if error.code == "context_too_large"
                                        else "superseded", error.code, at=clock())
            summary["states"][error.code] = summary["states"].get(error.code, 0) + 1
            if error.code == "budget_exhausted":
                summary["stopped"] = "budget_exhausted"
                break
            continue
        summary["dispatched"] += 1
        try:
            result = provider.dispatch(request)
        except Exception:  # noqa: BLE001 - an adapter crash after the marker may have sent the request
            result = DispatchResult("uncertain", "adapter_error")
        _diagnose(summary, result)
        state = workflows.finalize(repo, owner, claim, dispatch, result, model=model, accept=accept, at=clock())
        _validated(provider, run["kind"], state)
        summary["states"][state] = summary["states"].get(state, 0) + 1
    return summary


def run(repo, owner, provider, *, max_jobs: int, max_seconds: int, clock=jobs.utcnow, lease_seconds=None):
    if type(max_jobs) is not int or not 1 <= max_jobs <= MAX_JOBS or type(max_seconds) is not int \
            or not 1 <= max_seconds <= MAX_SECONDS:
        raise SafeError("invalid_request")
    timeout = getattr(getattr(provider, "profile", None), "timeout_seconds", 30)
    lease = lease_seconds or max(jobs.LEASE_SECONDS, int(timeout) + 60)
    session = uuid4().hex
    deadline = time.monotonic() + max_seconds
    summary = {"session_id": session, "claimed": 0, "dispatched": 0, "states": {}, "stopped": "max_jobs"}
    while summary["claimed"] < max_jobs:
        if time.monotonic() >= deadline:
            summary["stopped"] = "max_seconds"
            break
        claim = jobs.claim_next(repo, owner, session, at=clock(), lease_seconds=lease)
        if claim is None:
            summary["stopped"] = "no_due_work"
            break
        summary["claimed"] += 1
        policy = claim["policy"]
        if provider.name != policy["provider"] or bool(getattr(provider, "fake", False)) != bool(policy["fake"]):
            jobs.finish_without_dispatch(repo, owner, claim, "approval_paused", "provider_mismatch", at=clock())
            summary["stopped"] = "provider_mismatch"
            break
        revision = jobs.source_revision(repo, owner, claim["run"])
        try:
            request = card_request(revision, method=getattr(getattr(provider, "profile", None), "token_estimate", "utf8_bytes"))
            dispatch = jobs.begin_dispatch(repo, owner, claim, request, at=clock(), lease_seconds=lease)
        except SafeError as error:
            if error.code == "context_too_large":  # card_request refused before any hold; no-op if released
                jobs.finish_without_dispatch(repo, owner, claim, "approval_paused", "context_too_large", at=clock())
            state = {"budget_exhausted": "budget_paused", "context_too_large": "approval_paused"}.get(error.code, error.code)
            summary["states"][state] = summary["states"].get(state, 0) + 1
            if error.code == "budget_exhausted":
                summary["stopped"] = "budget_exhausted"
                break
            continue
        summary["dispatched"] += 1
        try:
            result = provider.dispatch(request)
        except Exception:  # noqa: BLE001 - an adapter crash after the marker may have sent the request
            result = DispatchResult("uncertain", "adapter_error")
        _diagnose(summary, result)
        state = jobs.finalize(repo, owner, claim, dispatch, result, revision, fake=bool(policy["fake"]), at=clock())
        _validated(provider, "card", state)
        summary["states"][state] = summary["states"].get(state, 0) + 1
    return summary
