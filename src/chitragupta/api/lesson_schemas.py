"""Request and response models for `/api/v1` lessons and the tutor (Phase 3 M3, plan section 5 "M3").

Requests forbid unknown fields, carry explicit bounds and never name an owner. Sources are chosen
explicitly by item and the exact revision the user saw; a model can never add one. Responses expose the
owner's own lesson text, source/revision ids and spans: never source JSON, prompts, provider output or
owner identifiers. `fake` marks offline fake-provider output, which is never a real analysis.
"""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .learning_schemas import ClientOperationId, RunState
from .schemas import ItemId, Request, Response, Timestamp

Depth = Literal["intro", "standard", "deep"]
SectionKind = Literal["overview", "explanation", "example", "analogy", "exercise", "summary"]
TutorAction = Literal["ask", "explain_simply", "show_example", "go_deeper", "practice"]
ProgressState = Literal["opened", "in_progress", "completed"]
# The tutor run's idempotency key is `tutor-<turn_key>` (at most 64 characters).
TurnKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,58}$")]
TurnText = Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class SourceSelection(Request):
    item_id: ItemId
    revision_id: ItemId = Field(description="The revision the user selected; it must still be the item's current one")


class LessonCreate(Request):
    title: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    objective: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    depth: Depth
    sources: list[SourceSelection] = Field(min_length=1, max_length=8)
    client_operation_id: ClientOperationId


class LessonSource(Response):
    ordinal: int = Field(ge=1, le=8)
    item_id: ItemId
    revision_id: ItemId
    stale: bool = Field(description="The item's current revision is no longer the selected one")


class LessonVersion(Response):
    id: ItemId
    number: int = Field(ge=1)
    author: Literal["generated", "user"]
    fake: bool = Field(description="Offline fake-provider output; never a real analysis")
    created_at: Timestamp
    stale: bool = Field(description="A selected source's current revision changed after this version")


class SectionCitation(Response):
    item_id: ItemId
    revision_id: ItemId
    start: int = Field(ge=0, description="Code-point offset into the cited revision's text")
    end: int = Field(ge=1)


class LessonSection(Response):
    ordinal: int = Field(ge=1, le=12)
    kind: SectionKind
    title: str
    body: str
    label: Literal["source_supported", "explanatory", "user_interpretation"] = Field(
        description="Only source_supported sections restate a selected source; the others carry no source claim")
    citations: list[SectionCitation]


class SectionProgress(Response):
    version_id: ItemId
    section: int = Field(ge=1, le=12)
    state: ProgressState
    version: int = Field(ge=1, description="Send as If-Match to change this section's progress")


class Lesson(Response):
    id: ItemId
    title: str
    objective: str
    depth: Depth
    version: int = Field(ge=1, description="Send as expected_version to author a new version")
    current_version_id: ItemId | None
    shown_version_id: ItemId | None = Field(description="The version whose sections are returned")
    sources: list[LessonSource] = Field(max_length=8)
    versions: list[LessonVersion]
    sections: list[LessonSection] = Field(max_length=12)
    progress: list[SectionProgress]


class LessonSummary(Response):
    id: ItemId
    title: str
    depth: Depth
    updated_at: Timestamp
    has_version: bool


class LessonList(Response):
    lessons: list[LessonSummary] = Field(max_length=50)


class RegenerateVersion(Request):
    mode: Literal["regenerate"]
    client_operation_id: ClientOperationId


class AuthoredSection(Request):
    kind: SectionKind
    title: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    body: Annotated[str, StringConstraints(min_length=1, max_length=4000)]


class AuthoredVersion(Request):
    """A user-attributed version: its text is labelled the user's interpretation, never evidence."""
    mode: Literal["authored"]
    expected_version: int = Field(ge=1, description="The lesson version this edit was based on")
    sections: list[AuthoredSection] = Field(min_length=1, max_length=12)


VersionRequest = Annotated[RegenerateVersion | AuthoredVersion, Field(discriminator="mode")]


class QueuedRun(Response):
    run_id: ItemId
    state: RunState


class RegeneratedVersion(Response):
    mode: Literal["regenerate"]
    run: QueuedRun = Field(description="The queued generation; it never replaces a user-authored current version")


class AuthoredVersionResult(Response):
    mode: Literal["authored"]
    lesson: Lesson


VersionResult = Annotated[RegeneratedVersion | AuthoredVersionResult, Field(discriminator="mode")]


class ProgressUpdate(Request):
    version_id: ItemId
    section: int = Field(ge=1, le=12)
    state: ProgressState


class TutorMessage(Response):
    id: ItemId
    role: Literal["user", "assistant"]
    action: TutorAction | Literal["answer"]
    text: str
    state: Literal["current"]
    reply_to_id: ItemId | None
    fake: bool = Field(description="Offline fake-provider output; never a real analysis")
    created_at: Timestamp


class TutorMessageList(Response):
    messages: list[TutorMessage] = Field(max_length=200)


class TutorTurn(Request):
    turn_key: TurnKey = Field(description="Repeating a key returns the same turn; it never adds another")
    action: TutorAction
    text: TurnText


class TutorEdit(Request):
    turn_key: TurnKey = Field(description="A new key for the replacement turn")
    text: TurnText


class TurnAccepted(Response):
    message_id: ItemId
    run_id: ItemId
    state: RunState
