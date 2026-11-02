"""GitHub Stars response models. Never the token, request headers or raw API payloads."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from .schemas import Annotation, ItemId, Labels, Response, Timestamp

SetupIssue = Literal["github_unavailable", "github_token_missing", "github_token_file_invalid"]


class GitHubRun(Response):
    id: ItemId
    trigger: Literal["auto", "manual"]
    state: Literal["queued", "running", "done", "failed", "cancelled"]
    pages: int = Field(ge=0)
    seen: int = Field(ge=0, description="Public starred repositories listed in this run")
    added: int = Field(ge=0)
    updated: int = Field(ge=0, description="Repositories whose name, description, topics or other details changed")
    readmes_fetched: int = Field(ge=0, description="READMEs downloaded (new or changed)")
    readmes_unchanged: int = Field(ge=0, description="READMEs checked and unchanged (304, nothing downloaded)")
    unstarred: int = Field(ge=0, description="Repositories no longer starred on GitHub (kept here)")
    restarred: int = Field(ge=0)
    skipped_private: int = Field(ge=0)
    requests: int = Field(ge=0, description="GitHub API requests this run made")
    rate_limit_remaining: int | None
    rate_limit_reset: Timestamp | None
    error: str | None = Field(description="Fixed code when the run failed")
    created_at: Timestamp
    updated_at: Timestamp
    finished_at: Timestamp | None


class GitHubCounts(Response):
    total: int = Field(ge=0)
    starred: int = Field(ge=0)
    unstarred: int = Field(ge=0)
    with_readme: int = Field(ge=0)


class GitHubStatus(Response):
    configured: bool
    issue: SetupIssue | None
    run: GitHubRun | None = Field(description="The open run, else the latest")
    last_success_at: Timestamp | None
    next_auto_at: Timestamp | None = Field(description="When automatic sync runs next (while the app runs)")
    interval_hours: int
    counts: GitHubCounts


class Readme(Response):
    state: Literal["present", "missing", "not_text"]
    path: str | None
    sha: str | None = Field(description="Git blob sha of the README that was saved")
    text: str = Field(description="The original README text (Markdown), unchanged")
    truncated: bool
    revision_id: ItemId
    checked_at: Timestamp | None


class GitHubRepo(Response):
    id: ItemId
    repo_id: int
    current_revision_id: ItemId
    full_name: str
    html_url: str
    description: str | None
    homepage: str | None
    language: str | None
    topics: list[str]
    license: str | None
    archived: bool
    fork: bool
    default_branch: str | None
    stargazers: int | None
    forks: int | None
    pushed_at: Timestamp | None
    starred_at: Timestamp | None
    starred: bool
    unstarred_at: Timestamp | None
    first_seen_at: Timestamp
    last_seen_at: Timestamp
    readme: Readme
    annotation: Annotation
    labels: Labels
