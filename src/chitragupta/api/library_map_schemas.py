"""Request and response models for the library map (topic-first Home) under `/api/v1/library-map`.

Requests forbid unknown fields and carry explicit bounds. Responses expose the owner's own tree, counts,
placements and bounded item summaries only: never source JSON, vectors or owner identifiers.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .learn_schemas import LearnBudget
from .schemas import ItemId, ItemSummary, Request, Response

NodeName = Annotated[str, StringConstraints(min_length=1, max_length=60)]
Keyword = Annotated[str, StringConstraints(min_length=1, max_length=40)]
Origin = Literal["auto", "sarvam", "manual"]
Reason = Literal["keyword_and_meaning", "clear_meaning", "github_link", "keyword", "like_confirmed", "sarvam", "owner",
                 "candidate"]


class MapNode(Response):
    id: ItemId
    name: str
    description: str
    depth: int = Field(ge=0, le=2, description="0 category, 1 topic, 2 subtopic")
    origin: Literal["seed", "user"]
    version: int = Field(ge=1, description="Send as If-Match to edit or archive")
    keywords: list[str]
    github: bool = Field(description="Inside the GitHub category")
    item_count: int = Field(ge=0, description="Current, non-removed posts placed here or below")
    children: list[MapNode]


class YourTopic(Response):
    id: ItemId
    name: str
    item_count: int = Field(ge=0)


class OrganizeJob(Response):
    id: ItemId
    kind: Literal["organize", "decide"]
    trigger: Literal["import", "owner"]
    state: Literal["queued", "running", "done", "failed", "cancelled"]
    total: int = Field(ge=0)
    done: int = Field(ge=0)
    placed: int = Field(ge=0)
    review: int = Field(ge=0)
    unsorted: int = Field(ge=0)
    item_limit: int | None
    max_micros: int | None
    spent_micros: int = Field(ge=0)
    calls: int = Field(ge=0)
    error: str | None
    created_at: str
    updated_at: str
    finished_at: str | None


class LibraryMap(Response):
    seeded: bool = Field(description="False until the library is organized for the first time")
    total_items: int = Field(ge=0)
    organized_items: int = Field(ge=0)
    placed_items: int = Field(ge=0)
    review_count: int = Field(ge=0)
    unsorted_count: int = Field(ge=0)
    categories: list[MapNode]
    your_topics: list[YourTopic] = Field(description="Your earlier topics (manual and card suggestions)")
    job: OrganizeJob | None


class PathEntry(Response):
    id: ItemId
    name: str


class NodeDetail(Response):
    id: ItemId
    name: str
    description: str
    depth: int = Field(ge=0, le=2)
    origin: Literal["seed", "user"]
    version: int = Field(ge=1)
    keywords: list[str]
    github: bool
    item_count: int = Field(ge=0)


class NodeChild(Response):
    id: ItemId
    name: str
    item_count: int = Field(ge=0)
    depth: int = Field(ge=0, le=2)


class PlacementReason(Response):
    node_id: ItemId
    name: str
    origin: Origin
    reason: Reason


class NodeItem(Response):
    item: ItemSummary
    placements: list[PlacementReason]


class NodePage(Response):
    node: NodeDetail
    path: list[PathEntry]
    children: list[NodeChild]
    items: list[NodeItem]
    total: int = Field(ge=0)
    next_cursor: str | None


class Placement(Response):
    node_id: ItemId
    path: list[PathEntry]
    origin: Origin
    reason: Reason
    score: float | None


class Suggestion(Response):
    node_id: ItemId
    path: list[PathEntry]
    score: float | None


class Placed(Response):
    node_id: ItemId
    path: list[PathEntry]
    origin: Origin
    reason: Reason


class ReviewEntry(Response):
    item: ItemSummary
    suggestions: list[Suggestion]
    placed: list[Placed] = Field(description="Already placed elsewhere (e.g. under GitHub)")


class ReviewPage(Response):
    status: Literal["review", "unsorted"]
    items: list[ReviewEntry]
    total: int = Field(ge=0)
    next_cursor: str | None


class ItemPlacements(Response):
    status: Literal["placed", "review", "unsorted", "not_organized"]
    decided_by: Literal["local", "sarvam", "owner"] | None
    placed: list[Placement]
    suggested: list[Placement]
    rejected: list[Placement]


class SearchTopic(Response):
    id: ItemId
    path: list[str]
    item_count: int = Field(ge=0)
    depth: int = Field(ge=0, le=2)


PassageKind = Literal["post", "readme", "evidence", "report", "learn_answer", "library_answer"]


class SearchPassage(Response):
    kind: PassageKind
    heading: str | None
    excerpt: str = Field(description="The matching paragraph (shortened around the first query word)")


class SearchItem(Response):
    item: ItemSummary
    matched: list[Literal["words", "meaning"]]
    passage: SearchPassage | None = Field(default=None, description="The best matching paragraph inside this item "
                                          "(a README section or an earlier Learn answer), when it adds to the excerpt")


class SearchResearch(Response):
    session_id: str
    kind: PassageKind
    title: str | None
    excerpt: str


class MapSearch(Response):
    query: str
    topics: list[SearchTopic]
    meaning_used: bool = Field(description="False when the local embedding model is not set up (words only)")
    items: list[SearchItem]
    research: list[SearchResearch] = Field(default_factory=list,
                                           description="Matching research evidence and accepted reports")


class OrganizeSetup(Response):
    embeddings_ready: bool
    embeddings_issue: str | None
    embedding_model: str
    sarvam_ready: bool
    sarvam_issue: str | None


class DecideInfo(Response):
    posts_per_call: int = Field(ge=1)
    call_worst_micros: int = Field(ge=0, description="Worst-case cost of one full Sarvam request")


class MapStatus(Response):
    job: OrganizeJob | None
    running: bool
    pending_items: int = Field(ge=0, description="New or changed posts not organized yet")
    total_items: int = Field(ge=0)
    organized_items: int = Field(ge=0)
    review_count: int = Field(ge=0)
    unsorted_count: int = Field(ge=0)
    setup: OrganizeSetup
    budget: LearnBudget = Field(description="The shared Sarvam allowance (Learn and decisions)")
    decide: DecideInfo


class DecideRequest(Request):
    item_limit: int = Field(ge=1, le=200)
    max_micros: int = Field(ge=1, le=100_000_000, description="Most this job may spend from the shared allowance")


class NodeCreate(Request):
    parent_id: ItemId | None = None
    name: NodeName
    description: Annotated[str, StringConstraints(max_length=400)] = ""
    keywords: list[Keyword] = Field(default_factory=list, max_length=12)


class NodeUpdate(Request):
    name: NodeName
    description: Annotated[str, StringConstraints(max_length=400)]
    keywords: list[Keyword] = Field(max_length=12)


class NodeView(Response):
    id: ItemId
    parent_id: ItemId | None
    depth: int = Field(ge=0, le=2)
    name: str
    description: str
    keywords: list[str]
    origin: Literal["seed", "user"]
    state: Literal["active", "archived"]
    version: int = Field(ge=1)


class ArchiveResult(Response):
    archived_nodes: int = Field(ge=1)
    affected_items: int = Field(ge=0)


class PlacementChange(Request):
    node_id: ItemId
    action: Literal["accept", "reject"]
