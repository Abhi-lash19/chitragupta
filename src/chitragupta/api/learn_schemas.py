"""Learn request/response models. Responses carry the owner's own conversation, never prompts or keys."""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .schemas import ItemId, Request, Response, Timestamp

LearnState = Literal["complete", "streaming", "failed", "interrupted"]
UsageSource = Literal["reported", "worst_case", "not_sent"]
SetupIssue = Literal["learn_disabled", "learn_key_missing", "learn_retention_unconfirmed", "learn_key_file_invalid",
                     "learn_training_unconfirmed"]


class LearnQuestion(Request):
    text: Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class LearnSourceRef(Response):
    """Exactly what an answer about a repository was given: its README revision or a file at a commit."""
    kind: Literal["readme", "file"]
    path: str | None = Field(description="README or file path in the repository")
    ref: str = Field(description="readme: the saved README revision id; file: the exact commit sha")
    blob_sha: str | None = Field(description="Git blob sha of the README or file that was read")


class LearnContextRef(Response):
    """Another saved thing this answer was given (cited in the text as [L1], [L2], …)."""
    label: str = Field(pattern=r"^L[1-9][0-9]{0,2}$")
    kind: Literal["post", "readme", "evidence", "report", "learn_answer", "library_answer"]
    item_id: ItemId | None = Field(description="The saved post or repository it came from, if any")
    session_id: ItemId | None = Field(description="The research session it came from, if any")
    title: str | None
    via: str | None = Field(default=None, max_length=40,
                            description="The knowledge-graph relation that brought it in, e.g. 'builds_on (owner)'")


class LearnMessage(Response):
    id: ItemId
    role: Literal["user", "assistant"]
    content: str = Field(max_length=40000)
    state: LearnState
    reason: str | None = Field(description="Fixed reason code for a failed or interrupted answer")
    created_at: Timestamp
    completed_at: Timestamp | None
    revision_id: ItemId | None = Field(description="The exact source revision this turn was asked/answered from")
    provider: str | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None = Field(description="Includes reasoning tokens, which are billed as output")
    reasoning_tokens: int | None
    cost_micros: int | None = Field(description="Charged cost in micro-rupees (₹1 = 1,000,000)")
    usage_source: UsageSource | None = Field(description="reported by the provider, worst case when unknown, "
                                                         "or not_sent when refused before execution")
    unverified_quotes: int | None = Field(description="Quoted passages in a complete answer not found in the post")
    calls: int | None = Field(description="Provider calls this answer used (continuations included)")
    sources: list[LearnSourceRef] = Field(default=[], description="Repository answers: the README revision and "
                                          "source files (path, commit, blob) given to the model; empty for posts")
    context: list[LearnContextRef] = Field(default=[], description="Other saved things given to the model for this "
                                           "answer, with the labels it may cite; empty when none were relevant")


class LearnBudget(Response):
    cap_micros: int
    spent_micros: int
    reserved_micros: int
    remaining_micros: int
    requests: int
    request_cap: int


class LearnSetup(Response):
    provider: str
    model: str
    ready: bool
    issue: SetupIssue | None


class LearnConversation(Response):
    item_id: ItemId
    current_revision_id: ItemId | None
    conversation_id: ItemId | None
    messages: list[LearnMessage]
    budget: LearnBudget
    setup: LearnSetup


class LearnEvent(Response):
    """One line of the `application/x-ndjson` answer stream."""
    type: Literal["started", "delta", "ping", "done"]
    text: str | None = Field(description="delta: the next piece of the answer")
    question: LearnMessage | None = Field(description="started: the new question (null when an answer is continued)")
    answer: LearnMessage | None = Field(description="started: the answer so far; done: the settled answer")
    budget: LearnBudget | None = Field(description="done: the allowance after settlement")
