"""In-process GitHub Stars synchronization: no worker command, read-only, bounded and resumable.

One background thread runs while the server does. It starts a run when the owner asks (Sync now), when the
server starts and the last successful run is older than ``AUTO_HOURS``, and on that schedule afterwards. A run
lists every starred repository (100 per page) and fetches a README only for a new repository or after a push
since its last check, with the stored ETag (an unchanged README answers 304). Every write is a short
transaction under the service write lock; network requests happen outside it.

Failure handling: network errors and 5xx retry a few times inside the client; a rate limit stops the run and
the next automatic run waits for the reset; an invalid token stops it with a fixed code. A run interrupted by
a restart resumes: it lists again from the first page (cheap) and skips READMEs already checked. Unstars are
recorded only after a complete listing; nothing is ever deleted.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import re
import threading
from urllib.parse import quote

from ..contracts import SafeError
from ..storage import now
from . import store
from .client import API, GitHubClient, GitHubFailure, TOKEN_ENV, load_token, setup_issue

STAR = "application/vnd.github.star+json"
PER_PAGE = 100
MAX_PAGES = 200                  # 20,000 stars: far beyond a personal account; a guard against a broken Link
MAX_RUN_REQUESTS = 3000
AUTO_HOURS = 6
RETRY_MINUTES = 30
IDLE_CHECK_SECONDS = 300
ABORTS = {"github_auth_failed", "github_rate_limited", "github_unreachable", "github_request_cap"}
FULL_NAME = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _parse(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def repo_url(full_name: str, tail: str) -> str:
    if not FULL_NAME.match(full_name):
        raise GitHubFailure("github_error")
    return f"{API}/repos/{quote(full_name, safe='/')}/{tail}"


def fetch_readme(client, full_name: str, etag: str | None):
    """(README dict or None when unchanged (304), ETag). A missing README is ``state: missing``."""
    response = client.get(repo_url(full_name, "readme"), etag=etag, allow=(200, 304, 404))
    tag = response.headers.get("etag")
    if response.status == 304:
        return None, etag
    if response.status == 404:
        return {"state": "missing", "path": None, "sha": None, "text": "", "truncated": False}, tag
    data = response.json()
    if not isinstance(data, dict) or data.get("encoding") != "base64" or not isinstance(data.get("content"), str):
        return {"state": "not_text", "path": None, "sha": None, "text": "", "truncated": False}, tag
    try:
        raw = base64.b64decode(data["content"], validate=False)
        text = raw.decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return {"state": "not_text", "path": _short(data.get("path")), "sha": _short(data.get("sha"), 64),
                "text": "", "truncated": False}, tag
    if "\x00" in text:
        return {"state": "not_text", "path": _short(data.get("path")), "sha": _short(data.get("sha"), 64),
                "text": "", "truncated": False}, tag
    return {"state": "present", "path": _short(data.get("path")), "sha": _short(data.get("sha"), 64),
            "text": text[:store.MAX_README_CHARS], "truncated": len(text) > store.MAX_README_CHARS}, tag


def _short(value, limit=400):
    return value[:limit] if isinstance(value, str) and value else None


class GitHubSync:
    def __init__(self, service):
        self.service = service
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.stop = threading.Event()
        self.wakeup = threading.Event()
        self.cancel = threading.Event()        # the current run stops before its next request or write
        self.token_path = TOKEN_ENV
        self.auto = True                       # tests turn the schedule off and start runs explicitly
        # Tests substitute clients over a mocked transport; production reads the token for every run/question.
        self.client_factory = lambda: GitHubClient(load_token(self.token_path), max_requests=MAX_RUN_REQUESTS)
        from .inspect import MAX_REQUESTS
        self.learn_client_factory = lambda: GitHubClient(load_token(self.token_path), max_requests=MAX_REQUESTS)

    # --- status ------------------------------------------------------------------------------------------
    def setup_issue(self) -> str | None:
        if self.service.settings.backend != "local":
            return "github_unavailable"
        return setup_issue(self.token_path)

    def running(self) -> bool:
        with self.lock:
            return self.thread is not None and self.thread.is_alive()

    def next_auto_at(self, latest: dict | None) -> datetime | None:
        """When the schedule starts the next run (None: not scheduled)."""
        if not self.auto:
            return None
        if latest is None or latest["state"] in ("queued", "running"):
            return datetime.now(timezone.utc)
        finished = _parse(latest["finished_at"]) or datetime.now(timezone.utc)
        if latest["state"] == "failed":
            reset = _parse(latest["rate_limit_reset"]) if latest["error"] == "github_rate_limited" else None
            return max(reset, finished + timedelta(minutes=1)) if reset else finished + timedelta(minutes=RETRY_MINUTES)
        return finished + timedelta(hours=AUTO_HOURS)

    def status(self, repo, owner) -> dict:
        with repo.snapshot():
            current = store.open_run(repo, owner)
            latest = store.latest_run(repo, owner)
            success = store.latest_run(repo, owner, "done")
            counts = store.counts(repo, owner)
        issue = self.setup_issue()
        due = self.next_auto_at(latest) if issue is None else None
        return {"configured": issue is None, "issue": issue, "run": store.run_view(current or latest),
                "last_success_at": success["finished_at"] if success else None,
                "next_auto_at": _iso(due) if due else None, "interval_hours": AUTO_HOURS, "counts": counts}

    # --- control -----------------------------------------------------------------------------------------
    def start(self):
        """Start the background thread (server start, Sync now, or a status read with a token configured)."""
        if self.setup_issue() is not None:
            return
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                return
            self.stop, self.cancel = threading.Event(), threading.Event()
            self.thread = threading.Thread(target=self._loop, args=(self.stop,), name="github-sync", daemon=True)
            self.thread.start()

    def request(self, repo, owner) -> dict:
        """Sync now: queue a manual run (or return the one already open) and wake the thread."""
        issue = self.setup_issue()
        if issue is not None:
            raise SafeError(issue)
        with repo.transaction():
            run = store.enqueue_run(repo, owner, "manual")
        self.start()
        self.wakeup.set()
        return run

    def stop_all(self):
        """Erasure and shutdown: the current run stops before its next request or write; the thread exits."""
        with self.lock:
            self.cancel.set()
            self.stop.set()
        self.wakeup.set()

    def join(self, timeout=30):
        thread = self.thread
        if thread is not None:
            thread.join(timeout)

    # --- database helpers ----------------------------------------------------------------------------------
    def _write(self, action):
        from ..dev_database import open_library
        with self.service.write_lock:
            if self.cancel.is_set():
                raise _Cancelled()
            with open_library(self.service.settings) as repo:
                with repo.transaction():
                    return action(repo)

    def _read(self, action):
        from ..dev_database import open_library
        with open_library(self.service.settings, readonly=True) as repo:
            with repo.snapshot():
                return action(repo)

    # --- the thread ------------------------------------------------------------------------------------------
    def _loop(self, stop):
        owner = self.service.settings.owner_id
        while not stop.is_set():
            try:
                run = self._write(lambda repo: self._claim(repo, owner))
            except _Cancelled:
                return
            except Exception:
                run = None
            if run is not None:
                self._run(owner, run)
                continue
            delay = IDLE_CHECK_SECONDS
            if self.auto:
                try:
                    due = self.next_auto_at(self._read(lambda repo: store.latest_run(repo, owner)))
                    delay = max(1.0, min(delay, (due - datetime.now(timezone.utc)).total_seconds())) if due else delay
                except Exception:
                    pass
            self.wakeup.wait(delay)
            self.wakeup.clear()

    def _claim(self, repo, owner):
        run = store.open_run(repo, owner)
        if run is None:
            due = self.next_auto_at(store.latest_run(repo, owner))
            if due is None or due > datetime.now(timezone.utc) or self.setup_issue() is not None:
                return None
            run = store.enqueue_run(repo, owner, "auto")
        # A resumed run lists from the first page again; its README work is already saved.
        store.update_run(repo, run["id"], state="running", pages=0, seen=0)
        return dict(run) | {"state": "running", "pages": 0, "seen": 0}

    def _run(self, owner, run):
        counters = {k: run[k] for k in store.RUN_COUNTERS} | {"pages": 0, "seen": 0}
        base_requests = counters["requests"]
        client = None
        try:
            client = self.client_factory()
            url, params = f"{API}/user/starred", {"per_page": PER_PAGE}
            while url:
                if self.cancel.is_set():
                    raise _Cancelled()
                if counters["pages"] >= MAX_PAGES:
                    raise GitHubFailure("github_error")
                page = client.get(url, params=params, accept=STAR)
                url, params = page.next_url, None
                if url is not None and not url.startswith(API + "/"):
                    raise GitHubFailure("github_error")
                entries = page.json()
                if not isinstance(entries, list):
                    raise GitHubFailure("github_error")
                counters["pages"] += 1
                for entry in entries:
                    self._one(owner, run["id"], entry, client, counters)
                counters["requests"] = base_requests + client.requests
                self._write(lambda repo: store.update_run(repo, run["id"], **counters,
                                                          rate_limit_remaining=client.remaining,
                                                          rate_limit_reset=client.reset))
            counters["requests"] = base_requests + client.requests

            def complete(repo):
                counters["unstarred"] += store.mark_unstarred(repo, owner, run["id"])
                store.finish_run(repo, run["id"], "done", **counters, rate_limit_remaining=client.remaining,
                                 rate_limit_reset=client.reset)
            self._write(complete)
        except _Cancelled:
            pass
        except GitHubFailure as failure:
            self._finish(run["id"], "failed", failure.code, counters, client, base_requests)
        except SafeError as error:
            self._finish(run["id"], "failed", error.code if error.code.startswith("github_") else "internal_error",
                         counters, client, base_requests)
        except Exception:
            self._finish(run["id"], "failed", "internal_error", counters, client, base_requests)
        finally:
            if client is not None:
                client.close()
        organizer = getattr(self.service, "organizer", None)
        if organizer is not None:
            organizer.wake()       # new and changed repositories are organized like posts

    def _one(self, owner, run_id, entry, client, counters):
        if not store.valid_listing(entry):
            return
        if entry["repo"].get("private"):
            counters["skipped_private"] += 1      # public repositories only
            return
        counters["seen"] += 1
        effect, item, needs = self._write(lambda repo: store.upsert_listing(repo, owner, run_id, entry))
        if effect == "added":
            counters["added"] += 1
        elif effect == "restarred":
            counters["restarred"] += 1
        elif effect == "updated":
            counters["updated"] += 1
        if not needs:
            return
        state = self._read(lambda repo: store.repo_row(repo, owner, item))
        try:
            readme, etag = fetch_readme(client, entry["repo"]["full_name"],
                                        state["readme_etag"] if state["current_revision_id"] else None)
        except GitHubFailure as failure:
            if failure.code in ABORTS:
                raise
            return            # this README is retried on the next run; the listing continues
        metadata = store.stable_metadata(entry["repo"])
        pushed = state["pushed_at"]

        def save(repo):
            current = store.revision_row(repo, owner, store.repo_row(repo, owner, item)["current_revision_id"])
            store.save_revision(repo, owner, item, metadata, readme if readme is not None else store.readme_of(current),
                                pushed=pushed, etag=etag, checked=True)
        self._write(save)
        counters["readmes_fetched" if readme is not None else "readmes_unchanged"] += 1

    def _finish(self, run_id, state, error, counters, client, base_requests):
        """Record the outcome. After a stop (erasure or shutdown) nothing is written: the run stays open and
        resumes when the thread starts again (erasure deletes it)."""
        if client is not None:
            counters["requests"] = base_requests + client.requests
        extra = {"rate_limit_remaining": client.remaining, "rate_limit_reset": client.reset} if client else {}
        try:
            self._write(lambda repo: store.finish_run(repo, run_id, state, error, **counters, **extra))
        except Exception:
            pass


class _Cancelled(Exception):
    pass
