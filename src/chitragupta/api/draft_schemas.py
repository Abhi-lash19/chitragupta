"""Request and response models for model-assisted drafts (Phase 3C/3D M6/M7).

A draft is a queued run plus, once processed, a *proposal* labelled with its author (model) and fake
flag. Proposals are never applied automatically; adoption names the version the user saw.
"""
from typing import Literal

from pydantic import Field

from .learning_schemas import ClientOperationId
from .schemas import ItemId, Request, Response, Timestamp

DraftKind = Literal["research_draft", "brainstorm", "plan"]
Label = Literal["supported", "qualified", "contradicted", "insufficient"]


class DraftCreate(Request):
    kind: DraftKind
    parent_id: ItemId = Field(description="Research session, brainstorm or plan ID")
    client_operation_id: ClientOperationId


class DraftCitation(Response):
    evidence_id: ItemId
    start: int
    end: int
    quote: str


class DraftClaim(Response):
    text: str
    label: Label
    citations: list[DraftCitation]


class ResearchDraftBody(Response):
    version: Literal[1]
    outcome: Label
    answer: str
    claims: list[DraftClaim]
    limitations: list[str]
    follow_ups: list[str]


class BrainstormDraftBody(Response):
    version: Literal[1]
    uses: list[str]
    alternatives: list[str]
    assumptions: list[str]
    missing_evidence: list[str]
    risks: list[str]


class DraftStep(Response):
    title: str
    detail: str


class PlanDraftBody(Response):
    version: Literal[1]
    goal: str
    assumptions: list[str]
    prerequisites: list[str]
    risks: list[str]
    success_criteria: list[str]
    steps: list[DraftStep]


class Proposal(Response):
    state: Literal["proposed", "adopted", "dismissed"]
    author: Literal["model"]
    fake: bool
    body: ResearchDraftBody | BrainstormDraftBody | PlanDraftBody


class DraftRun(Response):
    run_id: ItemId
    kind: DraftKind
    parent_id: ItemId
    state: Literal["queued", "approval_paused", "budget_paused", "leased", "retry_wait", "uncertain", "failed",
                   "completed", "cancelled", "superseded"]
    reason: str | None
    created_at: Timestamp
    updated_at: Timestamp


class Draft(DraftRun):
    proposal: Proposal | None


class DraftList(Response):
    drafts: list[Draft]


class Adopted(Response):
    kind: DraftKind
    parent_id: ItemId
