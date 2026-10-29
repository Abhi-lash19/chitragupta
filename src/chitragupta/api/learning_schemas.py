"""Request and response models for `/api/v1` routine learning (Phase 3 M1, plan section 4 "APIs").

Requests forbid unknown fields, carry explicit bounds and never name an owner.
Responses expose derived state only: no source text, prompts, provider output,
credentials, lease owners or owner identifiers. Citations are spans plus a quote
digest; the quoted text is read from the item's own revision.
"""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .schemas import ItemId, Request, Response, Timestamp

ClientOperationId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,64}$")]
Reason = Annotated[str, StringConstraints(min_length=1, max_length=64)]
Micros = Annotated[int, Field(ge=0, le=10**15)]
RunState = Literal["queued", "approval_paused", "budget_paused", "leased", "retry_wait", "uncertain", "failed",
                   "completed", "completed_limited", "cancelled", "superseded"]
BatchState = Literal["active", "paused", "cancelled", "completed"]
PausedReason = Literal["policy_required", "policy_inactive"]


class PolicyUpdate(Request):
    """A complete new policy version; bounds mirror the backend validation."""
    provider: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    price_in_mtok_micros: Micros
    price_out_mtok_micros: Micros
    margin_percent: int = Field(ge=0, le=100)
    max_input_tokens: int = Field(ge=1, le=32000)
    max_output_tokens: int = Field(ge=1, le=8000)
    day_cap_micros: Micros
    batch_cap_micros: Micros
    session_cap_micros: Micros
    day_request_cap: int = Field(ge=1, le=100000)
    expires_at: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    disclose_source: bool
    persist_cards: bool
    persist_categories: bool


class Policy(Response):
    id: ItemId
    version: int = Field(ge=1)
    state: Literal["active", "superseded", "revoked"]
    provider: Literal["fake", "openrouter", "groq", "sarvam"]
    fake: bool
    config_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    disclose_source: bool
    persist_cards: bool
    persist_categories: bool
    currency: str
    price_in_mtok_micros: Micros
    price_out_mtok_micros: Micros
    margin_percent: int = Field(ge=0, le=100)
    max_input_tokens: int = Field(ge=1)
    max_output_tokens: int = Field(ge=1)
    day_cap_micros: Micros
    batch_cap_micros: Micros
    session_cap_micros: Micros
    day_request_cap: int = Field(ge=1)
    expires_at: Timestamp
    created_at: Timestamp


class PolicyState(Response):
    policy: Policy | None = Field(description="The latest policy version (it may be superseded or revoked)")
    allowed_providers: list[Literal["fake", "openrouter"]] = Field(max_length=4, description="Providers this server can verify")


class Buckets(Response):
    """Exactly one exclusive bucket per current library target."""
    waiting: int = Field(ge=0)
    active: int = Field(ge=0)
    retry: int = Field(ge=0)
    paused: int = Field(ge=0)
    uncertain: int = Field(ge=0)
    failed: int = Field(ge=0)
    full: int = Field(ge=0)
    limited: int = Field(ge=0)
    cancelled: int = Field(ge=0)
    superseded: int = Field(ge=0)


class DaySpend(Response):
    cap_micros: Micros
    reserved_micros: Micros
    spent_micros: Micros
    cap_requests: int = Field(ge=0)
    used_requests: int = Field(ge=0)


class Spend(Response):
    currency: str | None
    day: DaySpend | None
    holds_micros: Micros


class Coverage(Response):
    targets: int = Field(ge=0)
    buckets: Buckets
    unscheduled: int = Field(ge=0)
    policy: Policy | None
    paused_reason: PausedReason | None
    spend: Spend


class ReconcileRequest(Request):
    limit: int = Field(ge=1, le=1000)


class ReconcileResult(Response):
    enqueued: int = Field(ge=0)
    complete: bool


class BatchRequest(Request):
    client_operation_id: ClientOperationId
    limit: int = Field(ge=1, le=1000)
    item_ids: list[ItemId] | None = Field(None, min_length=1, max_length=1000)


class BatchControl(Request):
    action: Literal["pause", "resume", "cancel"]


class Batch(Response):
    id: ItemId
    state: BatchState
    target_count: int = Field(ge=0)
    states: dict[RunState | Literal["none"], int] = Field(description="Latest run state per frozen target")
    finished: bool
    created_at: Timestamp


class BatchList(Response):
    batches: list[Batch] = Field(max_length=50)


class RegenerateRequest(Request):
    client_operation_id: ClientOperationId


class Run(Response):
    id: ItemId
    item_id: ItemId
    revision_id: ItemId
    generation: int = Field(ge=0)
    state: RunState
    reason: Reason | None
    attempts: int = Field(ge=0, le=3)
    batch_id: ItemId | None
    created_at: Timestamp
    updated_at: Timestamp


class CitationSpan(Response):
    revision_id: ItemId
    start: int = Field(ge=0, description="Code-point offset into the cited revision's text")
    end: int = Field(ge=1)
    quote_digest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class CardClaim(Response):
    id: Literal["c1", "c2", "c3", "c4"]
    label: Literal["source_report", "inference", "recommendation", "unknown"] = Field(
        description="Never a verification: source claims stay distinct from verified evidence")
    text: Annotated[str, StringConstraints(max_length=300)]
    citations: list[CitationSpan] = Field(max_length=3)


class CardBlock(Response):
    kind: Literal["summary", "explanation"]
    text: Annotated[str, StringConstraints(max_length=1000)]
    claim_ids: list[Literal["c1", "c2", "c3", "c4"]] = Field(max_length=4)


class Card(Response):
    id: ItemId
    item_id: ItemId
    revision_id: ItemId
    run_id: ItemId
    title: Annotated[str, StringConstraints(max_length=120)]
    blocks: list[CardBlock] = Field(max_length=4)
    limitations: list[Literal["metadata_only", "truncated_source", "ambiguous_source", "non_english",
                              "insufficient_context"]] = Field(max_length=5)
    abstained: bool
    outcome: Literal["full", "limited"]
    fake: bool = Field(description="Offline fake-provider output; never a real analysis")
    state: Literal["current", "stale", "superseded"]
    created_at: Timestamp
    claims: list[CardClaim] = Field(max_length=4)


class CardList(Response):
    cards: list[Card] = Field(max_length=20)
