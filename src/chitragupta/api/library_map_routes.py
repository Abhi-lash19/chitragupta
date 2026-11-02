"""Library map routes under `/api/v1` (the topic-first Home).

Organizing runs in the in-process organizer (local embeddings, no provider). Sarvam decides review items only
when the owner starts a capped job; its cost is reserved and settled on the shared Learn allowance. Node edits
are versioned (If-Match); placements are the owner's corrections and are never overridden automatically.
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from . import library_map_schemas as ms
from .learning_routes import IF_MATCH, version
from .routes import CSRF, ID, READ_ERRORS, errors, service

CURSOR = Annotated[str | None, Query(min_length=1, max_length=6, pattern=r"^[0-9]+$")]
WRITE = errors(400, 401, 403, 404, 409, 412, 429, 503)

router = APIRouter(prefix="/api/v1")


@router.get("/library-map", response_model=ms.LibraryMap, responses=READ_ERRORS, operation_id="getLibraryMap")
def get_library_map(request: Request) -> ms.LibraryMap:
    return service(request).call("library_map")


@router.get("/library-map/status", response_model=ms.MapStatus, responses=READ_ERRORS, operation_id="getMapStatus")
def get_map_status(request: Request) -> ms.MapStatus:
    return service(request).call("map_status")


@router.get("/library-map/search", response_model=ms.MapSearch, responses=READ_ERRORS, operation_id="searchMap")
def search_map(request: Request, q: Annotated[str, Query(min_length=1, max_length=256)]) -> ms.MapSearch:
    return service(request).call("map_search", q=q)


@router.get("/library-map/review", response_model=ms.ReviewPage, responses=READ_ERRORS, operation_id="getMapReview")
def get_map_review(request: Request, status: Literal["review", "unsorted"] = "review",
                   cursor: CURSOR = None) -> ms.ReviewPage:
    return service(request).call("map_review", status=status, cursor=cursor)


@router.get("/library-map/nodes/{node_id}", response_model=ms.NodePage, responses=READ_ERRORS,
            operation_id="getMapNode")
def get_map_node(request: Request, node_id: ID, sort: Literal["newest", "oldest", "best_match", "a_z", "z_a"] = "newest",
                 cursor: CURSOR = None) -> ms.NodePage:
    return service(request).call("map_node", node_id=node_id, sort=sort, cursor=cursor)


@router.post("/library-map/organize", response_model=ms.MapStatus, responses=WRITE, operation_id="organizeLibrary")
def organize_library(request: Request, _csrf: CSRF) -> ms.MapStatus:
    """Organize every new or changed post and re-check posts still waiting for review (local only)."""
    return service(request).call("map_organize")


@router.post("/library-map/decide", response_model=ms.MapStatus, responses=WRITE, operation_id="decideWithSarvam")
def decide_with_sarvam(request: Request, body: ms.DecideRequest, _csrf: CSRF) -> ms.MapStatus:
    """Let Sarvam decide up to `item_limit` review posts, spending at most `max_micros` of the shared allowance."""
    return service(request).call("map_decide", body=body)


@router.post("/library-map/jobs/{job_id}/cancel", response_model=ms.MapStatus, responses=WRITE,
             operation_id="cancelMapJob")
def cancel_map_job(request: Request, job_id: ID, _csrf: CSRF) -> ms.MapStatus:
    return service(request).call("map_cancel", job_id=job_id)


@router.post("/library-map/nodes", response_model=ms.NodeView, responses=WRITE, operation_id="createMapNode")
def create_map_node(request: Request, body: ms.NodeCreate, _csrf: CSRF) -> ms.NodeView:
    return service(request).call("create_map_node", body=body)


@router.put("/library-map/nodes/{node_id}", response_model=ms.NodeView, responses=WRITE, operation_id="updateMapNode")
def update_map_node(request: Request, node_id: ID, body: ms.NodeUpdate, _csrf: CSRF,
                    if_match: IF_MATCH) -> ms.NodeView:
    return service(request).call("update_map_node", node_id=node_id, body=body, expected_version=version(if_match))


@router.delete("/library-map/nodes/{node_id}", response_model=ms.ArchiveResult, responses=WRITE,
               operation_id="archiveMapNode")
def archive_map_node(request: Request, node_id: ID, _csrf: CSRF, if_match: IF_MATCH) -> ms.ArchiveResult:
    return service(request).call("archive_map_node", node_id=node_id, expected_version=version(if_match))


@router.get("/items/{item_id}/placements", response_model=ms.ItemPlacements, responses=READ_ERRORS,
            operation_id="getItemPlacements")
def get_item_placements(request: Request, item_id: ID) -> ms.ItemPlacements:
    return service(request).call("item_placements", item_id=item_id)


@router.post("/items/{item_id}/placements", response_model=ms.ItemPlacements, responses=WRITE,
             operation_id="setItemPlacement")
def set_item_placement(request: Request, item_id: ID, body: ms.PlacementChange, _csrf: CSRF) -> ms.ItemPlacements:
    """`accept` places the post there (yours: never changed automatically); `reject` keeps it out for good."""
    return service(request).call("set_item_placement", item_id=item_id, body=body)
