"""Durable, fenced, budgeted routine-card work (plan 2.2; invariants I1, I3, I6, I7, I10).

Lifecycle: a usable policy (active, unexpired, disclosure and card persistence
granted) lets work be queued; one worker claims one run by transactional CAS with
a lease and a fresh monotonic fence; a dispatch marker and the worst-case budget
hold commit **before** the provider is contacted; finalize re-checks fence, lease,
deletion generation, current revision, membership and save permission in the
commit transaction. Anything that may have executed without a known result stays
``uncertain`` with its hold; an expired lease never redispatches it.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from uuid import uuid4

from ..contracts import SafeError
from . import budgets, cards
from .contracts import CONTRACT_VERSION, CHARGED_OUTCOMES, card_outcome, ContractError
from .context import prompt_identity, SourceRevision

LEASE_SECONDS = 90
MAX_ATTEMPTS = 3
RETRY_BACKOFF = (30, 120)
MAX_BATCH = 1000
POLICY_MAX_DAYS = 30
OPEN_STATES = ("queued", "approval_paused", "budget_paused", "retry_wait")
_MEMBER = ("EXISTS (SELECT 1 FROM collection_items m WHERE m.owner_id={a}.owner_id AND m.item_id={a}.item_id "
           "AND m.user_removed_at IS NULL)")
POLICY_FIELDS = {"provider": str, "currency": str, "price_in_mtok_micros": int, "price_out_mtok_micros": int,
                 "margin_percent": int, "max_input_tokens": int, "max_output_tokens": int, "day_cap_micros": int,
                 "batch_cap_micros": int, "session_cap_micros": int, "day_request_cap": int, "expires_at": str,
                 "disclose_source": bool, "persist_cards": bool, "persist_categories": bool}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def parse_iso(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise SafeError("invalid_request") from None
    if parsed.tzinfo is None:
        raise SafeError("invalid_request")
    return parsed.astimezone(timezone.utc)


# --- Owner state and policy -------------------------------------------------

def owner_state(repo, owner, at):
    """The owner's deletion fence and opaque budget account (created once, never deleted)."""
    rows = repo._batch([("SELECT * FROM owner_learning_state WHERE owner_id=?", (owner,))])[0]
    if rows:
        return rows[0]
    repo._batch([("INSERT INTO owner_learning_state VALUES (?,?,0,0,?)", (owner, uuid4().hex, iso(at)))])
    return repo._batch([("SELECT * FROM owner_learning_state WHERE owner_id=?", (owner,))])[0][0]


def profile_identity(provider: str) -> str:
    from .providers import FAKE_PROFILE_KW, ProviderProfile
    if provider == "fake":
        return ProviderProfile(**FAKE_PROFILE_KW).identity
    if provider == "openrouter":
        from .openrouter import PINNED_ROUTE
        if PINNED_ROUTE is not None:   # the pinned model/upstream/preferences are part of the work identity
            return PINNED_ROUTE.profile().identity
    raise SafeError("provider_not_verified")  # Groq/Sarvam stay disabled; OpenRouter needs a pinned route


def config_hash(provider: str, max_input_tokens: int, max_output_tokens: int) -> str:
    material = {"provider": provider, "profile": profile_identity(provider), "prompt": prompt_identity(),
                "contract": CONTRACT_VERSION, "max_input_tokens": max_input_tokens,
                "max_output_tokens": max_output_tokens, "task": "card"}
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


def _validate_policy(body, allowed_providers, at):
    if not isinstance(body, dict) or set(body) != set(POLICY_FIELDS):
        raise SafeError("invalid_request")
    for key, kind in POLICY_FIELDS.items():
        if type(body[key]) is not kind:
            raise SafeError("invalid_request")
    if body["provider"] not in allowed_providers:
        raise SafeError("provider_not_verified")
    if len(body["currency"]) != 3 or not body["currency"].isalpha() or not body["currency"].isupper():
        raise SafeError("invalid_request")
    numbers = ("price_in_mtok_micros", "price_out_mtok_micros", "day_cap_micros", "batch_cap_micros",
               "session_cap_micros")
    if any(not 0 <= body[k] <= budgets.MAX_MICROS for k in numbers) or not 0 <= body["margin_percent"] <= 100 \
            or not 1 <= body["max_input_tokens"] <= 32000 or not 1 <= body["max_output_tokens"] <= 8000 \
            or not 1 <= body["day_request_cap"] <= 100000:
        raise SafeError("invalid_request")
    # Plan 10.4: OpenRouter is zero-price only; every monetary value must be zero (no paid fallback/top-up).
    if body["provider"] == "openrouter" and (body["currency"] != "USD" or any(body[k] for k in numbers)):
        raise SafeError("invalid_request")
    expires = parse_iso(body["expires_at"])
    if not at < expires <= at + timedelta(days=POLICY_MAX_DAYS):
        raise SafeError("invalid_request")
    return expires


def _policy_dict(row):
    if row is None:
        return None
    return {k: (bool(row[k]) if k in ("fake", "disclose_source", "persist_cards", "persist_categories") else row[k])
            for k in ("id", "version", "state", "provider", "fake", "config_hash", "disclose_source", "persist_cards",
                      "persist_categories", "currency", "price_in_mtok_micros", "price_out_mtok_micros",
                      "margin_percent", "max_input_tokens", "max_output_tokens", "day_cap_micros",
                      "batch_cap_micros", "session_cap_micros", "day_request_cap", "expires_at", "created_at")}


def latest_policy(repo, owner):
    rows = repo._batch([("SELECT * FROM analysis_policies WHERE owner_id=? ORDER BY version DESC LIMIT 1",
                         (owner,))])[0]
    return rows[0] if rows else None


def usable_policy(repo, owner, at):
    """The active policy only if unexpired and it grants disclosure and card persistence."""
    rows = repo._batch([("SELECT * FROM analysis_policies WHERE owner_id=? AND state='active'", (owner,))])[0]
    if not rows:
        return None
    policy = rows[0]
    if parse_iso(policy["expires_at"]) <= at or not policy["disclose_source"] or not policy["persist_cards"]:
        return None
    return policy


def get_policy(repo, owner):
    return _policy_dict(latest_policy(repo, owner))


def set_policy(repo, owner, body, expected_version, *, allowed_providers, at=None):
    """Append a policy version (optimistic ``expected_version``; 0 when none exists)."""
    at = at or utcnow()
    expires = _validate_policy(body, allowed_providers, at)
    with repo.transaction():
        owner_state(repo, owner, at)
        current = latest_policy(repo, owner)
        version = current["version"] if current else 0
        if expected_version != version:
            raise SafeError("version_mismatch")
        new_hash = config_hash(body["provider"], body["max_input_tokens"], body["max_output_tokens"])
        steps = [("UPDATE analysis_policies SET state='superseded' WHERE owner_id=? AND state='active'", (owner,))]
        if current is not None and current["config_hash"] != new_hash:
            # A changed model/prompt/limit is new work identity; unstarted old work never runs under it.
            steps.append(("UPDATE analysis_runs SET state='superseded', reason='config_changed', updated_at=? "
                          f"WHERE owner_id=? AND config_hash<>? AND state IN {OPEN_STATES}",
                          (iso(at), owner, new_hash)))
        steps.append(("INSERT INTO analysis_policies VALUES (?,?,?,'active',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (owner, uuid4().hex, version + 1, body["provider"], int(body["provider"] == "fake"), new_hash,
                       int(body["disclose_source"]), int(body["persist_cards"]), int(body["persist_categories"]),
                       body["currency"], body["price_in_mtok_micros"], body["price_out_mtok_micros"],
                       body["margin_percent"], body["max_input_tokens"], body["max_output_tokens"],
                       body["day_cap_micros"], body["batch_cap_micros"], body["session_cap_micros"],
                       body["day_request_cap"], iso(expires), iso(at))))
        repo._batch(steps)
        return _policy_dict(latest_policy(repo, owner))


def revoke_policy(repo, owner, expected_version, *, at=None):
    at = at or utcnow()
    with repo.transaction():
        current = latest_policy(repo, owner)
        if current is None or current["version"] != expected_version:
            raise SafeError("version_mismatch")
        repo._batch([("UPDATE analysis_policies SET state='revoked' WHERE owner_id=? AND state='active'", (owner,))])
        return _policy_dict(latest_policy(repo, owner))


# --- Enqueue: same-transaction import hook, bounded reconcile, batches, regenerate ----

def _new_run(owner, item, revision, policy, generation, batch_id, deletion_generation, at, client_operation_id=None):
    return ("INSERT INTO analysis_runs VALUES (?,?,?,?,'card',?,?,?,?,'queued',NULL,0,?,NULL,NULL,0,?,?,?,?)",
            (owner, uuid4().hex, item, revision, policy["config_hash"], generation, policy["id"], batch_id, iso(at),
             deletion_generation, client_operation_id, iso(at), iso(at)))


def sync_learning(repo, owner, item_ids, *, at=None):
    """Called inside the import/selection/removal transaction (never after its commit).

    Marks cards of a superseded revision stale, retires unstarted work for it, and queues
    routine work for current members under a usable policy. No provider call happens here.
    """
    at = at or utcnow()
    ids = sorted(item_ids)
    if not ids:
        return
    state = owner_state(repo, owner, at)
    policy = usable_policy(repo, owner, at)
    for start in range(0, len(ids), 100):
        chunk = ids[start:start + 100]
        marks = ",".join("?" * len(chunk))
        rows, existing = repo._batch([
            (f"SELECT i.id item_id, i.current_revision_id, {_MEMBER.format(a='i').replace('i.item_id', 'i.id')} "
             f"member FROM items i WHERE i.owner_id=? AND i.id IN ({marks})", (owner, *chunk)),
            (f"SELECT item_id, revision_id FROM analysis_runs WHERE owner_id=? AND config_hash=? AND generation=0 "
             f"AND item_id IN ({marks})", (owner, policy["config_hash"] if policy else "", *chunk))])
        have = {(r["item_id"], r["revision_id"]) for r in existing}
        steps = []
        for row in rows:
            item, revision = row["item_id"], row["current_revision_id"]
            if revision is None:
                continue
            steps += [
                ("UPDATE knowledge_cards SET state='stale' WHERE owner_id=? AND item_id=? AND state='current' "
                 "AND revision_id<>?", (owner, item, revision)),
                # Re-selecting a revision restores its newest card rather than leaving finished work uncarded.
                ("UPDATE knowledge_cards SET state='current' WHERE owner_id=? AND id=(SELECT id FROM knowledge_cards "
                 "WHERE owner_id=? AND item_id=? AND revision_id=? AND state='stale' ORDER BY created_at DESC, id DESC "
                 "LIMIT 1) AND NOT EXISTS (SELECT 1 FROM knowledge_cards WHERE owner_id=? AND item_id=? "
                 "AND state='current')", (owner, owner, item, revision, owner, item)),
                ("UPDATE analysis_runs SET state='superseded', reason='revision_changed', updated_at=? "
                 f"WHERE owner_id=? AND item_id=? AND revision_id<>? AND state IN {OPEN_STATES}",
                 (iso(at), owner, item, revision))]
            if policy is not None and row["member"] and (item, revision) not in have:
                steps.append(_new_run(owner, item, revision, policy, 0, None, state["deletion_generation"], at))
        repo._batch(steps)


def reconcile(repo, owner, *, limit=200, at=None):
    """Queue at most ``limit`` current members lacking work under the usable policy (explicit, bounded)."""
    at = at or utcnow()
    if type(limit) is not int or not 1 <= limit <= MAX_BATCH:
        raise SafeError("invalid_request")
    with repo.transaction():
        policy = usable_policy(repo, owner, at)
        if policy is None:
            raise SafeError("policy_required")
        state = owner_state(repo, owner, at)
        missing = repo._batch([(
            f"SELECT e.item_id, e.revision_id FROM library_entries e WHERE e.owner_id=? AND {_MEMBER.format(a='e')} "
            "AND NOT EXISTS (SELECT 1 FROM analysis_runs r WHERE r.owner_id=e.owner_id AND r.item_id=e.item_id "
            "AND r.revision_id=e.revision_id AND r.config_hash=?) ORDER BY e.item_id LIMIT ?",
            (owner, policy["config_hash"], limit + 1))])[0]
        repo._batch([_new_run(owner, r["item_id"], r["revision_id"], policy, 0, None, state["deletion_generation"], at)
                     for r in missing[:limit]])
        return {"enqueued": min(len(missing), limit), "complete": len(missing) <= limit}


def create_batch(repo, owner, *, limit, client_operation_id, item_ids=None, at=None):
    """Freeze an explicit bounded target set (current revisions) and queue its missing work."""
    at = at or utcnow()
    if type(limit) is not int or not 1 <= limit <= MAX_BATCH or not isinstance(client_operation_id, str) \
            or not 8 <= len(client_operation_id) <= 64:
        raise SafeError("invalid_request")
    if item_ids is not None and (not isinstance(item_ids, list) or not 1 <= len(item_ids) <= limit
                                 or len(set(item_ids)) != len(item_ids)):
        raise SafeError("invalid_request")
    digest = hashlib.sha256(json.dumps({"limit": limit, "items": sorted(item_ids) if item_ids else None},
                                       sort_keys=True).encode()).hexdigest()
    with repo.transaction():
        prior = repo._batch([("SELECT * FROM learning_batches WHERE owner_id=? AND client_operation_id=?",
                              (owner, client_operation_id))])[0]
        if prior:
            if prior[0]["request_digest"] != digest:
                raise SafeError("idempotency_conflict")
            return batch_status(repo, owner, prior[0]["id"])
        policy = usable_policy(repo, owner, at)
        if policy is None:
            raise SafeError("policy_required")
        state = owner_state(repo, owner, at)
        base = f"SELECT e.item_id, e.revision_id FROM library_entries e WHERE e.owner_id=? AND {_MEMBER.format(a='e')}"
        if item_ids is None:
            targets = repo._batch([(base + " ORDER BY e.item_id LIMIT ?", (owner, limit))])[0]
        else:
            marks = ",".join("?" * len(item_ids))
            targets = repo._batch([(base + f" AND e.item_id IN ({marks}) ORDER BY e.item_id", (owner, *item_ids))])[0]
            if len(targets) != len(item_ids):
                raise SafeError("not_found")
        batch_id = uuid4().hex
        steps = [("INSERT INTO learning_batches VALUES (?,?,?,'active',?,?,?,?,?)",
                  (owner, batch_id, policy["id"], len(targets), client_operation_id, digest, iso(at), iso(at)))]
        steps += [("INSERT INTO learning_batch_items VALUES (?,?,?,?)", (owner, batch_id, t["item_id"],
                                                                         t["revision_id"])) for t in targets]
        repo._batch(steps)
        if targets:
            marks = ",".join("?" * len(targets))
            have = {(r["item_id"], r["revision_id"]) for r in repo._batch([(
                f"SELECT item_id, revision_id FROM analysis_runs WHERE owner_id=? AND config_hash=? "
                f"AND item_id IN ({marks})", (owner, policy["config_hash"], *[t["item_id"] for t in targets]))])[0]}
            repo._batch([_new_run(owner, t["item_id"], t["revision_id"], policy, 0, batch_id,
                                  state["deletion_generation"], at)
                         for t in targets if (t["item_id"], t["revision_id"]) not in have])
        return batch_status(repo, owner, batch_id)


def control_batch(repo, owner, batch_id, action, *, at=None):
    at = at or utcnow()
    transitions = {"pause": (("active",), "paused"), "resume": (("paused",), "active"),
                   "cancel": (("active", "paused"), "cancelled")}
    if action not in transitions:
        raise SafeError("invalid_request")
    with repo.transaction():
        rows = repo._batch([("SELECT * FROM learning_batches WHERE owner_id=? AND id=?", (owner, batch_id))])[0]
        if not rows:
            raise SafeError("not_found")
        allowed, target = transitions[action]
        if rows[0]["state"] not in allowed:
            raise SafeError("invalid_state")
        steps = [("UPDATE learning_batches SET state=?, updated_at=? WHERE owner_id=? AND id=?",
                  (target, iso(at), owner, batch_id))]
        if action == "pause":
            steps.append(("UPDATE analysis_runs SET state='approval_paused', reason='batch_paused', updated_at=? "
                          "WHERE owner_id=? AND batch_id=? AND state IN ('queued','retry_wait')",
                          (iso(at), owner, batch_id)))
        elif action == "resume":
            steps.append(("UPDATE analysis_runs SET state='queued', reason=NULL, updated_at=? WHERE owner_id=? "
                          "AND batch_id=? AND state='approval_paused' AND reason='batch_paused'",
                          (iso(at), owner, batch_id)))
        else:
            steps.append(("UPDATE analysis_runs SET state='cancelled', reason='batch_cancelled', updated_at=? "
                          f"WHERE owner_id=? AND batch_id=? AND state IN {OPEN_STATES}", (iso(at), owner, batch_id)))
        repo._batch(steps)
        return batch_status(repo, owner, batch_id)


def regenerate(repo, owner, item_id, client_operation_id, *, at=None):
    """Explicit regeneration: one new generation per idempotency key; the current card stays until success."""
    at = at or utcnow()
    if not isinstance(client_operation_id, str) or not 8 <= len(client_operation_id) <= 64:
        raise SafeError("invalid_request")
    with repo.transaction():
        prior = repo._batch([("SELECT * FROM analysis_runs WHERE owner_id=? AND client_operation_id=?",
                              (owner, client_operation_id))])[0]
        if prior:
            if prior[0]["item_id"] != item_id:
                raise SafeError("idempotency_conflict")
            return _run_dict(prior[0])
        policy = usable_policy(repo, owner, at)
        if policy is None:
            raise SafeError("policy_required")
        target = repo._batch([(f"SELECT e.item_id, e.revision_id FROM library_entries e WHERE e.owner_id=? "
                               f"AND e.item_id=? AND {_MEMBER.format(a='e')}", (owner, item_id))])[0]
        if not target:
            raise SafeError("not_found")
        revision = target[0]["revision_id"]
        generation = repo._batch([("SELECT coalesce(max(generation)+1,0) FROM analysis_runs WHERE owner_id=? "
                                   "AND item_id=? AND revision_id=? AND config_hash=?",
                                   (owner, item_id, revision, policy["config_hash"]))])[0][0][0]
        state = owner_state(repo, owner, at)
        repo._batch([_new_run(owner, item_id, revision, policy, generation, None, state["deletion_generation"], at,
                              client_operation_id)])
        return _run_dict(repo._batch([("SELECT * FROM analysis_runs WHERE owner_id=? AND client_operation_id=?",
                                       (owner, client_operation_id))])[0][0])


def _run_dict(row):
    return {k: row[k] for k in ("id", "item_id", "revision_id", "generation", "state", "reason", "attempts",
                                "batch_id", "created_at", "updated_at")}


# --- Claim, dispatch marker and finalize -------------------------------------

def _recover_expired(repo, owner, at):
    expired = repo._batch([("SELECT id, attempts FROM analysis_runs WHERE owner_id=? AND state='leased' "
                            "AND lease_expires_at<=?", (owner, iso(at)))])[0]
    steps = []
    for run in expired:
        if run["attempts"]:
            # Its newest attempt was marked dispatched: the call may have executed. Never redispatch.
            steps += [("UPDATE analysis_attempts SET state='uncertain', reason='lease_expired_after_dispatch' "
                       "WHERE owner_id=? AND run_id=? AND ordinal=? AND state='dispatched'",
                       (owner, run["id"], run["attempts"])),
                      ("UPDATE analysis_runs SET state='uncertain', reason='lease_expired_after_dispatch', "
                       "lease_owner=NULL, lease_expires_at=NULL, updated_at=? WHERE owner_id=? AND id=? "
                       "AND EXISTS (SELECT 1 FROM analysis_attempts a WHERE a.owner_id=? AND a.run_id=? "
                       "AND a.ordinal=? AND a.state='uncertain')",
                       (iso(at), owner, run["id"], owner, run["id"], run["attempts"]))]
        steps.append(("UPDATE analysis_runs SET state='queued', lease_owner=NULL, lease_expires_at=NULL, updated_at=? "
                      "WHERE owner_id=? AND id=? AND state='leased'", (iso(at), owner, run["id"])))
    repo._batch(steps)


def _input_problem(repo, owner, run, state):
    """Why the run's input is no longer eligible, or None (deletion, revision change, removal)."""
    if run["deletion_generation"] != state["deletion_generation"]:
        return "superseded", "deleted"
    current = repo._batch([(f"SELECT i.current_revision_id, {_MEMBER.format(a='i').replace('i.item_id', 'i.id')} "
                            "member FROM items i WHERE i.owner_id=? AND i.id=?", (owner, run["item_id"]))])[0]
    if not current:
        return "superseded", "deleted"
    if current[0]["current_revision_id"] != run["revision_id"]:
        return "superseded", "revision_changed"
    if not current[0]["member"]:
        return "cancelled", "removed"
    return None


def claim_next(repo, owner, session_id, *, at=None, lease_seconds=LEASE_SECONDS):
    """Lease the next due run under the usable policy, or return ``None``."""
    at = at or utcnow()
    with repo.transaction():
        _recover_expired(repo, owner, at)
        policy = usable_policy(repo, owner, at)
        if policy is None:
            return None
        state = owner_state(repo, owner, at)
        for _ in range(50):
            rows = repo._batch([(
                "SELECT r.* FROM analysis_runs r LEFT JOIN learning_batches b ON b.owner_id=r.owner_id "
                "AND b.id=r.batch_id WHERE r.owner_id=? AND r.config_hash=? AND (r.state IN ('queued','budget_paused') "
                "OR (r.state='retry_wait' AND r.next_attempt_at<=?)) AND (r.batch_id IS NULL OR b.state='active') "
                "ORDER BY r.next_attempt_at, r.created_at, r.id LIMIT 1",
                (owner, policy["config_hash"], iso(at)))])[0]
            if not rows:
                return None
            run = rows[0]
            problem = _input_problem(repo, owner, run, state)
            if problem:
                repo._batch([("UPDATE analysis_runs SET state=?, reason=?, updated_at=? WHERE owner_id=? AND id=?",
                              (*problem, iso(at), owner, run["id"]))])
                continue
            fence = state["fence"] + 1
            repo._batch([
                ("UPDATE owner_learning_state SET fence=?, updated_at=? WHERE owner_id=?", (fence, iso(at), owner)),
                ("UPDATE analysis_runs SET state='leased', lease_owner=?, lease_expires_at=?, fence=?, updated_at=? "
                 "WHERE owner_id=? AND id=? AND state=?",
                 (session_id, iso(at + timedelta(seconds=lease_seconds)), fence, iso(at), owner, run["id"],
                  run["state"]))])
            leased = repo._batch([("SELECT * FROM analysis_runs WHERE owner_id=? AND id=?", (owner, run["id"]))])[0][0]
            if leased["lease_owner"] != session_id or leased["fence"] != fence:
                raise SafeError("claim_conflict")
            return {"run": leased, "fence": fence, "policy": policy, "session_id": session_id}
        return None


def source_revision(repo, owner, run) -> SourceRevision:
    row = repo._batch([("SELECT content_json, quality_json FROM item_revisions WHERE owner_id=? AND item_id=? "
                        "AND id=?", (owner, run["item_id"], run["revision_id"]))])[0]
    if not row:
        raise SafeError("not_found")
    content, quality = json.loads(row[0]["content_json"]), json.loads(row[0]["quality_json"])
    return SourceRevision(run["revision_id"], content.get("original_text"), quality["body_state"],
                          (content.get("author") or {}).get("author"), None, bool(quality.get("possible_truncation")),
                          content.get("lang") or content.get("language"))


def _owns(repo, owner, claim, at):
    rows = repo._batch([("SELECT * FROM analysis_runs WHERE owner_id=? AND id=?", (owner, claim["run"]["id"]))])[0]
    if not rows:  # erased while the call was in flight
        return False, None
    run = rows[0]
    return (run["state"] == "leased" and run["lease_owner"] == claim["session_id"] and run["fence"] == claim["fence"]
            and parse_iso(run["lease_expires_at"]) > at), run


def finish_without_dispatch(repo, owner, claim, state, reason, *, at=None):
    """Release a lease with no provider contact (e.g. context_too_large, budget_exhausted)."""
    at = at or utcnow()
    with repo.transaction():
        owned, _run = _owns(repo, owner, claim, at)
        if owned:
            repo._batch([("UPDATE analysis_runs SET state=?, reason=?, lease_owner=NULL, lease_expires_at=NULL, "
                          "updated_at=? WHERE owner_id=? AND id=?", (state, reason, iso(at), owner, claim["run"]["id"]))])
        return owned


def begin_dispatch(repo, owner, claim, request, *, at=None, lease_seconds=LEASE_SECONDS):
    """Recheck everything, hold the worst-case budget and commit the dispatch marker. Returns the ordinal."""
    at = at or utcnow()
    try:
        with repo.transaction():
            owned, run = _owns(repo, owner, claim, at)
            if not owned:
                raise SafeError("lease_lost")
            policy = usable_policy(repo, owner, at)
            if policy is None or policy["config_hash"] != run["config_hash"]:
                raise SafeError("policy_required")
            state = owner_state(repo, owner, at)
            problem = _input_problem(repo, owner, run, state)
            if problem:
                raise SafeError(problem[1])
            if not 0 < request.input_token_estimate <= policy["max_input_tokens"]:
                raise SafeError("context_too_large")
            output_tokens = min(policy["max_output_tokens"], request.max_output_tokens)
            amount = budgets.worst_case_micros(policy, policy["max_input_tokens"], output_tokens)
            ordinal = run["attempts"] + 1
            if ordinal > MAX_ATTEMPTS:
                raise SafeError("attempts_exhausted")
            repo._batch([("INSERT INTO analysis_attempts VALUES (?,?,?,?,?,'dispatched',NULL,NULL,?,NULL,NULL,NULL,?,NULL)",
                          (owner, run["id"], ordinal, claim["fence"], claim["session_id"], amount, iso(at)))])
            budgets.reserve(repo, owner=owner, run_id=run["id"], ordinal=ordinal, account=state["budget_account"],
                            policy=policy, amount=amount, day=iso(at)[:10], batch_id=run["batch_id"],
                            session_id=claim["session_id"])
            repo._batch([("UPDATE analysis_runs SET attempts=?, lease_expires_at=?, updated_at=? WHERE owner_id=? "
                          "AND id=?", (ordinal, iso(at + timedelta(seconds=lease_seconds)), iso(at), owner, run["id"]))])
            return {"ordinal": ordinal, "policy": policy, "output_tokens": output_tokens}
    except SafeError as error:
        resolution = {"budget_exhausted": ("budget_paused", "budget_exhausted"),
                      "policy_required": ("approval_paused", "policy_required"),
                      "context_too_large": ("approval_paused", "context_too_large"),
                      "attempts_exhausted": ("failed", "attempts_exhausted"),
                      "deleted": ("superseded", "deleted"), "revision_changed": ("superseded", "revision_changed"),
                      "removed": ("cancelled", "removed")}.get(error.code)
        if resolution:
            finish_without_dispatch(repo, owner, claim, *resolution, at=at)
        raise


def finalize(repo, owner, claim, dispatch, result, revision: SourceRevision, *, fake: bool, at=None):
    """Commit the outcome of one dispatched attempt. Returns the run's new state (or ``fence_lost``)."""
    at = at or utcnow()
    ordinal, policy = dispatch["ordinal"], dispatch["policy"]
    with repo.transaction():
        owned, run = _owns(repo, owner, claim, at)
        attempt = repo._batch([("SELECT * FROM analysis_attempts WHERE owner_id=? AND run_id=? AND ordinal=?",
                                (owner, claim["run"]["id"], ordinal))])[0]
        if not owned or not attempt or attempt[0]["state"] != "dispatched":
            return "fence_lost"  # a recovery already made this attempt uncertain; nothing is published
        outcome, card, reason = card_outcome(result)
        usage = result.usage
        resolved = []
        if outcome == "completed":
            try:
                resolved = cards.resolve(card, text=revision.text, body_state=revision.body_state,
                                         truncated=revision.truncated)
            except ContractError as error:
                outcome, card, reason = "invalid_output", None, error.code
        if outcome in CHARGED_OUTCOMES and usage is not None and (
                usage.input_tokens > policy["max_input_tokens"] or usage.output_tokens > dispatch["output_tokens"]):
            outcome, card, reason = "uncertain", None, "usage_exceeds_reservation"
        if outcome in CHARGED_OUTCOMES and usage is None:
            outcome, card, reason = "uncertain", None, "missing_usage"
        state = owner_state(repo, owner, at)
        current_policy = usable_policy(repo, owner, at)
        problem = _input_problem(repo, owner, run, state)
        if problem is None and (current_policy is None or current_policy["config_hash"] != run["config_hash"]):
            problem = ("superseded", "policy_revoked")
        steps, publish = [], []
        spent = budgets.actual_micros(policy, usage.input_tokens, usage.output_tokens) if usage else None
        if outcome in CHARGED_OUTCOMES:
            budgets.settle(repo, owner, run["id"], ordinal, spent)
            attempt_state = "settled"
            if outcome == "completed" and problem is None:
                _card_id, publish = cards.publish_steps(
                    owner=owner, run=run, card=card, resolved=resolved, fake=fake,
                    persist_categories=bool(current_policy["persist_categories"]), at=iso(at))
                new_state, new_reason = ("completed_limited" if cards.outcome(card) == "limited" else "completed"), None
            elif outcome == "completed":
                new_state, new_reason = problem
            else:
                new_state, new_reason = "failed", reason
        elif outcome in ("not_sent", "rejected", "cancelled"):
            budgets.release(repo, owner, run["id"], ordinal)
            attempt_state, spent = "released", 0
            if outcome == "not_sent" and ordinal < MAX_ATTEMPTS and problem is None:
                new_state, new_reason = "retry_wait", reason
            else:
                new_state = "cancelled" if outcome == "cancelled" else "failed"
                new_reason = reason if outcome != "not_sent" or problem is None else problem[1]
        else:  # uncertain or rate_limited: keep the worst-case hold; never retry automatically
            attempt_state, spent, new_state, new_reason = "uncertain", None, "uncertain", reason
        next_at = at + timedelta(seconds=RETRY_BACKOFF[min(ordinal, len(RETRY_BACKOFF)) - 1])
        steps += [("UPDATE analysis_attempts SET state=?, outcome=?, reason=?, spent_micros=?, input_tokens=?, "
                   "output_tokens=?, settled_at=? WHERE owner_id=? AND run_id=? AND ordinal=?",
                   (attempt_state, result.outcome, reason[:64], spent, usage.input_tokens if usage else None,
                    usage.output_tokens if usage else None, iso(at), owner, run["id"], ordinal)),
                  ("UPDATE analysis_runs SET state=?, reason=?, lease_owner=NULL, lease_expires_at=NULL, "
                   "next_attempt_at=?, updated_at=? WHERE owner_id=? AND id=?",
                   (new_state, new_reason and new_reason[:64], iso(next_at), iso(at), owner, run["id"]))]
        repo._batch(steps + publish)
        if publish:
            # The new current card's suggestion may change effective labels and the search projection:
            # both commit with the card or not at all.
            repo._sync_organization(owner, {run["item_id"]})
            repo._sync_library(owner, {run["item_id"]})
        return new_state


# --- Read models ---------------------------------------------------------------

BUCKETS = ("waiting", "active", "retry", "paused", "uncertain", "failed", "full", "limited", "cancelled",
           "superseded")


def coverage(repo, owner, *, at=None):
    """Exactly one exclusive bucket per current library target, plus separate money/holds."""
    at = at or utcnow()
    with repo.snapshot():
        policy = usable_policy(repo, owner, at)
        config = policy["config_hash"] if policy else None
        # Full/limited only when a current card exists for the item's *current* revision (review D3).
        rows = repo._batch([(
            "SELECT s, c, count(*) n FROM (SELECT coalesce((SELECT r.state FROM analysis_runs r WHERE "
            "r.owner_id=e.owner_id AND r.item_id=e.item_id AND r.revision_id=e.revision_id "
            "AND (? IS NULL OR r.config_hash=?) ORDER BY r.generation DESC, r.created_at DESC, r.id DESC LIMIT 1), "
            "'none') s, EXISTS (SELECT 1 FROM knowledge_cards k WHERE k.owner_id=e.owner_id AND k.item_id=e.item_id "
            "AND k.revision_id=e.revision_id AND k.state='current') c "
            f"FROM library_entries e WHERE e.owner_id=? AND {_MEMBER.format(a='e')}) GROUP BY s, c",
            (config, config, owner))])[0]
        buckets = dict.fromkeys(BUCKETS, 0)
        unscheduled = 0
        mapping = {"leased": "active", "retry_wait": "retry", "approval_paused": "paused", "budget_paused": "paused",
                   "uncertain": "uncertain", "failed": "failed", "completed": "full", "completed_limited": "limited",
                   "cancelled": "cancelled", "superseded": "superseded"}
        for row in rows:
            state, count = row["s"], row["n"]
            if state in ("completed", "completed_limited") and not row["c"]:
                state = "superseded"  # finished work whose card is no longer current is not coverage
            if state == "none":
                buckets["waiting" if policy else "paused"] += count
                unscheduled += count
            elif state in ("queued", "retry_wait") and policy is None:
                buckets["paused"] += count
            elif state == "queued":
                buckets["waiting"] += count
            else:
                buckets[mapping[state]] += count
        targets = sum(buckets.values())
        account = repo._batch([("SELECT budget_account FROM owner_learning_state WHERE owner_id=?", (owner,))])[0]
        money = {"currency": policy["currency"] if policy else None, "day": None, "holds_micros": 0}
        if account:
            day_rows, holds = repo._batch([
                ("SELECT cap_micros, reserved_micros, spent_micros, cap_requests, used_requests FROM learning_budgets "
                 "WHERE budget_account=? AND kind='day' AND period_key=?", (account[0][0], iso(at)[:10])),
                ("SELECT coalesce(sum(reserved_micros),0) FROM learning_budgets WHERE budget_account=? AND kind='day'",
                 (account[0][0],))])
            if day_rows:
                money["day"] = {k: day_rows[0][k] for k in ("cap_micros", "reserved_micros", "spent_micros",
                                                            "cap_requests", "used_requests")}
            money["holds_micros"] = holds[0][0]
        reason = None if policy else ("policy_required" if latest_policy(repo, owner) is None else "policy_inactive")
        return {"targets": targets, "buckets": buckets, "unscheduled": unscheduled, "policy": _policy_dict(policy),
                "paused_reason": reason, "spend": money}


def batch_status(repo, owner, batch_id):
    rows = repo._batch([("SELECT * FROM learning_batches WHERE owner_id=? AND id=?", (owner, batch_id))])[0]
    if not rows:
        raise SafeError("not_found")
    batch = rows[0]
    counts = repo._batch([(
        "SELECT coalesce((SELECT r.state FROM analysis_runs r JOIN analysis_policies p ON p.owner_id=r.owner_id "
        "AND p.id=? WHERE r.owner_id=t.owner_id AND r.item_id=t.item_id AND r.revision_id=t.revision_id "
        "AND r.config_hash=p.config_hash ORDER BY r.generation DESC, r.created_at DESC LIMIT 1),'none') s, count(*) n "
        "FROM learning_batch_items t WHERE t.owner_id=? AND t.batch_id=? GROUP BY s",
        (batch["policy_id"], owner, batch_id))])[0]
    states = {r["s"]: r["n"] for r in counts}
    terminal = sum(n for s, n in states.items() if s in ("completed", "completed_limited", "failed", "cancelled",
                                                          "superseded"))
    return {"id": batch["id"], "state": batch["state"], "target_count": batch["target_count"], "states": states,
            "finished": terminal == batch["target_count"], "created_at": batch["created_at"]}


def list_batches(repo, owner, limit=25):
    rows = repo._batch([("SELECT id FROM learning_batches WHERE owner_id=? ORDER BY created_at DESC, id LIMIT ?",
                         (owner, min(max(limit, 1), 50)))])[0]
    return [batch_status(repo, owner, r["id"]) for r in rows]


def erase_learning_steps(repo, owner):
    """Owner erasure: convert holds to worst-case spend, delete derived/work rows, advance the fence.

    Budget rows and the opaque account survive (non-content), so erasure never resets a cap.
    Must run inside the erasure transaction with the erasure capability armed.
    """
    holds = repo._batch([("SELECT DISTINCT run_id, ordinal FROM budget_reservations WHERE owner_id=? AND state='held'",
                          (owner,))])[0]
    for hold in holds:
        budgets.charge_worst_case(repo, owner, hold["run_id"], hold["ordinal"])
    tables = ("claim_citations", "card_claims", "knowledge_cards", "classification_suggestions",
              "budget_reservations", "analysis_attempts", "analysis_runs", "learning_batch_items",
              "learning_batches", "analysis_policies")
    repo._batch([(f"DELETE FROM {table} WHERE owner_id=?", (owner,)) for table in tables]
                + [("UPDATE owner_learning_state SET deletion_generation=deletion_generation+1, updated_at=? "
                    "WHERE owner_id=?", (iso(utcnow()), owner))])
    return tables
