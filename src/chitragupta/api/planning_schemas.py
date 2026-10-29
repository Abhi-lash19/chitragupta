"""Request and response models for connections, brainstorms and action plans (Phase 3D M7).

Connections name exact shared evidence; brainstorms are always labelled speculative; plans are bounded,
versioned and attributed. No model here can describe, schedule or perform the execution of a step.
"""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .learning_schemas import ClientOperationId
from .schemas import ItemId, Request, Response, Timestamp

Line = Annotated[str, StringConstraints(min_length=1, max_length=300)]
StepStatus = Literal["todo", "doing", "done", "skipped"]


class ConnectionReason(Response):
    kind: Literal["shared_topic", "same_author"]
    topic: str | None = None
    author_handle: str | None = None


class Connection(Response):
    item_a: ItemId
    item_b: ItemId
    reasons: list[ConnectionReason]
    reason_digest: str
    method: Literal["shared_topic_or_author"]


class ConnectionList(Response):
    connections: list[Connection]


class Dismissal(Request):
    item_a: ItemId
    item_b: ItemId


class BrainstormBody(Request):
    uses: list[Line] = Field(default_factory=list, max_length=10)
    alternatives: list[Line] = Field(default_factory=list, max_length=10)
    assumptions: list[Line] = Field(default_factory=list, max_length=10)
    missing_evidence: list[Line] = Field(default_factory=list, max_length=10)
    risks: list[Line] = Field(default_factory=list, max_length=10)


class BrainstormCreate(Request):
    question: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    item_ids: list[ItemId] = Field(min_length=1, max_length=8, description="Explicitly selected items")
    client_operation_id: ClientOperationId


class BrainstormVersionCreate(Request):
    body: BrainstormBody
    expected_number: int = Field(ge=0)


class Availability(Response):
    item_id: ItemId
    available: bool = Field(description="False once the item is removed or erased")


class BrainstormVersion(Response):
    id: ItemId
    number: int
    author: Literal["user", "model"]
    fake: bool
    created_at: Timestamp
    uses: list[str]
    alternatives: list[str]
    assumptions: list[str]
    missing_evidence: list[str]
    risks: list[str]


class Brainstorm(Response):
    id: ItemId
    question: str
    created_at: Timestamp
    speculative: Literal[True]
    items: list[Availability]
    versions: list[BrainstormVersion]


class BrainstormSummary(Response):
    id: ItemId
    question: str
    created_at: Timestamp
    versions: int


class BrainstormList(Response):
    brainstorms: list[BrainstormSummary]


class Step(Request):
    id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] = Field(description="Stable step ID")
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    detail: Annotated[str, StringConstraints(max_length=1000)] = ""
    status: StepStatus = "todo"


class PlanBody(Request):
    goal: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    references: list[ItemId] = Field(default_factory=list, max_length=20)
    assumptions: list[Line] = Field(default_factory=list, max_length=10)
    prerequisites: list[Line] = Field(default_factory=list, max_length=10)
    risks: list[Line] = Field(default_factory=list, max_length=10)
    success_criteria: list[Line] = Field(default_factory=list, max_length=10)
    steps: list[Step] = Field(default_factory=list, max_length=30)


class PlanCreate(Request):
    body: PlanBody
    brainstorm_id: ItemId | None = None
    client_operation_id: ClientOperationId


class PlanUpdate(Request):
    body: PlanBody


class StepUpdate(Request):
    status: StepStatus


class PlanControl(Request):
    action: Literal["pause", "resume", "abandon"]


class StepOut(Response):
    id: str
    title: str
    detail: str
    status: StepStatus


class PlanBodyOut(Response):
    goal: str
    references: list[ItemId]
    assumptions: list[str]
    prerequisites: list[str]
    risks: list[str]
    success_criteria: list[str]
    steps: list[StepOut]


class PlanVersionSummary(Response):
    id: ItemId
    number: int
    author: Literal["user", "model"]
    fake: bool
    created_at: Timestamp


class PlanVersion(PlanVersionSummary):
    body: PlanBodyOut


class Plan(Response):
    id: ItemId
    state: Literal["active", "paused", "abandoned"]
    version: int = Field(ge=1, description="Send as If-Match on the next change")
    brainstorm_id: ItemId | None
    created_at: Timestamp
    updated_at: Timestamp
    body: PlanBodyOut
    references: list[Availability]
    versions: list[PlanVersionSummary]


class PlanSummary(Response):
    id: ItemId
    state: Literal["active", "paused", "abandoned"]
    version: int
    updated_at: Timestamp
    goal: str


class PlanList(Response):
    plans: list[PlanSummary]
