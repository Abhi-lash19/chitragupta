"""My Memory routes under `/api/v1` (Phase 3 M4; plan section 5 "M4").

Handlers stay thin and delegate to the session-bound service. Extraction itself is automatic and runs
only in the worker; HTTP exposes the user's authority: independent settings, confirm/edit/disable/
reject with If-Match, delete and an explicitly confirmed clear.
"""
from fastapi import APIRouter, Request
from fastapi.responses import Response as RawResponse

from . import memory_schemas as ms
from .learning_routes import IF_MATCH, version
from .routes import CSRF, ID, errors, READ_ERRORS, service

VERSIONED_ERRORS = errors(400, 401, 403, 404, 409, 412, 429, 503)

router = APIRouter(prefix="/api/v1")


@router.get("/memory/settings", response_model=ms.MemorySettings, responses=READ_ERRORS,
            operation_id="getMemorySettings")
def get_memory_settings(request: Request) -> ms.MemorySettings:
    return service(request).call("get_memory_settings")


@router.put("/memory/settings", response_model=ms.MemorySettings, responses=VERSIONED_ERRORS,
            operation_id="setMemorySettings")
def set_memory_settings(request: Request, body: ms.MemorySettingsUpdate, _csrf: CSRF,
                        if_match: IF_MATCH) -> ms.MemorySettings:
    return service(request).call("set_memory_settings", body=body, expected_version=version(if_match))


@router.get("/memory", response_model=ms.MemoryList, responses=READ_ERRORS, operation_id="listMemory")
def list_memory(request: Request) -> ms.MemoryList:
    return service(request).call("list_memory")


@router.put("/memory/{entry_id}", response_model=ms.MemoryUpdateResult, responses=VERSIONED_ERRORS,
            operation_id="updateMemory")
def update_memory(request: Request, entry_id: ID, body: ms.MemoryUpdate, _csrf: CSRF,
                  if_match: IF_MATCH) -> ms.MemoryUpdateResult:
    return service(request).call("update_memory", entry_id=entry_id, body=body, expected_version=version(if_match))


@router.delete("/memory/{entry_id}", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 429, 503), operation_id="deleteMemory")
def delete_memory(request: Request, entry_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("delete_memory", entry_id=entry_id)
    return RawResponse(status_code=204)


@router.post("/memory/clear", status_code=204, response_class=RawResponse,
             responses=errors(400, 401, 403, 422, 429, 503), operation_id="clearMemory")
def clear_memory(request: Request, body: ms.MemoryClear, _csrf: CSRF) -> RawResponse:
    service(request).call("clear_memory", body=body)
    return RawResponse(status_code=204)
