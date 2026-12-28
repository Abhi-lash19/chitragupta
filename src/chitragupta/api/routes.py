"""Route declarations for `/api/v1` (plan section 7).

Handlers stay thin: they validate input and delegate to the library service
attached as `app.state.service`. The database-free contract app attaches none
and answers `503 database_unavailable`. The configured M4 app binds every call
to the middleware-authenticated session and a request-scoped SQLite connection.
"""
from typing import Annotated, Any, Literal, Protocol

from fastapi import APIRouter, Body, Header, Path, Query, Request
from fastapi.responses import Response as RawResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from . import schemas as s
from .errors import ApiError

ID = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]
CSRF = Annotated[str, Header(alias="X-CSRF-Token", min_length=32, max_length=128)]
UPLOAD_BODY = {
    "requestBody": {
        "required": True,
        "description": "The XUtil JSON export file sent as the raw request body (at most 10 MiB).",
        "content": {"application/json": {"schema": {"type": "object", "additionalProperties": True}}},
    }
}


def errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": s.ErrorBody, "description": "Fixed error code"} for status in statuses}


READ_ERRORS = errors(400, 401, 404, 429, 503)
WRITE_ERRORS = errors(400, 401, 403, 404, 429, 503)


class LibraryService(Protocol):
    """Implemented in M3/M4 over owner-scoped local storage. Owner comes from the session only."""

    def call(self, operation: str, **arguments: Any) -> Any: ...


def service(request: Request) -> LibraryService:
    implementation = getattr(request.app.state, "service", None)
    if implementation is None:
        raise ApiError("database_unavailable")
    return implementation.bind(request)


class ListFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    collection: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None
    workflow: s.WorkflowState | None = None
    intent: s.Intent | Literal["unset"] | None = None
    body_state: s.BodyState | None = None
    has_conflict: bool | None = None
    topic: Annotated[str, StringConstraints(min_length=1, max_length=40)] | None = None
    category: s.CategoryId | None = None
    label_origin: s.LabelOrigin | None = None
    include_removed: bool = False
    sort: Literal["imported_desc", "published_desc"] = "imported_desc"
    cursor: Annotated[str, StringConstraints(min_length=1, max_length=512)] | None = None
    limit: int = Field(25, ge=1, le=50)


class SearchFilters(ListFilters):
    q: Annotated[str, StringConstraints(min_length=1, max_length=256)]


router = APIRouter(prefix="/api/v1")


@router.get("/health", response_model=s.Health, responses=errors(503), operation_id="getHealth")
def get_health(request: Request) -> s.Health:
    return service(request).call("health")


@router.get("/session", response_model=s.SessionState, responses=errors(401), operation_id="getSession")
def get_session(request: Request) -> s.SessionState:
    service(request)  # Unconfigured contract app fails closed.
    return request.app.state.service.sessions.state(request.state.session)


@router.post("/session", response_model=s.SessionState, responses=errors(400, 401, 403, 429),
             operation_id="createSession")
def create_session(request: Request, body: s.SessionRequest, response: RawResponse) -> s.SessionState:
    service(request)
    from .security import COOKIE
    sessions = request.app.state.service.sessions
    sid, session = sessions.create(body.launch_token, passphrase=body.passphrase)
    # HTTP-only loopback exception: __Host- requires Secure + Path=/, incompatible
    # with the approved HTTP /api cookie scope. Non-loopback serving is refused.
    response.set_cookie(COOKIE, sid, httponly=True, samesite="strict", path="/api", secure=False,
                        max_age=sessions.settings.absolute_seconds)
    return sessions.state(session)


@router.delete("/session", status_code=204, response_class=RawResponse, responses=errors(401, 403),
               operation_id="deleteSession")
def delete_session(request: Request, _csrf: CSRF) -> RawResponse:
    service(request)
    from .security import COOKIE
    request.app.state.service.sessions.delete(request.state.session_id)
    response = RawResponse(status_code=204)
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")
    return response


@router.get("/items", response_model=s.ItemPage, responses=READ_ERRORS, operation_id="listItems")
def list_items(request: Request, filters: Annotated[ListFilters, Query()]) -> s.ItemPage:
    return service(request).call("list_items", **filters.model_dump())


@router.get("/items/{item_id}", response_model=s.ItemDetail, responses=READ_ERRORS, operation_id="getItem")
def get_item(request: Request, item_id: ID) -> s.ItemDetail:
    return service(request).call("get_item", item_id=item_id)


@router.get("/items/{item_id}/revisions", response_model=s.RevisionList, responses=READ_ERRORS,
            operation_id="listRevisions")
def list_revisions(request: Request, item_id: ID) -> s.RevisionList:
    return service(request).call("list_revisions", item_id=item_id)


@router.get("/items/{item_id}/revisions/{revision_id}", response_model=s.RevisionDetail,
            responses=READ_ERRORS, operation_id="getRevision")
def get_revision(request: Request, item_id: ID, revision_id: ID) -> s.RevisionDetail:
    return service(request).call("get_revision", item_id=item_id, revision_id=revision_id)


@router.get("/items/{item_id}/provenance", response_model=s.Provenance, responses=READ_ERRORS,
            operation_id="getProvenance")
def get_provenance(request: Request, item_id: ID) -> s.Provenance:
    return service(request).call("get_provenance", item_id=item_id)


@router.put("/items/{item_id}/annotation", response_model=s.Annotation, responses=errors(400, 401, 403, 404, 412, 429, 503),
            operation_id="updateAnnotation")
def update_annotation(request: Request, item_id: ID, body: s.AnnotationUpdate, _csrf: CSRF,
                      if_match: Annotated[int, Header(alias="If-Match", ge=0)]) -> s.Annotation:
    return service(request).call("update_annotation", item_id=item_id, body=body, expected_version=if_match)


@router.post("/items/{item_id}/current-revision", response_model=s.ItemDetail,
             responses=errors(400, 401, 403, 404, 409, 429, 503), operation_id="selectCurrentRevision")
def select_current_revision(request: Request, item_id: ID, body: s.CurrentRevisionRequest, _csrf: CSRF) -> s.ItemDetail:
    return service(request).call("select_current_revision", item_id=item_id, body=body)


@router.post("/items/{item_id}/removal", response_model=s.RemovalState, responses=WRITE_ERRORS,
             operation_id="removeItem")
def remove_item(request: Request, item_id: ID, _csrf: CSRF) -> s.RemovalState:
    return service(request).call("set_removed", item_id=item_id, removed=True)


@router.delete("/items/{item_id}/removal", response_model=s.RemovalState, responses=WRITE_ERRORS,
               operation_id="restoreItem")
def restore_item(request: Request, item_id: ID, _csrf: CSRF) -> s.RemovalState:
    return service(request).call("set_removed", item_id=item_id, removed=False)


@router.get("/search", response_model=s.ItemPage, responses=READ_ERRORS, operation_id="searchItems")
def search_items(request: Request, filters: Annotated[SearchFilters, Query()]) -> s.ItemPage:
    return service(request).call("search_items", **filters.model_dump())


@router.post("/imports/preview", response_model=s.ImportPreview, responses=errors(400, 401, 403, 413, 415, 422, 429, 503),
             openapi_extra=UPLOAD_BODY, operation_id="previewImport")
async def preview_import(request: Request, _csrf: CSRF) -> s.ImportPreview:
    bound = service(request)
    return await run_in_threadpool(bound.call, "preview_import", raw=await request.body())


@router.post("/imports", response_model=s.ImportRun, responses=errors(400, 401, 403, 409, 413, 415, 422, 429, 503),
             openapi_extra=UPLOAD_BODY, operation_id="commitImport")
async def commit_import(request: Request, _csrf: CSRF,
                        expected_digest: Annotated[str, Query(pattern=r"^[0-9a-f]{64}$")],
                        allow_partial: bool = False) -> s.ImportRun:
    bound = service(request)
    return await run_in_threadpool(bound.call, "commit_import", raw=await request.body(), expected_digest=expected_digest,
                                  allow_partial=allow_partial)


@router.get("/imports", response_model=s.ImportRunPage, responses=READ_ERRORS, operation_id="listImports")
def list_imports(request: Request, cursor: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
                 limit: Annotated[int, Query(ge=1, le=50)] = 25) -> s.ImportRunPage:
    return service(request).call("list_imports", cursor=cursor, limit=limit)


@router.get("/imports/{run_id}", response_model=s.ImportRunDetail, responses=READ_ERRORS, operation_id="getImport")
def get_import(request: Request, run_id: ID, cursor: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
               limit: Annotated[int, Query(ge=1, le=50)] = 25) -> s.ImportRunDetail:
    return service(request).call("get_import", run_id=run_id, cursor=cursor, limit=limit)


@router.get("/erasure", response_model=s.ErasurePreview, responses=READ_ERRORS, operation_id="previewErasure")
def preview_erasure(request: Request) -> s.ErasurePreview:
    return service(request).call("preview_erasure")


@router.post("/erasure", response_model=s.ErasureResult, responses=errors(400, 401, 403, 422, 429, 503),
             operation_id="eraseLibrary")
def erase_library(request: Request, body: Annotated[s.ErasureRequest, Body()], _csrf: CSRF) -> s.ErasureResult:
    return service(request).call("erase_library", body=body)
