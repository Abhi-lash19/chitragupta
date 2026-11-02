"""Library map storage: the owner's editable tree, placements, organize state, vectors and jobs.

Invariants (all owner-scoped, local backend):
- Source rows, annotations, manual flat topics and category choices are never written here.
- An owner's placement (accepted or rejected) is never changed by automatic organizing or Sarvam; a rejected
  node is never proposed again for that item.
- Counts include only current, non-removed items of the configured collection, the owner's starred GitHub
  repositories (unstarred ones stay: nothing is deleted) and active nodes.
- Organizing is idempotent and resumable: an item is (re)organized when its current revision or the embedding
  model changed, or, for an owner-started run, when it is still waiting for review.
"""
from __future__ import annotations

import json
import re
import secrets
import unicodedata

from ..contracts import SafeError
from ..storage import now
from ..taxonomy_seed import GITHUB, SEED

MAX_KEYWORDS = 12
UNSORTED = "unsorted"


def new_id() -> str:
    return secrets.token_hex(16)


def clean_name(value, limit=60) -> tuple[str, str]:
    if not isinstance(value, str):
        raise SafeError("invalid_request")
    display = " ".join(unicodedata.normalize("NFC", value).split())
    if not 1 <= len(display) <= limit or any(unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn") for c in display):
        raise SafeError("invalid_request")
    return display, display.casefold()


def clean_keywords(values) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, list) or len(values) > MAX_KEYWORDS:
        raise SafeError("invalid_request")
    out: list[str] = []
    for value in values:
        word = clean_name(value, 40)[0].casefold()
        if word not in out:
            out.append(word)
    return out


# --- visibility ------------------------------------------------------------------------------------------
def visible(repo, owner) -> dict[str, str]:
    """item id -> current revision id, for current, non-removed items of the configured collection, plus the
    owner's GitHub repositories (their revision ids come from the GitHub revision table)."""
    from ..github import store as github
    out = github.visible(repo, owner)
    collection = repo._collection_id(owner)
    if collection is None:
        return out
    rows = repo._batch([(
        "SELECT i.id, i.current_revision_id FROM items i JOIN library_entries e ON e.owner_id=i.owner_id "
        "AND e.item_id=i.id AND e.revision_id=i.current_revision_id JOIN collection_items c ON c.owner_id=i.owner_id "
        "AND c.item_id=i.id AND c.collection_id=? AND c.user_removed_at IS NULL WHERE i.owner_id=?",
        (collection, owner))])[0]
    return out | {r[0]: r[1] for r in rows}


def github_items(repo, owner, item_ids) -> set[str]:
    ids = list(item_ids)
    found: set[str] = set()
    for start in range(0, len(ids), 200):
        part = ids[start:start + 200]
        marks = ",".join("?" * len(part))
        found |= {r[0] for r in repo._batch([(f"SELECT item_id FROM github_repos WHERE owner_id=? "
                                              f"AND item_id IN ({marks})", (owner, *part))])[0]}
    return found


# --- taxonomy ----------------------------------------------------------------------------------------------
def seed(repo, owner) -> bool:
    """Insert the starting tree once (caller holds the write transaction). Later edits are the owner's."""
    if repo._batch([("SELECT 1 FROM taxonomy_nodes WHERE owner_id=? LIMIT 1", (owner,))])[0]:
        return False
    at = now()
    steps = []

    def add(parent, depth, ordinal, entry):
        key, name, description, keywords, children = entry
        node = new_id()
        steps.append(("INSERT INTO taxonomy_nodes VALUES (?,?,?,?,?,?,?,?,?, 'seed','active',?,1,?,?)",
                      (owner, node, parent, depth, key, name, name.casefold(), description,
                       json.dumps(list(keywords)), ordinal, at, at)))
        for index, child in enumerate(children):
            add(node, depth + 1, index, child)

    for index, entry in enumerate(SEED):
        add(None, 0, index, entry)
    repo._batch(steps)
    return True


def nodes(repo, owner, *, archived=False) -> list[dict]:
    rows = repo._batch([("SELECT * FROM taxonomy_nodes WHERE owner_id=?" + ("" if archived else " AND state='active'")
                         + " ORDER BY depth, ordinal, name_key", (owner,))])[0]
    out = [dict(r) | {"keywords": json.loads(r["keywords_json"])} for r in rows]
    by_id = {n["id"]: n for n in out}
    for n in out:
        top = n
        while top["parent_id"] is not None and top["parent_id"] in by_id:
            top = by_id[top["parent_id"]]
        n["category_id"] = top["id"]
        n["github"] = top["seed_key"] == GITHUB
    return out


def node_row(repo, owner, node_id) -> dict:
    rows = repo._batch([("SELECT * FROM taxonomy_nodes WHERE owner_id=? AND id=?", (owner, node_id))])[0]
    if not rows:
        raise SafeError("not_found")
    return dict(rows[0])


def node_view(row) -> dict:
    return {"id": row["id"], "parent_id": row["parent_id"], "depth": row["depth"], "name": row["name"],
            "description": row["description"], "keywords": json.loads(row["keywords_json"]), "origin": row["origin"],
            "state": row["state"], "version": row["version"]}


def create_node(repo, owner, parent_id, name, description, keywords) -> dict:
    display, key = clean_name(name)
    if not isinstance(description, str) or len(description) > 400:
        raise SafeError("invalid_request")
    words = clean_keywords(keywords)
    with repo.transaction():
        seed(repo, owner)
        depth = 0
        if parent_id is not None:
            parent = node_row(repo, owner, parent_id)
            if parent["state"] != "active" or parent["depth"] >= 2:
                raise SafeError("invalid_request")
            depth = parent["depth"] + 1
        if repo._batch([("SELECT 1 FROM taxonomy_nodes WHERE owner_id=? AND coalesce(parent_id,'')=coalesce(?, '') "
                         "AND name_key=? AND state='active'", (owner, parent_id, key))])[0]:
            raise SafeError("topic_exists")
        ordinal = repo._batch([("SELECT coalesce(max(ordinal),-1)+1 FROM taxonomy_nodes WHERE owner_id=? "
                                "AND coalesce(parent_id,'')=coalesce(?, '')", (owner, parent_id))])[0][0][0]
        node, at = new_id(), now()
        repo._batch([("INSERT INTO taxonomy_nodes VALUES (?,?,?,?,NULL,?,?,?,?, 'user','active',?,1,?,?)",
                      (owner, node, parent_id, depth, display, key, " ".join(description.split()),
                       json.dumps(words), ordinal, at, at))])
        return node_view(node_row(repo, owner, node))


def update_node(repo, owner, node_id, expected_version, *, name, description, keywords) -> dict:
    display, key = clean_name(name)
    if not isinstance(description, str) or len(description) > 400:
        raise SafeError("invalid_request")
    words = clean_keywords(keywords)
    with repo.transaction():
        row = node_row(repo, owner, node_id)
        if row["state"] != "active":
            raise SafeError("not_found")
        if row["version"] != expected_version:
            raise SafeError("version_mismatch")
        if key != row["name_key"] and repo._batch([(
                "SELECT 1 FROM taxonomy_nodes WHERE owner_id=? AND coalesce(parent_id,'')=coalesce(?, '') "
                "AND name_key=? AND state='active' AND id<>?", (owner, row["parent_id"], key, node_id))])[0]:
            raise SafeError("topic_exists")
        repo._batch([("UPDATE taxonomy_nodes SET name=?, name_key=?, description=?, keywords_json=?, "
                      "version=version+1, updated_at=? WHERE owner_id=? AND id=?",
                      (display, key, " ".join(description.split()), json.dumps(words), now(), owner, node_id))])
        return node_view(node_row(repo, owner, node_id))


def archive_node(repo, owner, node_id, expected_version) -> dict:
    """Archive a node and everything under it. Items left with no accepted place go back to review."""
    with repo.transaction():
        row = node_row(repo, owner, node_id)
        if row["state"] != "active":
            raise SafeError("not_found")
        if row["version"] != expected_version:
            raise SafeError("version_mismatch")
        ids = [node_id]
        frontier = [node_id]
        while frontier:
            marks = ",".join("?" * len(frontier))
            frontier = [r[0] for r in repo._batch([(f"SELECT id FROM taxonomy_nodes WHERE owner_id=? AND parent_id IN ({marks}) "
                                                    "AND state='active'", (owner, *frontier))])[0]]
            ids += frontier
        marks = ",".join("?" * len(ids))
        affected = [r[0] for r in repo._batch([(f"SELECT DISTINCT item_id FROM item_placements WHERE owner_id=? "
                                                f"AND node_id IN ({marks}) AND state='accepted'", (owner, *ids))])[0]]
        at = now()
        repo._batch([(f"UPDATE taxonomy_nodes SET state='archived', version=version+1, updated_at=? "
                      f"WHERE owner_id=? AND id IN ({marks})", (at, owner, *ids)),
                     (f"DELETE FROM item_placements WHERE owner_id=? AND node_id IN ({marks}) AND state='suggested'",
                      (owner, *ids))])
        for item in affected:
            refresh_status(repo, owner, item, decided_by=None)
        return {"archived_nodes": len(ids), "affected_items": len(affected)}


# --- placements ----------------------------------------------------------------------------------------------
def placements(repo, owner, item_ids) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {i: [] for i in item_ids}
    ids = list(item_ids)
    for start in range(0, len(ids), 200):
        part = ids[start:start + 200]
        marks = ",".join("?" * len(part))
        for r in repo._batch([(f"SELECT p.*, n.state node_state FROM item_placements p JOIN taxonomy_nodes n "
                               f"ON n.owner_id=p.owner_id AND n.id=p.node_id WHERE p.owner_id=? AND p.item_id IN ({marks})",
                               (owner, *part))])[0]:
            out[r["item_id"]].append(dict(r))
    return out


def refresh_status(repo, owner, item_id, *, decided_by):
    """Recompute an organized item's status from its placements (caller holds the transaction)."""
    state = repo._batch([("SELECT * FROM item_organize_state WHERE owner_id=? AND item_id=?", (owner, item_id))])[0]
    if not state:
        return
    rows = placements(repo, owner, [item_id])[item_id]
    active = [r for r in rows if r["node_state"] == "active"]
    if any(r["state"] == "accepted" for r in active):
        status = "placed"
    elif state[0]["status"] == "unsorted" and not any(r["state"] == "suggested" for r in active):
        status = "unsorted"
    else:
        status = "review"
    repo._batch([("UPDATE item_organize_state SET status=?, decided_by=coalesce(?, decided_by), updated_at=? "
                  "WHERE owner_id=? AND item_id=?", (status, decided_by, now(), owner, item_id))])


def correct(repo, owner, item_id, node_id, action) -> None:
    """The owner's decision: ``accept`` places the item (and clears other open suggestions), ``reject``
    removes it from that place for good (automatic organizing never proposes it again)."""
    if action not in ("accept", "reject"):
        raise SafeError("invalid_request")
    with repo.transaction():
        revision = visible(repo, owner).get(item_id)
        if revision is None:
            raise SafeError("not_found")
        node = node_row(repo, owner, node_id)
        if node["state"] != "active":
            raise SafeError("not_found")
        at = now()
        state = "accepted" if action == "accept" else "rejected"
        steps = [("INSERT INTO item_placements VALUES (?,?,?, 'manual', ?, NULL, 'owner', ?, ?) "
                  "ON CONFLICT(owner_id,item_id,node_id) DO UPDATE SET origin='manual', state=excluded.state, "
                  "reason='owner', revision_id=excluded.revision_id, updated_at=excluded.updated_at",
                  (owner, item_id, node_id, state, revision, at))]
        if action == "accept":
            steps.append(("DELETE FROM item_placements WHERE owner_id=? AND item_id=? AND state='suggested'",
                          (owner, item_id)))
            if node["depth"] == 2:   # placing in a subtopic also places in its topic (categories roll up)
                steps.append(("INSERT INTO item_placements VALUES (?,?,?, 'manual','accepted', NULL, 'owner', ?, ?) "
                              "ON CONFLICT(owner_id,item_id,node_id) DO UPDATE SET origin='manual', state='accepted', "
                              "reason='owner', updated_at=excluded.updated_at",
                              (owner, item_id, node["parent_id"], revision, at)))
        repo._batch(steps)
        if not repo._batch([("SELECT 1 FROM item_organize_state WHERE owner_id=? AND item_id=?", (owner, item_id))])[0]:
            repo._batch([("INSERT INTO item_organize_state VALUES (?,?,?, 'review', 'owner', 'owner', NULL, '[]', ?)",
                          (owner, item_id, revision, at))])
        refresh_status(repo, owner, item_id, decided_by="owner")


# --- organize state and vectors ------------------------------------------------------------------------------
def pending(repo, owner, model, *, since=None, limit=16) -> list[str]:
    """Items needing (re)organizing: never organized, revision changed, model changed, or (``since``: an
    owner-started run) still in review/unsorted and not touched since the run began."""
    current = visible(repo, owner)
    states = {r["item_id"]: r for r in repo._batch([(
        "SELECT item_id, revision_id, model, status, updated_at FROM item_organize_state WHERE owner_id=?",
        (owner,))])[0]}
    out = []
    for item_id in sorted(current):
        s = states.get(item_id)
        if s is None or s["revision_id"] != current[item_id] or s["model"] != model \
                or (since is not None and s["status"] in ("review", "unsorted") and s["updated_at"] < since):
            out.append(item_id)
            if len(out) >= limit:
                break
    return out


def remaining(repo, owner, model, *, since=None) -> int:
    return len(pending(repo, owner, model, since=since, limit=10**9))


def item_inputs(repo, owner, item_ids) -> dict[str, dict]:
    """Text, links, revision and any stored vector for each item (read inside the caller's snapshot). A GitHub
    repository's text is its name, description, topics, language and README; its link is the repository."""
    from ..github import store as github
    repos = github_items(repo, owner, item_ids)
    out = github.item_inputs(repo, owner, [i for i in item_ids if i in repos])
    current = visible(repo, owner)
    for item_id in item_ids:
        if item_id in repos:
            continue
        revision = current.get(item_id)
        if revision is None:
            continue
        content = json.loads(repo._batch([("SELECT content_json FROM item_revisions WHERE owner_id=? AND item_id=? "
                                           "AND id=?", (owner, item_id, revision))])[0][0][0])
        vector = repo._batch([("SELECT revision_id, model, vector FROM item_vectors WHERE owner_id=? AND item_id=?",
                               (owner, item_id))])[0]
        out[item_id] = {"revision": revision, "text": content.get("original_text") or "",
                        "links": [link.get("url", "") for link in content.get("links") or ()],
                        "vector": vector[0] if vector else None}
    return out


def keyword_hits(repo, owner, node_keywords: dict[str, list[str]], item_ids) -> dict[str, set[str]]:
    """item id -> nodes whose keywords occur in the item's text, through the existing FTS5 index (posts) or a
    whole-word phrase match on the organizing text (GitHub repositories, which are not in the post index)."""
    hits: dict[str, set[str]] = {i: set() for i in item_ids}
    if not item_ids:
        return hits
    repos = github_items(repo, owner, item_ids)
    if repos:
        from ..github import store as github
        texts = {i: v["text"].casefold() for i, v in github.item_inputs(repo, owner, list(repos)).items()}
        for node, words in node_keywords.items():
            patterns = [re.compile(r"(?<!\w)" + re.escape(w.casefold()) + r"(?!\w)") for w in words if w.strip()]
            for item_id, text in texts.items():
                if any(p.search(text) for p in patterns):
                    hits[item_id].add(node)
        item_ids = [i for i in item_ids if i not in repos]
        if not item_ids:
            return hits
    marks = ",".join("?" * len(item_ids))
    for node, words in node_keywords.items():
        phrases = [w for w in words if w.strip()]
        if not phrases:
            continue
        expression = "body : (" + " OR ".join('"' + w.replace('"', '""') + '"' for w in phrases) + ")"
        try:
            rows = repo._batch([(f"SELECT e.item_id FROM items_fts f JOIN library_entries e ON e.fts_rowid=f.rowid "
                                 f"AND e.owner_id=f.owner_id AND e.item_id=f.item_id WHERE f.owner_id=? AND "
                                 f"items_fts MATCH ? AND e.item_id IN ({marks})", (owner, expression, *item_ids))])[0]
        except Exception:
            continue    # a keyword the FTS5 query syntax cannot express is simply no evidence
        for r in rows:
            hits[r[0]].add(node)
    return hits


def confirmed_examples(repo, owner, model) -> list[tuple[str, bytes, list[str]]]:
    """(item, vector, accepted topic nodes) for items the owner or Sarvam placed."""
    rows = repo._batch([(
        "SELECT p.item_id, group_concat(p.node_id) nodes, v.vector FROM item_placements p JOIN item_vectors v "
        "ON v.owner_id=p.owner_id AND v.item_id=p.item_id AND v.model=? JOIN taxonomy_nodes n ON n.owner_id=p.owner_id "
        "AND n.id=p.node_id AND n.state='active' AND n.depth=1 WHERE p.owner_id=? AND p.state='accepted' "
        "AND p.origin IN ('manual','sarvam') GROUP BY p.item_id", (model, owner))])[0]
    return [(r[0], r[2], r[1].split(",")) for r in rows]


def save_decision(repo, owner, item_id, revision, model, vector_blob, decision, *, decided_by="local"):
    """Replace the item's automatic rows with this decision; owner/Sarvam rows and rejections are kept."""
    at = now()
    steps = [("INSERT INTO item_vectors VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner_id,item_id) DO UPDATE SET "
              "revision_id=excluded.revision_id, model=excluded.model, dim=excluded.dim, vector=excluded.vector, "
              "created_at=excluded.created_at", (owner, item_id, revision, model, len(vector_blob) // 4, vector_blob, at)),
             ("DELETE FROM item_placements WHERE owner_id=? AND item_id=? AND origin='auto'", (owner, item_id))]
    keep = "ON CONFLICT(owner_id,item_id,node_id) DO NOTHING"
    for node, score, reason in decision.accepted:
        steps.append((f"INSERT INTO item_placements VALUES (?,?,?, 'auto','accepted', ?, ?, ?, ?) {keep}",
                      (owner, item_id, node, None if score is None else round(float(score), 4), reason, revision, at)))
    for node, score in decision.suggested:
        steps.append((f"INSERT INTO item_placements VALUES (?,?,?, 'auto','suggested', ?, 'candidate', ?, ?) {keep}",
                      (owner, item_id, node, round(float(score), 4), revision, at)))
    steps.append(("INSERT INTO item_organize_state VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(owner_id,item_id) DO UPDATE "
                  "SET revision_id=excluded.revision_id, status=excluded.status, decided_by=excluded.decided_by, "
                  "model=excluded.model, best_score=excluded.best_score, candidates_json=excluded.candidates_json, "
                  "updated_at=excluded.updated_at",
                  (owner, item_id, revision, decision.status, decided_by, model,
                   None if decision.best is None else round(float(decision.best), 4),
                   json.dumps([[n, round(float(s), 4)] for n, s in decision.candidates]), at)))
    repo._batch(steps)


def keep_owner_decision(repo, owner, item_id, revision, model, vector_blob):
    """An item the owner (or Sarvam) already placed keeps its placements; only its vector/revision refresh."""
    at = now()
    repo._batch([("INSERT INTO item_vectors VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner_id,item_id) DO UPDATE SET "
                  "revision_id=excluded.revision_id, model=excluded.model, dim=excluded.dim, vector=excluded.vector, "
                  "created_at=excluded.created_at", (owner, item_id, revision, model, len(vector_blob) // 4,
                                                     vector_blob, at)),
                 ("DELETE FROM item_placements WHERE owner_id=? AND item_id=? AND origin='auto'", (owner, item_id)),
                 ("INSERT INTO item_organize_state VALUES (?,?,?, 'placed', 'owner', ?, NULL, '[]', ?) "
                  "ON CONFLICT(owner_id,item_id) DO UPDATE SET revision_id=excluded.revision_id, model=excluded.model, "
                  "updated_at=excluded.updated_at", (owner, item_id, revision, model, at))])
    refresh_status(repo, owner, item_id, decided_by=None)


# --- jobs ------------------------------------------------------------------------------------------------------
JOB_FIELDS = ("id", "kind", "trigger", "state", "total", "done", "placed", "review", "unsorted", "item_limit",
              "max_micros", "spent_micros", "calls", "error", "created_at", "updated_at", "finished_at")


def job_view(row) -> dict | None:
    return None if row is None else {k: row[k] for k in JOB_FIELDS}


def open_job(repo, owner, kind=None) -> dict | None:
    rows = repo._batch([("SELECT * FROM organize_jobs WHERE owner_id=? AND state IN ('queued','running') "
                         "AND (? IS NULL OR kind=?) ORDER BY created_at, id LIMIT 1", (owner, kind, kind))])[0]
    return dict(rows[0]) if rows else None


def latest_job(repo, owner) -> dict | None:
    rows = repo._batch([("SELECT * FROM organize_jobs WHERE owner_id=? ORDER BY created_at DESC, id DESC LIMIT 1",
                         (owner,))])[0]
    return dict(rows[0]) if rows else None


def enqueue(repo, owner, kind, trigger, *, item_limit=None, max_micros=None) -> dict:
    """One open job per kind: asking again returns the job already queued or running."""
    existing = open_job(repo, owner, kind)
    if existing is not None:
        return existing
    at = now()
    job = new_id()
    repo._batch([("INSERT INTO organize_jobs (owner_id,id,kind,trigger,state,item_limit,max_micros,created_at,updated_at) "
                  "VALUES (?,?,?,?, 'queued', ?,?,?,?)", (owner, job, kind, trigger, item_limit, max_micros, at, at))])
    return dict(repo._batch([("SELECT * FROM organize_jobs WHERE id=?", (job,))])[0][0])


def update_job(repo, job_id, **fields):
    if not fields:
        return
    names = ", ".join(f"{name}=?" for name in fields)
    repo._batch([(f"UPDATE organize_jobs SET {names}, updated_at=? WHERE id=?", (*fields.values(), now(), job_id))])


def finish_job(repo, job_id, state, error=None):
    at = now()
    repo._batch([("UPDATE organize_jobs SET state=?, error=?, finished_at=?, updated_at=? WHERE id=? "
                  "AND state IN ('queued','running')", (state, error, at, at, job_id))])


# --- erasure ---------------------------------------------------------------------------------------------------
def erase(repo, owner) -> tuple[str, ...]:
    """Owner erasure (inside the erasure transaction). Spend tags stay with the permanent spend ledger."""
    tables = ("item_placements", "item_organize_state", "item_vectors", "organize_jobs", "taxonomy_nodes")
    repo._batch([(f"DELETE FROM {table} WHERE owner_id=?", (owner,)) for table in tables])
    return tables
