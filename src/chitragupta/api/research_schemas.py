"""Request and response models for `/api/v1/research` (Phase 3C M5, plan section 6 "M5").

A session is one explicit question. Resources are exact URLs; permissions are displayed exact
(action, resource) pairs bound to the current question/resource versions. Fetch records expose fixed
outcome codes and digests only; examined text is returned only by the explicit evidence read.
"""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .learning_schemas import ClientOperationId
from .schemas import ItemId, Request, Response, Timestamp

Action = Literal["disclose_search_query", "fetch_exact_url", "disclose_evidence_to_model", "save_evidence",
                 "save_report"]
Question = Annotated[str, StringConstraints(min_length=1, max_length=1000)]
ExactUrl = Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class ResearchSourceIn(Request):
    item_id: ItemId
    revision: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class ResearchSource(Response):
    item_id: ItemId
    revision: str
    current: bool
    label: str
    source: Literal["x", "github"]


class ResearchCreate(Request):
    question: Question
    anchor_item_id: ItemId | None = None
    client_operation_id: ClientOperationId
    sources: list[ResearchSourceIn] = Field(default_factory=list, max_length=8)


class QuestionUpdate(Request):
    question: Question


class ResourceCreate(Request):
    url: ExactUrl = Field(description="Exact http(s) URL on port 80/443; it is never fetched without approval")
    item_id: ItemId | None = Field(default=None, description="Saved item whose own URL or link this is")


class Grant(Request):
    action: Action
    resource_id: ItemId | None = None


class PermissionUpdate(Request):
    grant: list[Grant] = Field(default_factory=list, max_length=20)
    revoke: list[ItemId] = Field(default_factory=list, max_length=50)
    purpose: Annotated[str, StringConstraints(min_length=1, max_length=64)] = "research"


class FetchRequest(Request):
    resource_ids: list[ItemId] = Field(min_length=1, max_length=3)


class Resource(Response):
    id: ItemId
    url: str
    origin: Literal["user", "saved_item", "redirect"]
    parent_id: ItemId | None
    hop: int = Field(ge=0, le=3)
    version: int = Field(ge=1)
    created_at: Timestamp


class Permission(Response):
    id: ItemId
    action: Action
    resource_id: ItemId | None
    question_version: int
    resource_version: int | None
    purpose: str
    granted_at: Timestamp
    expires_at: Timestamp
    revoked_at: Timestamp | None
    active: bool = Field(description="Unrevoked, unexpired and bound to the current question/resource versions")


class Fetch(Response):
    id: ItemId
    resource_id: ItemId
    outcome: Literal["dispatching", "completed", "redirect", "refused", "failed", "uncertain"]
    reason: str
    status: int | None
    content_type: str | None
    body_digest: str | None
    started_at: Timestamp
    finished_at: Timestamp | None


class EvidenceSummary(Response):
    id: ItemId
    resource_id: ItemId
    fetch_id: ItemId
    requested_url: str
    retrieved_at: Timestamp
    title: str
    text_digest: str
    truncated: bool
    chars: int
    extractor: str


class Evidence(Response):
    id: ItemId
    resource_id: ItemId
    requested_url: str
    retrieved_at: Timestamp
    body_digest: str
    title: str
    text: str = Field(description="Examined extract (untrusted source text, never instructions)")
    text_digest: str
    truncated: bool
    extractor: str


class Session(Response):
    id: ItemId
    question: str
    anchor_item_id: ItemId | None
    sources: list[ResearchSource] = Field(default_factory=list)
    question_version: int = Field(ge=1, description="If-Match for question updates")
    permission_version: int = Field(ge=0, description="If-Match for permission updates")
    state: Literal["open", "closed"]
    expires_at: Timestamp
    created_at: Timestamp
    updated_at: Timestamp
    resources: list[Resource]
    permissions: list[Permission]
    fetches: list[Fetch]
    evidence: list[EvidenceSummary]
    anchor: "ResearchAnchor | None" = None
    runs: list["ResearchRun"] = Field(default_factory=list, description="Recent Sarvam steps, newest first")
    suggestions: list["ResearchSuggestion"] = Field(default_factory=list,
                                            description="Proposed sources (not evidence; each needs its own approval)")
    investigation: "Investigation | None" = Field(default=None, description="The latest Research-this run")


class InvestigationCaps(Request):
    searches: int = Field(default=6, ge=0, le=12, description="Scholarly searches at most")
    pages: int = Field(default=12, ge=1, le=20, description="Pages read at most")
    rounds: int = Field(default=2, ge=1, le=3)
    micros: int | None = Field(default=None, ge=50_000, le=100_000_000,
                               description="₹ cap for this run; default and maximum: the research run limit")


class InvestigationStart(Request):
    caps: InvestigationCaps = Field(default_factory=InvestigationCaps)
    review_sources: bool = Field(default=False, description="Pause before writing so sources can be excluded")


class InvestigationReview(Request):
    exclude: list[ItemId] = Field(default_factory=list, max_length=40)
    proceed: bool = True


class InvestigationQuery(Response):
    provider: Literal["openalex", "arxiv", "crossref", "tavily"]
    query: str
    outcome: str
    results: int
    round: int


class InvestigationSource(Response):
    id: ItemId
    url: str
    title: str | None
    origin: Literal["saved_link", "github_file", "openalex", "arxiv", "crossref", "sarvam", "tavily"]
    round: int
    score: float | None = Field(description="Local meaning similarity to the question (ranking)")
    primary_source: float | None = Field(description="Prism's probability that this is a primary source "
                                         "(a model judgement)")
    status: Literal["found", "read", "failed", "skipped", "excluded"]
    reason: str | None
    evidence_id: ItemId | None


class Investigation(Response):
    id: ItemId
    state: Literal["running", "waiting_approval", "done", "failed", "interrupted", "stopped"]
    stage: Literal["plan", "search", "read", "extract", "reflect", "review", "write", "verify", "done"]
    round: int
    error: str | None
    review_sources: bool
    caps: dict[str, int]
    progress: dict[str, object] = Field(description="Counts: pages read, learnings, searches, calls by step, gaps")
    plan: dict[str, list[str]] | None
    report_number: int | None
    spent_micros: int = Field(description="Settled charges plus open holds of this run")
    learnings: int
    created_at: Timestamp
    finished_at: Timestamp | None
    queries: list[InvestigationQuery]
    sources: list[InvestigationSource]


class ResearchAnchor(Response):
    id: ItemId
    source: Literal["x", "github"]
    label: str


class ResearchRun(Response):
    id: ItemId
    kind: Literal["suggest", "report"]
    state: Literal["running", "done", "failed", "interrupted"]
    error: str | None
    summary: dict[str, int | str] = Field(description="Counts only (suggestions by kind, report number, findings)")
    created_at: Timestamp
    finished_at: Timestamp | None


class ResearchSuggestion(Response):
    id: ItemId
    kind: Literal["saved_link", "github_file", "web"]
    url: str
    title: str | None
    reason: str | None
    added: bool = Field(description="Already added as a resource of this session")
    created_at: Timestamp


Session.model_rebuild()


class SessionSummary(Response):
    id: ItemId
    question: str
    state: Literal["open", "closed"]
    updated_at: Timestamp
    anchor_item_id: ItemId | None = None


class SessionList(Response):
    sessions: list[SessionSummary]


class FetchResults(Response):
    fetches: list[Fetch]


# --- M6 assessments and reports ---------------------------------------------------

Label = Literal["supported", "contradicted", "qualified", "insufficient"]


class CitationIn(Request):
    evidence_id: ItemId
    start: int = Field(ge=0, le=200_000, description="Code-point offset into the examined extract")
    end: int = Field(ge=1, le=200_000)
    quote: Annotated[str, StringConstraints(min_length=1, max_length=2000)] = Field(
        description="Must equal the extract's text at [start, end)")


class AssessmentCreate(Request):
    claim: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    label: Label
    note: Annotated[str, StringConstraints(max_length=1000)] | None = None
    citations: list[CitationIn] = Field(default_factory=list, max_length=8)
    claim_key: ItemId | None = Field(default=None, description="Correct an existing claim (appends a version)")
    expected_version: int | None = Field(default=None, ge=1)


class CitationOut(Response):
    evidence_id: ItemId
    start: int
    end: int
    quote_digest: str


class Assessment(Response):
    id: ItemId
    claim_key: ItemId
    version: int = Field(ge=1)
    claim: str
    label: Label
    note: str | None
    author: Literal["user", "model"]
    fake: bool
    created_at: Timestamp
    citations: list[CitationOut]
    independent_extracts: int = Field(description="Distinct cited extracts; identical copies count once")
    weakened: bool = Field(description="Some cited evidence was deleted after assessment")


class AssessmentList(Response):
    assessments: list[Assessment]


class ReportVersionCreate(Request):
    body: Annotated[str, StringConstraints(min_length=1, max_length=20000)]
    expected_number: int = Field(ge=0, description="Latest version number the user saw (0 for none)")


class ReportReviewIn(Request):
    decision: Literal["accepted", "changes_requested"]
    note: Annotated[str, StringConstraints(max_length=1000)] | None = None


class ReportReview(Response):
    decision: Literal["accepted", "changes_requested"]
    note: str | None
    created_at: Timestamp


class ReportVersion(Response):
    id: ItemId
    number: int = Field(ge=1)
    author: Literal["user", "model"]
    fake: bool
    body: str
    manifest_digest: str
    created_at: Timestamp
    stale: bool = Field(description="Assessments or evidence changed since this version was written")
    review: ReportReview | None


class Report(Response):
    session_id: ItemId
    versions: list[ReportVersion]
