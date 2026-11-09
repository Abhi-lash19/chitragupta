"""Ask My Library and connections request/response models (plan S5). Never prompts, excerpts or keys."""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .learn_schemas import LearnBudget, LearnContextRef, LearnSetup, LearnState, UsageSource
from .schemas import ItemId, ItemSummary, Request, Response, Timestamp

Relation = Literal["builds_on", "alternative_to", "contradicts", "same_idea", "uses", "related", "unrelated"]


class AskQuestion(Request):
    text: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    conversation_id: ItemId | None = None
    general: bool = Field(default=False, description="Answer from general knowledge (after nothing saved matched)")


class AskMessage(Response):
    id: ItemId
    role: Literal["user", "assistant"]
    content: str = Field(max_length=40000)
    state: LearnState
    reason: str | None
    created_at: Timestamp
    completed_at: Timestamp | None
    mode: Literal["library", "general"] | None = Field(description="library: from saved things; general: labelled "
                                                       "general knowledge the owner asked for")
    provider: str | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    cost_micros: int | None
    usage_source: UsageSource | None
    unverified_quotes: int | None = Field(description="Quoted passages not found in the excerpts it was given")
    unknown_citations: int | None = Field(description="Citation labels removed because they named nothing given")
    calls: int | None
    context: list[LearnContextRef] = Field(default=[], description="The saved things this answer was given (L1…)")


class AskConversationSummary(Response):
    id: ItemId
    title: str
    created_at: Timestamp
    updated_at: Timestamp


class AskConversation(AskConversationSummary):
    messages: list[AskMessage]


class AskHome(Response):
    conversations: list[AskConversationSummary]
    setup: LearnSetup
    budget: LearnBudget


class AskEvent(Response):
    """One streamed line: started (question and empty answer), delta, ping, done (settled answer)."""
    type: Literal["started", "delta", "ping", "done"]
    text: str | None
    question: AskMessage | None
    answer: AskMessage | None
    budget: LearnBudget | None
    conversation_id: ItemId | None


class SharedConcept(Response):
    concept_id: ItemId
    label: str
    quote_here: str | None = Field(description="Where this item mentions it (exact text)")
    quote_there: str | None = Field(description="Where the other item mentions it (exact text)")


class ItemConnection(Response):
    item: ItemSummary
    similarity: float | None = Field(description="Cosine similarity of the two items' meaning vectors (0–1)")
    reasons: list[str] = Field(description="meaning, concepts, shared_topic, same_author")
    relation: Relation | None = Field(description="The relationship shown: the owner's correction, else Prism's type")
    relation_origin: Literal["owner", "model"] | None = Field(description="Who set the relation shown")
    uncertain: bool = Field(description="Prism's type is low-confidence or contradicts strong shared evidence")
    confidence: float | None
    explanation: str | None = Field(description="Sarvam's short explanation (generated text), when requested")
    outdated: bool = Field(description="An item changed since the relation or explanation was made")
    feedback: Literal["confirmed", "corrected"] | None = Field(description="The owner's feedback on this pair")
    feedback_outdated: bool = Field(description="An item changed since the owner gave that feedback")
    shared_concepts: list[SharedConcept] = Field(description="Concepts both items mention (knowledge graph)")
    strength: Literal["strong", "moderate", "weak"] = Field(
        description="strong: specific shared evidence (or your confirmation); moderate: some shared evidence or the "
                    "same topic; weak: only similar wording, the same author or the same library-map topic")
    kind: Literal["shared_concepts", "same_topic", "similar", "duplicate", "owner", "same_author", "shared_topic"] = \
        Field(description="What the connection rests on")
    why: str = Field(description="Plain-English reason, from the stored evidence only (no model)")


class Connections(Response):
    item_id: ItemId
    connections: list[ItemConnection]
    embeddings_ready: bool
