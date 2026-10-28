"""Request and response models for `/api/v1` organization and discovery (Phase 3 M2, plan section 4 "M2").

Requests forbid unknown fields, carry explicit bounds and never name an owner. Responses expose the
owner's own labels, counts and bounded item summaries only: never source JSON or owner identifiers.
"""
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .schemas import CategoryId, CategoryOverride, ItemId, ItemSummary, Labels, Request, Response

TopicName = Annotated[str, StringConstraints(min_length=1, max_length=40)]


class Category(Response):
    id: CategoryId
    label: str
    item_count: int = Field(ge=0, description="Current, non-removed items carrying this effective category")


class CategoryList(Response):
    categories: list[Category]


class Topic(Response):
    id: ItemId
    name: str
    version: int = Field(ge=1, description="Send as If-Match to rename, merge or delete")


class TopicEntry(Topic):
    manual_count: int = Field(ge=0)
    suggested_count: int = Field(ge=0)


class TopicPage(Response):
    topics: list[TopicEntry]
    next_after: str | None = Field(description="Pass as `after` for the next page")


class TopicCreate(Request):
    name: TopicName


class TopicRename(Request):
    name: TopicName


class TopicMerge(Request):
    target_id: ItemId
    preview: bool = False


class TopicMergeResult(Response):
    affected_items: int = Field(ge=0)
    target: Topic | None = Field(description="Null for a preview")


class TopicDeleteResult(Response):
    affected_items: int = Field(ge=0, description="Items whose membership was (or, in a preview, would be) removed")


class CategoryUpdate(Request):
    """`override_set: true` with an empty list deliberately clears categories; `false` returns to suggestions."""
    override_set: bool
    categories: list[CategoryId] = Field(default_factory=list, max_length=6)


class CategoryState(Response):
    category_override: CategoryOverride
    version: int = Field(ge=0, description="The item's annotation version after the change")
    labels: Labels


class TopicItemPage(Response):
    topic: Topic
    items: list[ItemSummary]
    total: int = Field(ge=0)
    next_cursor: str | None


class CategoryCount(Response):
    id: CategoryId
    label: str
    item_count: int = Field(ge=0)


class TopicCount(Response):
    id: ItemId
    name: str
    item_count: int = Field(ge=0)


class ItemShelf(Response):
    kind: Literal["recent", "resume"]
    item_ids: list[ItemId] = Field(max_length=8)


class CategoryShelf(Response):
    kind: Literal["categories"]
    categories: list[CategoryCount]


class TopicShelf(Response):
    kind: Literal["topics"]
    topics: list[TopicCount] = Field(max_length=12)


Shelf = Annotated[ItemShelf | CategoryShelf | TopicShelf, Field(discriminator="kind")]


class Dashboard(Response):
    """Only shelves with real data; an empty library has no shelves."""
    shelves: list[Shelf]
    items: list[ItemSummary] = Field(max_length=16, description="Summaries of the items named by item shelves")


class SharedTopicReason(Response):
    kind: Literal["shared_topic"]
    topic: str


class SameAuthorReason(Response):
    kind: Literal["same_author"]
    author_handle: str


Reason = Annotated[SharedTopicReason | SameAuthorReason, Field(discriminator="kind")]


class RelatedItem(Response):
    item: ItemSummary
    reasons: list[Reason] = Field(min_length=1)


class RelatedList(Response):
    related: list[RelatedItem] = Field(max_length=10)
