"""Knowledge graph, discoveries, learning path, citation checks and web-search status (D-78; local backend only).

Concept mentions and shared concepts always carry the exact source text they were found in. Model output (Prism
judgements, Sarvam suggestions) is labelled as such and kept apart from saved content. Progress is only what the
owner set; nothing here reports inferred mastery.
"""
from typing import Literal

from pydantic import Field

from .schemas import ItemId, ItemSummary, Request, Response, Timestamp

Progress = Literal["learning", "known", "not_interested"]
EdgeRelation = Literal["builds_on", "alternative_to", "contradicts", "same_idea", "uses", "related"]
SourceKind = Literal["post", "readme", "evidence"]


class BriefSpan(Response):
    start: int
    end: int
    quote: str
    heading: str | None


class BriefExplanation(Response):
    idea: str
    evidence: str
    application: str
    quote: str


class ItemBrief(Response):
    enrichment: Literal["off", "eligible", "running", "ready", "unavailable"] = "off"
    explanation: BriefExplanation | None = None
    item_id: ItemId
    revision: str
    kind: Literal["post", "readme"]
    state: Literal["extract", "limited_context"]
    spans: list[BriefSpan]
    attribution: str
    limitation: str


class RelationBody(Response):
    start_a: int | None = None
    end_a: int | None = None
    start_b: int | None = None
    end_b: int | None = None
    origin: Literal["owner","model"] = "model"
    status: Literal["supported", "insufficient"]
    relation: EdgeRelation
    sentence: str
    quote_a: str
    quote_b: str
    contribution_a: str
    contribution_b: str
    version: str
    interpretation: bool


class EvidenceRelation(Response):
    a: ItemId
    b: ItemId
    revision_a: str
    revision_b: str
    body: RelationBody
    model: str
    created_at: Timestamp


class SourceNode(Response):
    item: ItemSummary
    revision: str
    original_url: str | None


class SuggestedTopic(Response):
    id: ItemId
    label: str
    items: list[ItemId]


class Neighborhood(Response):
    anchor: ItemId | None
    generation: str | None
    nodes: list[SourceNode]
    relations: list[EvidenceRelation]
    candidates: list[ItemId]
    topics: list[SuggestedTopic]


class ConceptNode(Response):
    id: ItemId
    label: str
    sources: int = Field(description="Saved sources that mention it")
    progress: Progress | None


class ConceptLink(Response):
    a: ItemId
    b: ItemId
    weight: int = Field(description="Saved sources that mention both")


class GraphOverview(Response):
    concepts: list[ConceptNode]
    links: list[ConceptLink]
    concept_count: int
    edges: int = Field(description="Evidence-backed connections between saved items")
    sources: int = Field(description="Saved sources the graph has read")
    pending: bool = Field(description="New or changed sources are still being added")
    discoveries: int = Field(description="Discoveries waiting for your response")


class ConceptMention(Response):
    kind: SourceKind
    item: ItemSummary | None = Field(description="The saved post or repository, if the mention is in one")
    session_id: ItemId | None = Field(description="The research session, if the mention is in a research extract")
    quote: str = Field(description="The exact text the concept was found in")


class RelatedConcept(Response):
    id: ItemId
    label: str
    shared_sources: int


class Concept(Response):
    id: ItemId
    label: str
    sources: int
    active: bool = Field(description="False when too rare, too common, or rejected by you")
    feedback: Literal["confirmed", "rejected", "corrected"] | None
    progress: Progress | None
    mentions: list[ConceptMention]
    related: list[RelatedConcept]


class ItemConcept(Response):
    id: ItemId
    label: str
    sources: int
    quote: str = Field(description="Where this item mentions it (exact text)")
    progress: Progress | None


class ItemConcepts(Response):
    item_id: ItemId
    concepts: list[ItemConcept]


class FeedbackIn(Request):
    target: Literal["edge", "concept", "mention"] = Field(
        description="edge: two items (a, b); concept: a concept (a; b empty); mention: concept a in item b")
    a_id: ItemId
    b_id: ItemId | Literal[""] = ""
    action: Literal["confirmed", "rejected", "corrected"] | None = Field(description="None clears your feedback")
    relation: EdgeRelation | None = Field(default=None, description="For a corrected edge")
    label: str | None = Field(default=None, min_length=1, max_length=80, description="For a corrected concept")


class FeedbackOut(Response):
    target: Literal["edge", "concept", "mention"]
    a_id: ItemId
    b_id: str
    action: Literal["confirmed", "rejected", "corrected"] | None
    updated_items: int = Field(description="Items whose connections were recomputed")


class SharedEvidence(Response):
    concept_id: ItemId
    label: str
    quote_a: str | None = Field(description="Exact text in item A")
    quote_b: str | None = Field(description="Exact text in item B")


Strength = Literal["strong", "moderate", "weak"]


class Discovery(Response):
    id: ItemId
    state: Literal["new", "useful", "not_useful", "dismissed"]
    score: float
    similarity: float | None
    why: str = Field(description="Plain-English reason from the stored evidence (no model)")
    terms: list[str] = Field(description="Specific terms both items mention, most telling first")
    item_a: ItemSummary
    item_b: ItemSummary
    trigger_item_id: ItemId = Field(description="The new or changed item that led to it")
    shared: list[SharedEvidence]
    created_at: Timestamp


class DiscoveryList(Response):
    discoveries: list[Discovery]
    open: int


class DiscoveryUpdate(Request):
    state: Literal["useful", "not_useful", "dismissed"]


class ProgressEntry(Response):
    id: ItemId
    label: str
    status: Progress
    active: bool


class Reason(Response):
    id: ItemId
    label: str


class EvidenceItem(Response):
    item: ItemSummary
    quote: str


class RecommendationEvidence(Response):
    items: int = Field(description="Saved items that mention it")
    authors: int = Field(description="Different authors among them")
    repositories: int = Field(description="Starred repositories among them")


class NextStep(Response):
    action: Literal["explore_repository", "read", "explain"]
    item_id: ItemId | None = Field(description="The saved item to start with, if any")
    text: str


class Recommendation(Response):
    id: ItemId
    label: str
    score: float
    because: list[Reason] = Field(description="Concepts you are learning or know that appear with it")
    items: list[EvidenceItem] = Field(description="Saved items that mention it, with the exact text")
    memory_match: bool = Field(description="A confirmed learning memory names it")
    why: str = Field(description="Plain-English reason from counts you can check (no model)")
    evidence: RecommendationEvidence
    next_step: NextStep
    explained: bool = Field(description="An explanation was generated for it earlier (GET .../explanation)")


class LearningPath(Response):
    basis: Literal["progress", "library"] = Field(description="progress: from what you marked; library: nothing "
                                                              "marked yet, so from what you saved most about")
    progress: list[ProgressEntry]
    next: list[Recommendation]


class ProgressIn(Request):
    status: Progress | None = Field(description="None clears it")


class CorrectionIn(Request):
    action: Literal["not_relevant", "later"] | None = Field(description="None undoes the correction")


class SuggestionSource(Response):
    label: str
    kind: SourceKind
    item_id: ItemId | None
    session_id: ItemId | None
    title: str | None


class Experiment(Response):
    title: str
    why: str
    steps: list[str]
    sources: list[str]


class Application(Response):
    title: str
    description: str
    sources: list[str]


class Suggestion(Response):
    id: ItemId
    generated: Literal[True] = Field(description="Written by a model from your saved excerpts; not saved content")
    model: str
    created_at: Timestamp | None = None
    sources: list[SuggestionSource]
    experiments: list[Experiment]
    applications: list[Application]


class SuggestionList(Response):
    concept_id: ItemId
    suggestions: list[Suggestion]


class CitationCheck(Response):
    label: str
    sentence: str = Field(description="The answer's sentence that cites the label (markers removed)")
    verdict: Literal["supported", "contradicted", "insufficient"] | None = Field(
        description="Prism's judgement of the cited excerpt against the sentence (not proof)")
    confidence: float | None


class CitationSummary(Response):
    supported: int
    contradicted: int
    insufficient: int


class CitationChecks(Response):
    message_id: ItemId
    feature: Literal["learn", "ask"]
    checks: list[CitationCheck]
    summary: CitationSummary


class WebSearchStatus(Response):
    configured: bool = Field(description="A well-formed Tavily key is set up (its value is never shown)")
    issue: Literal["web_search_not_configured", "web_search_key_invalid"] | None
    today: int
    month: int
    day_cap: int
    month_cap: int


class GroundedPoint(Response):
    point: str = Field(description="What your saved text says (model wording)")
    sources: list[str] = Field(description="The labels (S1…, or A/B) it relies on; uncited points are dropped")


class ExplanationSource(Response):
    label: str
    item_id: ItemId | None
    kind: SourceKind | None = None
    session_id: ItemId | None = None
    title: str | None = None


class ExplanationBase(Response):
    generated: Literal[True] = Field(description="Written by a model from your saved text; not saved content")
    model: str
    created_at: Timestamp
    outdated: bool = Field(description="A source changed since; ask again for a current one")
    cached: bool = Field(description="Returned from storage without a new model call")
    sources: list[ExplanationSource]


class ConceptExplanation(ExplanationBase):
    meaning: str = Field(description="Interpretation: what it is, in general terms (general knowledge)")
    in_your_library: list[GroundedPoint]
    why_it_matters: str = Field(description="Interpretation")
    next_step: str = Field(description="Interpretation")


class PairExplanation(ExplanationBase):
    relationship: Literal["builds_on", "alternative_to", "contradicts", "same_idea", "uses", "related", "weak",
                          "unrelated"] = Field(description="The model's judgement (may say weak or unrelated)")
    summary: str
    points: list[GroundedPoint]
    why_it_matters: str = Field(description="Interpretation")
    explore_next: str = Field(description="Interpretation")


class ConceptExplanationView(Response):
    explanation: ConceptExplanation | None


class PairExplanationView(Response):
    explanation: PairExplanation | None


class PairSide(Response):
    id: ItemId
    label: str


class SharedSource(Response):
    kind: SourceKind
    item: ItemSummary | None = Field(description="The saved post or repository, if the source is one")
    session_id: ItemId | None = Field(description="The research session, if the source is a research extract")
    quote_a: str = Field(description="The exact text concept a was found in")
    quote_b: str = Field(description="The exact text concept b was found in")


class ConceptPairEvidence(Response):
    """One line of the concept map: the saved sources that mention both concepts, with exact quotes."""
    a: PairSide
    b: PairSide
    shared: int = Field(ge=0, description="Saved sources that mention both (the line's weight)")
    sources: list[SharedSource] = Field(description="Up to 12 of them, strongest mentions first")
