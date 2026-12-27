"""Request and response models for `/api/v1` (plan sections 7 and 8).

Requests forbid unknown fields and carry explicit bounds. Responses expose only
reviewed fields: never raw source JSON, envelopes, owner identifiers or paths.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ItemId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Timestamp = Annotated[str, Field(description="UTC ISO 8601 timestamp")]
Intent = Literal["learn", "research", "try", "opportunity", "reference"]
WorkflowState = Literal["inbox", "in_progress", "archived"]
BodyState = Literal["text_present", "metadata_only"]
RunStatus = Literal["staged", "committing", "completed", "failed", "refused"]
Outcome = Literal["accepted", "partial", "quarantined", "duplicate", "conflict"]
Effect = Literal["inserted", "promoted", "unchanged", "duplicate", "conflict", "quarantined"]
Topic = Annotated[str, StringConstraints(min_length=1, max_length=40)]
CategoryId = Literal["technology", "science", "business_economics", "politics_policy", "career_learning", "other"]
LabelOrigin = Literal["manual", "suggested"]

ErrorCode = Literal[
    "unauthenticated", "csrf_failed", "origin_rejected", "host_rejected", "not_found", "invalid_request",
    "invalid_search_query", "version_mismatch", "revision_changed", "upload_changed", "import_in_progress",
    "payload_too_large", "unsupported_media_type", "rate_limited", "migration_required",
    "database_unavailable", "internal_error", "invalid_json", "invalid_envelope", "count_mismatch",
    "input_too_large", "too_many_records", "invalid_record_container", "invalid_envelope_type",
    "invalid_export_timestamp", "confirmation_mismatch",
    "policy_required", "provider_not_verified", "budget_exhausted", "context_too_large", "idempotency_conflict",
    "invalid_state", "operation_uncertain", "stale_input", "permission_required",
    "topic_exists",
    "session_closed", "research_fetch_disabled", "too_many_resources", "resource_not_in_item", "url_invalid",
    "url_port_refused", "citation_mismatch",
    "research_ai_unavailable", "run_in_progress", "too_many_runs", "no_shareable_evidence",
    "learn_disabled", "learn_key_missing", "learn_retention_unconfirmed", "learn_key_file_invalid",
    "answer_in_progress",
    "library_map_unavailable", "embeddings_unavailable", "embedding_model_missing", "embedding_model_mismatch",
    "github_unavailable", "github_token_missing", "github_token_file_invalid",
    "learn_training_unconfirmed", "feature_budget_exhausted", "run_budget_exhausted", "nothing_relevant",
    "search_unavailable", "ai_provider_failed",
]


class Response(BaseModel):
    # Responses always carry every field, so defaults stay required in the exported contract.
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ErrorDetail(Response):
    code: ErrorCode


class ErrorBody(Response):
    error: ErrorDetail


class Health(Response):
    status: Literal["ok", "migration_required"]


class SessionState(Response):
    authenticated: Literal[True] = True
    csrf_token: Annotated[str, StringConstraints(min_length=32, max_length=128)]
    expires_at: Timestamp


class SessionRequest(Request):
    """Exactly one of: the one-time launch token printed by ``serve``, or the owner passphrase (D-83)."""
    launch_token: Annotated[str, StringConstraints(min_length=16, max_length=128)] | None = None
    passphrase: Annotated[str, StringConstraints(min_length=1, max_length=512)] | None = None

    @model_validator(mode="after")
    def _exactly_one(self):
        if (self.launch_token is None) == (self.passphrase is None):
            raise ValueError("one_credential")
        return self


class Annotation(Response):
    user_title: str | None = None
    intent_override_set: bool = False
    intent: Intent | None = None
    topics_override_set: bool = False
    topics: list[Topic] = Field(default_factory=list, max_length=10)
    workflow_state: WorkflowState = "inbox"
    note: str = ""
    version: int = Field(ge=0)
    updated_at: Timestamp | None = None


class AnnotationUpdate(Request):
    user_title: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    intent_override_set: bool = False
    intent: Intent | None = None
    topics_override_set: bool = False
    topics: list[Topic] = Field(default_factory=list, max_length=10)
    workflow_state: WorkflowState = "inbox"
    note: Annotated[str, StringConstraints(max_length=4000)] = ""


class Media(Response):
    url: str
    kind: str | None


class EffectiveIntent(Response):
    value: Intent
    origin: LabelOrigin


class EffectiveTopic(Response):
    id: ItemId
    name: str
    origin: LabelOrigin


class EffectiveCategory(Response):
    id: CategoryId
    origin: LabelOrigin


class Labels(Response):
    """Effective labels (Phase 3 M2): the user's manual choice wins, an explicit empty choice included;
    otherwise the suggestion of the current card made from the current revision. `origin` says which."""
    intent: EffectiveIntent | None
    topics: list[EffectiveTopic]
    categories: list[EffectiveCategory]


class CategoryOverride(Response):
    """The user's manual category choice; `override_set` with no categories is a deliberate empty choice."""
    override_set: bool
    categories: list[CategoryId] = Field(max_length=6)


def no_labels() -> Labels:
    """The API always serializes computed labels; like `Learning`'s defaults, this only keeps pre-M2
    repository/mock shapes valid. The exported contract still marks the field required."""
    return Labels(intent=None, topics=[], categories=[])


class RepoBrief(Response):
    """A starred GitHub repository's card facts (``ItemSummary.source == "github"``)."""
    full_name: str
    html_url: str
    language: str | None
    stargazers: int | None = Field(description="Stars when last synced")
    starred: bool = Field(description="False once the owner unstarred it on GitHub (kept here)")
    starred_at: Timestamp | None
    unstarred_at: Timestamp | None
    readme_state: Literal["present", "missing", "not_text"]
    archived: bool
    topics: list[str]


class ItemSummary(Response):
    id: ItemId
    source: Literal["x", "github"] = Field(default="x", description="x: a saved post; github: a starred repository "
                                           "(author_label is its full name, published_at its star date)")
    repo: RepoBrief | None = None
    author_label: str | None
    author_handle: str | None
    published_at: Timestamp | None
    imported_at: Timestamp
    excerpt: Annotated[str, Field(max_length=280)]
    body_state: BodyState
    possible_truncation: bool
    conflict_count: int = Field(ge=0)
    intent: Intent | None
    workflow_state: WorkflowState
    user_title: str | None
    topics: list[Topic]
    removed: bool
    link_count: int = Field(ge=0)
    media_count: int = Field(ge=0)
    media: Annotated[list[Media], Field(max_length=4, description="First media references; the browser decides "
                                        "display eligibility and the server never fetches them")]
    labels: Labels = Field(default_factory=no_labels)


class ItemPage(Response):
    items: list[ItemSummary]
    total: int = Field(ge=0, description="Items matching the filters; at most 500 for search")
    next_cursor: str | None


class Link(Response):
    url: str
    origin: Literal["structured", "text_extracted", "relationship"]
    transport: Literal["https", "http"]


class Relationships(Response):
    is_reply: bool | None
    is_quote: bool | None
    is_retweet: bool | None
    in_reply_to_user: str | None
    quoted_url: str | None


class Quality(Response):
    body_state: BodyState
    possible_truncation: bool
    enriched_reported: bool | None
    issues: list[str]


class Metrics(Response):
    """Captured observations from the export, not verified engagement."""
    replies: int | None
    retweets: int | None
    likes: int | None
    bookmarks: int | None
    views: int | None
    quotes: int | None


class Learning(Response):
    """Routine-card summary for the item's current revision (Phase 3 M1).

    The API always serializes every field; defaults only keep the Phase 2 placeholder shape valid.
    """
    state: Literal["not_enabled", "none", "queued", "active", "retry", "paused", "uncertain", "failed",
                   "completed", "completed_limited", "cancelled", "superseded"]
    reason: Annotated[str, StringConstraints(min_length=1, max_length=64)] | None = None
    card_id: ItemId | None = Field(None, description="The current card for the current revision, if any")
    fake: bool = Field(False, description="True when that card came from the offline fake provider")


class ItemDetail(Response):
    id: ItemId
    canonical_url: str
    text: str
    author_label: str | None
    author_handle: str | None
    published_at: Timestamp | None
    exported_at: Timestamp | None
    imported_at: Timestamp
    language: str | None
    links: list[Link]
    media: list[Media]
    hashtags: list[str]
    mentions: list[str]
    relationships: Relationships
    quality: Quality
    metrics: Metrics
    annotation: Annotation
    current_revision_id: ItemId
    conflict_count: int = Field(ge=0)
    removed: bool
    learning: Learning
    labels: Labels = Field(default_factory=no_labels)
    category_override: CategoryOverride = Field(
        default_factory=lambda: CategoryOverride(override_set=False, categories=[]))


class RevisionSummary(Response):
    id: ItemId
    created_at: Timestamp
    schema_version: str
    is_current: bool
    is_selected_by_user: bool


class RevisionList(Response):
    revisions: list[RevisionSummary]


class RevisionDetail(Response):
    id: ItemId
    created_at: Timestamp
    schema_version: str
    text: str
    author_label: str | None
    published_at: Timestamp | None
    links: list[Link]
    media: list[Media]


class CurrentRevisionRequest(Request):
    revision_id: ItemId
    expected_current_revision_id: ItemId


class Observation(Response):
    run_id: ItemId
    ordinal: int = Field(ge=0)
    adapter: str
    adapter_version: str
    normalizer_version: str
    run_completed_at: Timestamp | None
    outcome: Outcome
    effect: Effect
    issues: list[str]
    link_origins: list[Literal["structured", "text_extracted", "relationship"]]
    metrics: Metrics


class Provenance(Response):
    observations: list[Observation]


class RemovalState(Response):
    removed: bool


class OutcomeCounts(Response):
    accepted: int = Field(ge=0)
    partial: int = Field(ge=0)
    quarantined: int = Field(ge=0)
    duplicate: int = Field(ge=0)
    conflict: int = Field(ge=0)


class EffectCounts(Response):
    inserted: int = Field(ge=0)
    promoted: int = Field(ge=0)
    unchanged: int = Field(ge=0)
    duplicate: int = Field(ge=0)
    conflict: int = Field(ge=0)
    quarantined: int = Field(ge=0)


class QualityCounts(Response):
    """Overlapping counters, unlike the exclusive outcome buckets."""
    text_bearing: int = Field(ge=0)
    metadata_only: int = Field(ge=0)
    enriched: int = Field(ge=0)
    not_enriched: int = Field(ge=0)
    enrichment_unknown: int = Field(ge=0)


class RecordOutcome(Response):
    ordinal: int = Field(ge=0)
    outcome: Outcome
    effect: Effect | None
    issues: list[str]
    item_id: ItemId | None


class ImportPreview(Response):
    file_digest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    total: int = Field(ge=0)
    outcomes: OutcomeCounts
    effects: EffectCounts
    quality: QualityCounts
    records: list[RecordOutcome]


class ImportRun(Response):
    id: ItemId
    status: RunStatus
    created_at: Timestamp
    completed_at: Timestamp | None
    total: int = Field(ge=0)
    outcomes: OutcomeCounts
    effects: EffectCounts


class ImportRunPage(Response):
    runs: list[ImportRun]
    next_cursor: str | None


class ImportRunDetail(Response):
    run: ImportRun
    records: list[RecordOutcome]
    next_cursor: str | None


class ErasurePreview(Response):
    items: int = Field(ge=0)
    revisions: int = Field(ge=0)
    collections: int = Field(ge=0)
    import_runs: int = Field(ge=0)
    annotations: int = Field(ge=0)
    confirmation_phrase: str


class ErasureRequest(Request):
    confirmation: Annotated[str, StringConstraints(min_length=1, max_length=64)]


class ErasureResult(Response):
    items: int = Field(ge=0)
    revisions: int = Field(ge=0)
    collections: int = Field(ge=0)
    import_runs: int = Field(ge=0)
    annotations: int = Field(ge=0)
