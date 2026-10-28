"""Organization and discovery routes under `/api/v1` (Phase 3 M2; plan section 4 "M2", section 9.2).

Handlers stay thin and delegate to the session-bound service; the owner always comes from the
authenticated session. Topic changes are versioned (If-Match) and membership-only: they never rewrite
source data. Discovery reads return bounded summaries with exact, source-grounded reasons.
"""
from typing import Annotated

from fastapi import APIRouter, Query, Request

from . import organization_schemas as os_
from .learning_routes import IF_MATCH, version
from .routes import CSRF, ID, errors, READ_ERRORS, service

TOPIC_ERRORS = errors(400, 401, 403, 404, 409, 412, 429, 503)
CURSOR = Annotated[str | None, Query(min_length=1, max_length=512)]
LIMIT = Annotated[int, Query(ge=1, le=50)]

router = APIRouter(prefix="/api/v1")


@router.get("/organization/categories", response_model=os_.CategoryList, responses=READ_ERRORS,
            operation_id="listCategories")
def list_categories(request: Request) -> os_.CategoryList:
    return service(request).call("list_categories")


@router.get("/organization/topics", response_model=os_.TopicPage, responses=READ_ERRORS, operation_id="listTopics")
def list_topics(request: Request, after: Annotated[str | None, Query(min_length=1, max_length=160)] = None,
                limit: Annotated[int, Query(ge=1, le=50)] = 50) -> os_.TopicPage:
    return service(request).call("list_topics", after=after, limit=limit)


@router.post("/organization/topics", response_model=os_.Topic, responses=errors(400, 401, 403, 409, 429, 503),
             operation_id="createTopic")
def create_topic(request: Request, body: os_.TopicCreate, _csrf: CSRF) -> os_.Topic:
    return service(request).call("create_topic", body=body)


@router.put("/organization/topics/{topic_id}", response_model=os_.Topic, responses=TOPIC_ERRORS,
            operation_id="renameTopic")
def rename_topic(request: Request, topic_id: ID, body: os_.TopicRename, _csrf: CSRF, if_match: IF_MATCH) -> os_.Topic:
    return service(request).call("rename_topic", topic_id=topic_id, body=body, expected_version=version(if_match))


@router.post("/organization/topics/{topic_id}/merge", response_model=os_.TopicMergeResult, responses=TOPIC_ERRORS,
             operation_id="mergeTopic")
def merge_topic(request: Request, topic_id: ID, body: os_.TopicMerge, _csrf: CSRF,
                if_match: IF_MATCH) -> os_.TopicMergeResult:
    return service(request).call("merge_topic", topic_id=topic_id, body=body, expected_version=version(if_match))


@router.delete("/organization/topics/{topic_id}", response_model=os_.TopicDeleteResult, responses=TOPIC_ERRORS,
               operation_id="deleteTopic")
def delete_topic(request: Request, topic_id: ID, _csrf: CSRF, if_match: IF_MATCH,
                 preview: bool = False) -> os_.TopicDeleteResult:
    return service(request).call("delete_topic", topic_id=topic_id, expected_version=version(if_match), preview=preview)


@router.get("/topics/{topic_id}/items", response_model=os_.TopicItemPage, responses=READ_ERRORS,
            operation_id="listTopicItems")
def list_topic_items(request: Request, topic_id: ID, cursor: CURSOR = None, limit: LIMIT = 25) -> os_.TopicItemPage:
    return service(request).call("topic_items", topic_id=topic_id, cursor=cursor, limit=limit)


@router.get("/dashboard", response_model=os_.Dashboard, responses=READ_ERRORS, operation_id="getDashboard")
def get_dashboard(request: Request) -> os_.Dashboard:
    return service(request).call("dashboard")


@router.get("/items/{item_id}/related", response_model=os_.RelatedList, responses=READ_ERRORS,
            operation_id="listRelatedItems")
def list_related_items(request: Request, item_id: ID) -> os_.RelatedList:
    return service(request).call("related_items", item_id=item_id)


@router.put("/items/{item_id}/categories", response_model=os_.CategoryState, responses=TOPIC_ERRORS,
            operation_id="setItemCategories")
def set_item_categories(request: Request, item_id: ID, body: os_.CategoryUpdate, _csrf: CSRF,
                        if_match: IF_MATCH) -> os_.CategoryState:
    return service(request).call("set_item_categories", item_id=item_id, body=body,
                                 expected_version=version(if_match))
