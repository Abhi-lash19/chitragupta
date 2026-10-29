"""Model-assisted drafts under `/api/v1/drafts` (Phase 3C/3D M6/M7).

Queueing records work only: no request runs a worker or contacts a provider (`learning-run --work
drafts` is the explicit bounded processor). Adoption needs If-Match with the parent's current version
(report number, brainstorm number or plan version), so a late draft never replaces a manual edit.
"""
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response as RawResponse

from . import draft_schemas as ds
from .learning_routes import IF_MATCH, version
from .routes import CSRF, ID, errors, READ_ERRORS, service

CREATE_ERRORS = errors(400, 401, 403, 404, 409, 429, 503)
VERSIONED_ERRORS = errors(400, 401, 403, 404, 409, 412, 422, 429, 503)

router = APIRouter(prefix="/api/v1")


@router.post("/drafts", response_model=ds.DraftRun, responses=CREATE_ERRORS, operation_id="queueDraft")
def queue_draft(request: Request, body: ds.DraftCreate, _csrf: CSRF) -> ds.DraftRun:
    return service(request).call("queue_draft", body=body)


@router.get("/drafts", response_model=ds.DraftList, responses=READ_ERRORS, operation_id="listDrafts")
def list_drafts(request: Request, kind: Annotated[ds.DraftKind, Query()],
                parent_id: Annotated[str, Query(pattern=r"^[0-9a-f]{32}$")]) -> ds.DraftList:
    return service(request).call("list_drafts", kind=kind, parent_id=parent_id)


@router.post("/drafts/{run_id}/adopt", response_model=ds.Adopted, responses=VERSIONED_ERRORS,
             operation_id="adoptDraft")
def adopt_draft(request: Request, run_id: ID, _csrf: CSRF, if_match: IF_MATCH) -> ds.Adopted:
    return service(request).call("adopt_draft", run_id=run_id, expected_version=version(if_match))


@router.post("/drafts/{run_id}/dismiss", status_code=204, response_class=RawResponse, responses=CREATE_ERRORS,
             operation_id="dismissDraft")
def dismiss_draft(request: Request, run_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("dismiss_draft", run_id=run_id)
    return RawResponse(status_code=204)


@router.post("/drafts/{run_id}/cancel", response_model=ds.DraftRun, responses=CREATE_ERRORS,
             operation_id="cancelDraft")
def cancel_draft(request: Request, run_id: ID, _csrf: CSRF) -> ds.DraftRun:
    return service(request).call("cancel_draft", run_id=run_id)
