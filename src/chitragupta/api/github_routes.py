"""GitHub Stars routes under `/api/v1/github` (read-only from GitHub; local backend only).

Synchronization runs in the in-process sync thread: automatically while the app runs, and when the owner
presses Sync now. Repositories are library items: their Learn conversation, topic placements and notes use the
same item routes as posts.
"""
from fastapi import APIRouter, Request

from . import github_schemas as gs
from .routes import CSRF, ID, READ_ERRORS, errors, service

router = APIRouter(prefix="/api/v1")


@router.get("/github/status", response_model=gs.GitHubStatus, responses=READ_ERRORS | errors(409),
            operation_id="getGitHubStatus")
def get_github_status(request: Request) -> gs.GitHubStatus:
    return service(request).call("github_status")


@router.post("/github/sync", response_model=gs.GitHubStatus, responses=errors(400, 401, 403, 409, 429, 503),
             operation_id="syncGitHub")
def sync_github(request: Request, _csrf: CSRF) -> gs.GitHubStatus:
    """Sync now: list every public starred repository and fetch new or changed READMEs, in the background."""
    return service(request).call("github_sync")


@router.get("/github/repos/{item_id}", response_model=gs.GitHubRepo, responses=READ_ERRORS | errors(409),
            operation_id="getGitHubRepo")
def get_github_repo(request: Request, item_id: ID) -> gs.GitHubRepo:
    return service(request).call("github_repo", item_id=item_id)
