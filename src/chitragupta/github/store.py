"""GitHub Stars storage (owner-scoped, local backend). Caller holds the transaction for writes.

Invariants:
- One item per starred repository, keyed by GitHub's numeric repository id: a rename or transfer updates the
  name on the same item and never creates a second one.
- Revisions are immutable and digest-addressed over the stable metadata and the README; counts that change
  every day (stars, forks, last push) live on the repository row and never create revisions.
- Unstarring is recorded only after a complete listing, and never deletes anything: the item, its revisions,
  placements and Learn conversation stay, marked as no longer starred. Starring it again clears the mark.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets

from ..contracts import canonical
from ..storage import now

NAMESPACE = "github"
STABLE = ("full_name", "owner", "name", "description", "homepage", "language", "topics", "license", "archived",
          "fork", "default_branch", "html_url", "created_at")
MAX_README_CHARS = 200_000
RUN_COUNTERS = ("pages", "seen", "added", "updated", "readmes_fetched", "readmes_unchanged", "unstarred",
                "restarred", "skipped_private", "requests")


def new_id() -> str:
    return secrets.token_hex(16)


def _text(value, limit) -> str | None:
    return value[:limit] if isinstance(value, str) and value else None


def stable_metadata(repo: dict) -> dict:
    """The fields that describe what a repository is (a change makes a new revision)."""
    license_ = repo.get("license") or {}
    topics = [t for t in (repo.get("topics") or []) if isinstance(t, str)][:30]
    return {"full_name": repo["full_name"], "owner": (repo.get("owner") or {}).get("login"), "name": repo.get("name"),
            "description": _text(repo.get("description"), 1000), "homepage": _text(repo.get("homepage"), 500),
            "language": _text(repo.get("language"), 60), "topics": topics,
            "license": _text(license_.get("spdx_id") or license_.get("name"), 80),
            "archived": bool(repo.get("archived")), "fork": bool(repo.get("fork")),
            "default_branch": _text(repo.get("default_branch"), 200), "html_url": repo["html_url"],
            "created_at": _text(repo.get("created_at"), 40)}


def valid_listing(entry) -> bool:
    repo = entry.get("repo") if isinstance(entry, dict) else None
    return (isinstance(repo, dict) and type(repo.get("id")) is int and repo["id"] > 0
            and isinstance(repo.get("full_name"), str) and 3 <= len(repo["full_name"]) <= 200
            and isinstance(repo.get("html_url"), str) and repo["html_url"].startswith("https://github.com/"))


# --- repositories ------------------------------------------------------------------------------------------
def repo_row(repo, owner, item_id) -> dict | None:
    rows = repo._batch([("SELECT * FROM github_repos WHERE owner_id=? AND item_id=?", (owner, item_id))])[0]
    return dict(rows[0]) if rows else None


def revision_row(repo, owner, revision_id) -> dict | None:
    if revision_id is None:
        return None
    rows = repo._batch([("SELECT * FROM github_repo_revisions WHERE owner_id=? AND id=?", (owner, revision_id))])[0]
    return dict(rows[0]) if rows else None


def upsert_listing(repo, owner, run_id, entry) -> tuple[str, str, bool]:
    """Record one starred repository from a listing page. Returns (effect, item id, README check needed).

    effect: ``added`` (new), ``restarred`` (starred again), ``updated`` (stable metadata changed) or
    ``unchanged``. A README check is needed for a new repository, after a push since the last check, or when no
    README has been checked yet.
    """
    data = entry["repo"]
    at = now()
    metadata = stable_metadata(data)
    rows = repo._batch([("SELECT * FROM github_repos WHERE owner_id=? AND repo_id=?", (owner, data["id"]))])[0]
    pushed = _text(data.get("pushed_at"), 40)
    volatile = (data.get("stargazers_count") if type(data.get("stargazers_count")) is int else None,
                data.get("forks_count") if type(data.get("forks_count")) is int else None, pushed)
    starred_at = _text(entry.get("starred_at"), 40)
    if not rows:
        item = new_id()
        repo._batch([
            ("INSERT INTO items (id, owner_id, namespace, external_id, current_revision_id, first_seen_at) "
             "VALUES (?,?,?,?,NULL,?)", (item, owner, NAMESPACE, str(data["id"]), at)),
            ("INSERT INTO github_repos (owner_id, item_id, repo_id, full_name, html_url, default_branch, stargazers, "
             "forks, pushed_at, starred_at, starred, unstarred_at, first_seen_at, last_seen_at, last_seen_run) "
             "VALUES (?,?,?,?,?,?,?,?,?,?,1,NULL,?,?,?)",
             (owner, item, data["id"], metadata["full_name"], metadata["html_url"], metadata["default_branch"],
              *volatile, starred_at, at, at, run_id))])
        return "added", item, True
    row = dict(rows[0])
    current = revision_row(repo, owner, row["current_revision_id"])
    changed = current is None or json.loads(current["metadata_json"]) != metadata
    effect = "restarred" if not row["starred"] else "updated" if changed else "unchanged"
    repo._batch([("UPDATE github_repos SET full_name=?, html_url=?, default_branch=?, stargazers=?, forks=?, "
                  "pushed_at=?, starred_at=?, starred=1, unstarred_at=NULL, last_seen_at=?, last_seen_run=? "
                  "WHERE owner_id=? AND item_id=?",
                  (metadata["full_name"], metadata["html_url"], metadata["default_branch"], *volatile, starred_at, at,
                   run_id, owner, row["item_id"]))])
    needs = current is None or row["readme_checked_at"] is None or row["readme_checked_pushed_at"] != pushed
    if changed and not needs:
        # Same README (no push since it was checked): a new revision with the new metadata, without a download.
        save_revision(repo, owner, row["item_id"], metadata, readme_of(current), pushed=None)
    return effect, row["item_id"], needs


def readme_of(revision: dict | None) -> dict:
    if revision is None:
        return {"state": "missing", "path": None, "sha": None, "text": "", "truncated": False}
    return {"state": revision["readme_state"], "path": revision["readme_path"], "sha": revision["readme_sha"],
            "text": revision["readme_text"], "truncated": bool(revision["readme_truncated"])}


def save_revision(repo, owner, item_id, metadata: dict, readme: dict, *, pushed, etag=None, checked=False) -> bool:
    """Point the repository at the revision for (metadata, README), creating it if new. Returns True if new.
    ``checked`` records that the README was checked now (at ``pushed``), with its ETag."""
    text = readme["text"][:MAX_README_CHARS] if readme["state"] == "present" else ""
    truncated = readme["state"] == "present" and (readme["truncated"] or len(readme["text"]) > MAX_README_CHARS)
    digest = hashlib.sha256(canonical([metadata, readme["state"], readme["path"], readme["sha"], text,
                                       truncated]).encode()).hexdigest()
    found = repo._batch([("SELECT id FROM github_repo_revisions WHERE owner_id=? AND item_id=? AND digest=?",
                          (owner, item_id, digest))])[0]
    revision = found[0]["id"] if found else new_id()
    steps = []
    if not found:
        steps.append(("INSERT INTO github_repo_revisions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (owner, revision, item_id, digest, canonical(metadata), readme["state"], readme["path"],
                       readme["sha"], text, int(truncated), now())))
    steps.append(("UPDATE github_repos SET current_revision_id=? WHERE owner_id=? AND item_id=?",
                  (revision, owner, item_id)))
    if checked:
        steps.append(("UPDATE github_repos SET readme_etag=?, readme_checked_pushed_at=?, readme_checked_at=? "
                      "WHERE owner_id=? AND item_id=?", (etag, pushed, now(), owner, item_id)))
    repo._batch(steps)
    return not found


def mark_unstarred(repo, owner, run_id) -> int:
    """After a complete listing: starred repositories it did not include are no longer starred (kept)."""
    rows = repo._batch([("SELECT item_id FROM github_repos WHERE owner_id=? AND starred=1 "
                         "AND coalesce(last_seen_run,'')<>?", (owner, run_id))])[0]
    at = now()
    if rows:
        repo._batch([("UPDATE github_repos SET starred=0, unstarred_at=? WHERE owner_id=? AND item_id=?",
                      (at, owner, r["item_id"])) for r in rows])
    return len(rows)


# --- sync runs -----------------------------------------------------------------------------------------------
def open_run(repo, owner) -> dict | None:
    rows = repo._batch([("SELECT * FROM github_sync_runs WHERE owner_id=? AND state IN ('queued','running') "
                         "ORDER BY created_at, id LIMIT 1", (owner,))])[0]
    return dict(rows[0]) if rows else None


def latest_run(repo, owner, state=None) -> dict | None:
    rows = repo._batch([("SELECT * FROM github_sync_runs WHERE owner_id=? AND (? IS NULL OR state=?) "
                         "ORDER BY created_at DESC, id DESC LIMIT 1", (owner, state, state))])[0]
    return dict(rows[0]) if rows else None


def enqueue_run(repo, owner, trigger) -> dict:
    """One open run at a time: asking again returns the run already queued or running."""
    existing = open_run(repo, owner)
    if existing is not None:
        return existing
    at, run = now(), new_id()
    repo._batch([("INSERT INTO github_sync_runs (owner_id, id, trigger, state, created_at, updated_at) "
                  "VALUES (?,?,?, 'queued', ?, ?)", (owner, run, trigger, at, at))])
    return dict(repo._batch([("SELECT * FROM github_sync_runs WHERE id=?", (run,))])[0][0])


def update_run(repo, run_id, **fields):
    names = ", ".join(f"{name}=?" for name in fields)
    repo._batch([(f"UPDATE github_sync_runs SET {names}, updated_at=? WHERE id=?", (*fields.values(), now(), run_id))])


def finish_run(repo, run_id, state, error=None, **fields):
    at = now()
    update_run(repo, run_id, **fields)
    repo._batch([("UPDATE github_sync_runs SET state=?, error=?, finished_at=?, updated_at=? WHERE id=? "
                  "AND state IN ('queued','running')", (state, error, at, at, run_id))])


def run_view(row) -> dict | None:
    if row is None:
        return None
    return {k: row[k] for k in ("id", "trigger", "state", *RUN_COUNTERS, "rate_limit_remaining", "rate_limit_reset",
                                "error", "created_at", "updated_at", "finished_at")}


def counts(repo, owner) -> dict:
    row = repo._batch([(
        "SELECT count(*) total, coalesce(sum(g.starred),0) starred, "
        "coalesce(sum(r.readme_state='present'),0) with_readme FROM github_repos g "
        "LEFT JOIN github_repo_revisions r ON r.owner_id=g.owner_id AND r.id=g.current_revision_id "
        "WHERE g.owner_id=?", (owner,))])[0][0]
    return {"total": row["total"], "starred": row["starred"], "unstarred": row["total"] - row["starred"],
            "with_readme": row["with_readme"]}


# --- library views -------------------------------------------------------------------------------------------
_BADGE = re.compile(r"!\[[^\]]*\]\([^)]*\)|<img[^>]*>|<!--.*?-->", re.S)
_TAG = re.compile(r"<[^>]+>")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def readme_plain(text: str) -> str:
    """README text for meaning and summaries: images, badges, comments and HTML tags removed, links as text."""
    text = _LINK.sub(r"\1", _TAG.sub(" ", _BADGE.sub(" ", text)))
    return " ".join(text.split())


def organize_text(metadata: dict, readme_text: str) -> str:
    parts = [metadata["full_name"], metadata.get("description") or ""]
    if metadata.get("topics"):
        parts.append("Topics: " + ", ".join(metadata["topics"]))
    if metadata.get("language"):
        parts.append("Language: " + metadata["language"])
    return ". ".join(p for p in parts if p) + ". " + readme_plain(readme_text)[:12_000]


def visible(repo, owner) -> dict[str, str]:
    """item id -> current revision id for every repository with a revision (unstarred ones included)."""
    rows = repo._batch([("SELECT item_id, current_revision_id FROM github_repos WHERE owner_id=? "
                         "AND current_revision_id IS NOT NULL", (owner,))])[0]
    return {r[0]: r[1] for r in rows}


def item_inputs(repo, owner, item_ids) -> dict[str, dict]:
    """Organizer input (same shape as organize.store.item_inputs) for repository items."""
    out = {}
    for item_id in item_ids:
        row = repo_row(repo, owner, item_id)
        revision = revision_row(repo, owner, row["current_revision_id"]) if row else None
        if revision is None:
            continue
        metadata = json.loads(revision["metadata_json"])
        vector = repo._batch([("SELECT revision_id, model, vector FROM item_vectors WHERE owner_id=? AND item_id=?",
                               (owner, item_id))])[0]
        out[item_id] = {"revision": revision["id"], "text": organize_text(metadata, revision["readme_text"]),
                        "links": [metadata["html_url"]], "vector": vector[0] if vector else None}
    return out


def sort_key(repo, owner, item_id) -> tuple[str, str]:
    """(date saved, A–Z heading) for map pages: the star date and the full name."""
    row = repo_row(repo, owner, item_id)
    if row is None:
        return "", ""
    return row["starred_at"] or row["first_seen_at"], row["full_name"].casefold()


def listing(repo, owner) -> list[str]:
    """Every repository item with a revision, most recently starred first (then A–Z), for the Saved list."""
    keys = {item_id: sort_key(repo, owner, item_id) for item_id in visible(repo, owner)}
    by_name = sorted(keys, key=lambda i: (keys[i][1], i))
    return sorted(by_name, key=lambda i: keys[i][0], reverse=True)


def summary(repo, owner, item_id) -> dict | None:
    """A list summary in the same shape as an X post's (``source`` says which it is)."""
    row = repo_row(repo, owner, item_id)
    revision = revision_row(repo, owner, row["current_revision_id"]) if row else None
    if revision is None:
        return None
    metadata = json.loads(revision["metadata_json"])
    annotation = repo.annotation(owner, item_id)
    text = metadata.get("description") or readme_plain(revision["readme_text"])
    text = " ".join(text.split())
    return dict(id=item_id, source="github", author_label=row["full_name"], author_handle=None,
                published_at=row["starred_at"], imported_at=row["first_seen_at"],
                excerpt=text if len(text) <= 280 else text[:279].rstrip() + "…",
                body_state="text_present" if text else "metadata_only", possible_truncation=False, conflict_count=0,
                intent=annotation["intent"], workflow_state=annotation["workflow_state"],
                user_title=annotation["user_title"], topics=annotation["topics"], removed=False, link_count=1,
                media_count=0, media=[], repo=repo_brief(row, metadata, revision))


def repo_brief(row, metadata, revision) -> dict:
    return {"full_name": row["full_name"], "html_url": row["html_url"], "language": metadata.get("language"),
            "stargazers": row["stargazers"], "starred": bool(row["starred"]), "starred_at": row["starred_at"],
            "unstarred_at": row["unstarred_at"], "readme_state": revision["readme_state"],
            "archived": metadata.get("archived", False), "topics": metadata.get("topics", [])}


def detail(repo, owner, item_id) -> dict | None:
    row = repo_row(repo, owner, item_id)
    revision = revision_row(repo, owner, row["current_revision_id"]) if row else None
    if revision is None:
        return None
    metadata = json.loads(revision["metadata_json"])
    return {"id": item_id, "repo_id": row["repo_id"], "current_revision_id": revision["id"],
            "full_name": row["full_name"], "html_url": row["html_url"], "description": metadata.get("description"),
            "homepage": metadata.get("homepage"), "language": metadata.get("language"),
            "topics": metadata.get("topics", []), "license": metadata.get("license"),
            "archived": metadata.get("archived", False), "fork": metadata.get("fork", False),
            "default_branch": row["default_branch"], "stargazers": row["stargazers"], "forks": row["forks"],
            "pushed_at": row["pushed_at"], "starred_at": row["starred_at"], "starred": bool(row["starred"]),
            "unstarred_at": row["unstarred_at"], "first_seen_at": row["first_seen_at"],
            "last_seen_at": row["last_seen_at"],
            "readme": {"state": revision["readme_state"], "path": revision["readme_path"],
                       "sha": revision["readme_sha"], "text": revision["readme_text"],
                       "truncated": bool(revision["readme_truncated"]), "revision_id": revision["id"],
                       "checked_at": row["readme_checked_at"]},
            "annotation": repo.annotation(owner, item_id)}


def erase(repo, owner) -> tuple[str, ...]:
    """Owner erasure, inside the erasure transaction (after Learn, which removes answer sources; before items)."""
    tables = ("github_file_reads", "github_trees", "github_sync_runs")
    repo._batch([(f"DELETE FROM {table} WHERE owner_id=?", (owner,)) for table in tables])
    repo._batch([("UPDATE github_repos SET current_revision_id=NULL WHERE owner_id=?", (owner,)),
                 ("DELETE FROM github_repo_revisions WHERE owner_id=?", (owner,)),
                 ("DELETE FROM github_repos WHERE owner_id=?", (owner,))])
    return (*tables, "github_repo_revisions", "github_repos")
