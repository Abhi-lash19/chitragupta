"""The passage index: what is indexed, what is pending, indexing, forgetting and erasure (owner-scoped).

Sources (``kind``):
- ``post``: a saved post's text at its current revision (current, non-removed items of the collection);
- ``readme``: a starred repository's name, description and README at its current revision;
- ``evidence``: a research evidence extract (immutable);
- ``report``: the latest *accepted* version of a research report (drafts are not indexed);
- ``learn_answer``: a completed Learn answer, with its question as the heading;
- ``library_answer``: a completed Ask My Library answer (S5).

Never indexed: notes, annotations, triage, memories, credentials. A source whose revision changed is
re-indexed; one that disappeared (removed post, cleared conversation, deleted session) is forgotten. Vectors
use the organizer's pinned bge-small model; without it, passages are still searchable by words and get their
vectors once the model is present.

Indexing reads and embeds outside the service write lock and then writes one short transaction per batch, which
re-checks that every source is still current (a source that changed meanwhile is simply picked up again).
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import secrets
import threading

from ..storage import now
from .chunker import chunk

KINDS = ("post", "readme", "evidence", "report", "learn_answer", "library_answer")
BATCH_SOURCES = 12
MAX_SOURCE_CHARS = 60_000          # longer sources are indexed up to here (evidence is capped at 200k)
_generation = {"value": 0}         # bumped on every index write in this process (vector cache invalidation)
_generation_lock = threading.Lock()

# README cleanup keeping line structure (headings and paragraphs drive the chunker).
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_TAG = re.compile(r"<[^>\n]{0,400}>")
_COMMENT = re.compile(r"<!--.*?-->", re.S)


def generation() -> int:
    with _generation_lock:
        return _generation["value"]


def _bump():
    with _generation_lock:
        _generation["value"] += 1


def new_id() -> str:
    return secrets.token_hex(16)


@dataclass(frozen=True)
class SourceRef:
    kind: str
    source_id: str
    revision: str
    item_id: str | None = None
    session_id: str | None = None


@dataclass
class SourceText:
    ref: SourceRef
    title: str | None
    text: str


def clean_readme(text: str) -> str:
    text = _COMMENT.sub(" ", text or "")
    text = _IMAGE.sub(" ", text)
    text = _LINK.sub(r"\1", text)
    return _TAG.sub(" ", text)


# --- what should be indexed ------------------------------------------------------------------------------------

def current_sources(repo, owner) -> dict[tuple[str, str], SourceRef]:
    """Every source that should be in the index now, keyed by (kind, source_id)."""
    from ..organize import store
    from ..github import store as github
    out: dict[tuple[str, str], SourceRef] = {}
    repos = github.visible(repo, owner)
    for item_id, revision in store.visible(repo, owner).items():
        kind = "readme" if item_id in repos else "post"
        out[(kind, item_id)] = SourceRef(kind, item_id, revision, item_id=item_id)
    evidence, reports, answers = repo._batch([
        ("SELECT id, session_id FROM research_evidence WHERE owner_id=?", (owner,)),
        ("SELECT r.id report_id, r.session_id, v.id version_id, v.number FROM research_reports r "
         "JOIN report_versions v ON v.owner_id=r.owner_id AND v.report_id=r.id "
         "JOIN report_reviews w ON w.owner_id=v.owner_id AND w.version_id=v.id AND w.decision='accepted' "
         "WHERE r.owner_id=? ORDER BY v.number", (owner,)),
        ("SELECT m.id, c.item_id FROM learn_messages m JOIN learn_conversations c ON c.owner_id=m.owner_id "
         "AND c.id=m.conversation_id WHERE m.owner_id=? AND m.role='assistant' AND m.state='complete'", (owner,))])
    for row in evidence:
        out[("evidence", row[0])] = SourceRef("evidence", row[0], "1", session_id=row[1])
    for row in reports:          # ordered by number: the latest accepted version wins
        out[("report", row["report_id"])] = SourceRef("report", row["report_id"], row["version_id"],
                                                     session_id=row["session_id"])
    for row in answers:
        out[("learn_answer", row[0])] = SourceRef("learn_answer", row[0], "1", item_id=row[1])
    for row in _library_answers(repo, owner):
        out[("library_answer", row[0])] = SourceRef("library_answer", row[0], "1")
    return out


def _library_answers(repo, owner):
    exists = repo._batch([("SELECT 1 FROM sqlite_master WHERE type='table' AND name='library_messages'", ())])[0]
    if not exists:
        return []
    return repo._batch([("SELECT id FROM library_messages WHERE owner_id=? AND role='assistant' AND state='complete'",
                         (owner,))])[0]


def indexed(repo, owner) -> dict[tuple[str, str], dict]:
    return {(r["kind"], r["source_id"]): r for r in repo._batch([
        ("SELECT kind, source_id, revision, model FROM knowledge_sources WHERE owner_id=?", (owner,))])[0]}


def plan(repo, owner, model: str | None) -> tuple[list[SourceRef], list[tuple[str, str]]]:
    """(sources to index or re-embed, (kind, source_id) to forget). ``model``: the embedding model if ready."""
    current, done = current_sources(repo, owner), indexed(repo, owner)
    todo = [ref for key, ref in current.items()
            if key not in done or done[key]["revision"] != ref.revision
            or (model is not None and done[key]["model"] != model)]
    stale = [key for key in done if key not in current]
    order = {kind: n for n, kind in enumerate(KINDS)}
    todo.sort(key=lambda r: (order[r.kind], r.source_id))
    return todo, stale


def has_pending(repo, owner, model: str | None) -> bool:
    todo, stale = plan(repo, owner, model)
    return bool(todo or stale)


def status(repo, owner, model: str | None) -> dict:
    todo, stale = plan(repo, owner, model)
    row = repo._batch([("SELECT count(*), coalesce(sum(passages),0) FROM knowledge_sources WHERE owner_id=?",
                        (owner,))])[0][0]
    return {"sources": row[0], "passages": row[1], "pending": len(todo) + len(stale)}


# --- reading source text --------------------------------------------------------------------------------------

def read_texts(repo, owner, refs: list[SourceRef]) -> list[SourceText]:
    """The text to index for each source (read inside the caller's snapshot); an unreadable one has no text
    (it is recorded with no passages, so it is not retried until its revision changes)."""
    from ..github import store as github
    out = []
    for ref in refs:
        title, text = None, ""
        if ref.kind == "post":
            rows = repo._batch([("SELECT content_json FROM item_revisions WHERE owner_id=? AND item_id=? AND id=?",
                                 (owner, ref.item_id, ref.revision))])[0]
            if not rows:
                out.append(SourceText(ref, None, ""))
                continue
            content = json.loads(rows[0][0])
            author = content.get("author") or {}
            title = (author.get("authorName") or author.get("author") or "Saved post")[:300]
            text = content.get("original_text") or ""
        elif ref.kind == "readme":
            revision = github.revision_row(repo, owner, ref.revision)
            if revision is None:
                out.append(SourceText(ref, None, ""))
                continue
            metadata = json.loads(revision["metadata_json"])
            title = metadata["full_name"][:300]
            head = [metadata["full_name"], metadata.get("description") or ""]
            if metadata.get("topics"):
                head.append("Topics: " + ", ".join(metadata["topics"]))
            text = ". ".join(p for p in head if p) + "\n\n" + clean_readme(revision["readme_text"] or "")
        elif ref.kind == "evidence":
            rows = repo._batch([("SELECT title, text FROM research_evidence WHERE owner_id=? AND id=?",
                                 (owner, ref.source_id))])[0]
            if not rows:
                out.append(SourceText(ref, None, ""))
                continue
            title, text = rows[0]["title"][:300] or "Research source", rows[0]["text"]
        elif ref.kind == "report":
            rows = repo._batch([("SELECT v.body, s.question FROM report_versions v JOIN research_sessions s "
                                 "ON s.owner_id=v.owner_id AND s.id=? WHERE v.owner_id=? AND v.id=?",
                                 (ref.session_id, owner, ref.revision))])[0]
            if not rows:
                out.append(SourceText(ref, None, ""))
                continue
            title, text = ("Research: " + rows[0]["question"])[:300], rows[0]["body"]
        elif ref.kind == "learn_answer":
            rows = repo._batch([("SELECT a.content, q.content AS question FROM learn_messages a JOIN learn_messages q "
                                 "ON q.owner_id=a.owner_id AND q.id=a.reply_to WHERE a.owner_id=? AND a.id=?",
                                 (owner, ref.source_id))])[0]
            if not rows:
                out.append(SourceText(ref, None, ""))
                continue
            title, text = ("Learn: " + rows[0]["question"])[:300], rows[0]["content"]
        else:
            rows = repo._batch([("SELECT a.content, q.content AS question FROM library_messages a JOIN library_messages q "
                                 "ON q.owner_id=a.owner_id AND q.id=a.reply_to WHERE a.owner_id=? AND a.id=?",
                                 (owner, ref.source_id))])[0]
            if not rows:
                out.append(SourceText(ref, None, ""))
                continue
            title, text = ("Ask: " + rows[0]["question"])[:300], rows[0]["content"]
        out.append(SourceText(ref, title, (text or "")[:MAX_SOURCE_CHARS]))
    return out


def embed_text(title: str | None, heading: str | None, text: str) -> str:
    """What a passage is embedded and word-indexed as: its source title and heading give it context."""
    return "\n".join(p for p in (title, heading, text) if p)


# --- writing ------------------------------------------------------------------------------------------------------

def _delete_sources(repo, owner, keys):
    for kind, source_id in keys:
        rows = repo._batch([("SELECT id, fts_rowid FROM knowledge_passages WHERE owner_id=? AND kind=? AND source_id=?",
                             (owner, kind, source_id))])[0]
        steps = [("DELETE FROM passage_vectors WHERE owner_id=? AND passage_id=?", (owner, r["id"])) for r in rows]
        steps += [("DELETE FROM knowledge_fts WHERE rowid=?", (r["fts_rowid"],)) for r in rows]
        steps += [("DELETE FROM knowledge_passages WHERE owner_id=? AND kind=? AND source_id=?", (owner, kind, source_id)),
                  ("DELETE FROM knowledge_sources WHERE owner_id=? AND kind=? AND source_id=?", (owner, kind, source_id))]
        repo._batch(steps)


def write(repo, owner, texts: list[SourceText], vectors: dict[tuple[str, str], list] | None, model: str | None,
          forget: list[tuple[str, str]] = ()) -> int:
    """Replace the given sources' passages (inside the caller's transaction) after re-checking they are current.
    ``vectors``: (kind, source_id) -> one vector per passage, or None (words only). Returns passages written."""
    from ..organize.embedder import to_blob
    current = current_sources(repo, owner)
    _delete_sources(repo, owner, [k for k in forget if k not in current])
    written = 0
    at = now()
    # Explicit FTS rowids: SQLite reports -1 for INSERT … RETURNING rowid on an FTS5 table (found in S2 tests).
    next_rowid = repo._batch([("SELECT coalesce(max(rowid), 0) FROM knowledge_fts", ())])[0][0][0]
    for source in texts:
        ref = source.ref
        key = (ref.kind, ref.source_id)
        if current.get(key) != ref:
            continue                                 # changed or gone since it was read: picked up again later
        _delete_sources(repo, owner, [key])
        passages = chunk(source.text)
        source_vectors = (vectors or {}).get(key)
        has_vectors = not passages or (source_vectors is not None and len(source_vectors) == len(passages))
        repo._batch([("INSERT INTO knowledge_sources VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (owner, ref.kind, ref.source_id, ref.revision, ref.item_id, ref.session_id, source.title,
                       len(passages), model if has_vectors else None, at))])
        for ordinal, passage in enumerate(passages):
            passage_id = new_id()
            body = embed_text(source.title, passage.heading, passage.text)
            next_rowid += 1
            fts_rowid = next_rowid
            steps = [("INSERT INTO knowledge_fts(rowid, body, owner_id, passage_id) VALUES (?,?,?,?)",
                      (fts_rowid, body, owner, passage_id)),
                     ("INSERT INTO knowledge_passages VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (owner, passage_id, ref.kind, ref.source_id, ordinal, passage.start, passage.end,
                       passage.heading, passage.text, fts_rowid, ref.item_id, ref.session_id))]
            if has_vectors:
                vector = source_vectors[ordinal]
                steps.append(("INSERT INTO passage_vectors VALUES (?,?,?,?,?)",
                              (owner, passage_id, model, len(vector), to_blob(vector))))
            repo._batch(steps)
            written += 1
    _bump()
    return written


def forget(repo, owner, kind: str, source_ids) -> None:
    """Remove derived passages of sources the caller is deleting (same transaction): cleared conversations,
    deleted research sessions or evidence. The background pass would also forget them; this is immediate."""
    _delete_sources(repo, owner, [(kind, s) for s in source_ids])
    _bump()


def forget_session(repo, owner, session_id) -> None:
    keys = [(r[0], r[1]) for r in repo._batch([(
        "SELECT kind, source_id FROM knowledge_sources WHERE owner_id=? AND session_id=?", (owner, session_id))])[0]]
    _delete_sources(repo, owner, keys)
    _bump()


def erase(repo, owner) -> tuple[str, ...]:
    """Owner erasure: every index row, then an FTS merge so erased terms leave the index segments."""
    rowids = [r[0] for r in repo._batch([("SELECT fts_rowid FROM knowledge_passages WHERE owner_id=?", (owner,))])[0]]
    steps = [("DELETE FROM knowledge_fts WHERE rowid=?", (rowid,)) for rowid in rowids]
    steps += [("DELETE FROM knowledge_fts WHERE owner_id=?", (owner,)),
              ("DELETE FROM passage_vectors WHERE owner_id=?", (owner,)),
              ("DELETE FROM knowledge_passages WHERE owner_id=?", (owner,)),
              ("DELETE FROM knowledge_sources WHERE owner_id=?", (owner,)),
              ("INSERT INTO knowledge_fts(knowledge_fts) VALUES('optimize')", ())]
    repo._batch(steps)
    _bump()
    return ("passage_vectors", "knowledge_passages", "knowledge_sources", "knowledge_fts")


# --- the background pass (run by the organizer thread) --------------------------------------------------------------

def run_pending(read, write_txn, embedder, owner, cancelled, *, model_tag: str, max_batches=100_000) -> int:
    """Index everything pending, in batches. ``read(fn)``/``write_txn(fn)`` run ``fn(repo)`` in a snapshot /
    a transaction under the write lock; ``cancelled()`` stops between batches. Returns passages written."""
    model = model_tag if embedder is not None and embedder.issue() is None else None
    total = 0
    for _ in range(max_batches):
        if cancelled():
            return total
        todo, stale = read(lambda repo: plan(repo, owner, model))
        if not todo and not stale:
            return total
        batch = todo[:BATCH_SOURCES]
        texts = read(lambda repo: read_texts(repo, owner, batch)) if batch else []
        vectors = None
        if model is not None and texts:
            pieces, owners = [], []
            for source in texts:
                for passage in chunk(source.text):
                    pieces.append(embed_text(source.title, passage.heading, passage.text))
                    owners.append((source.ref.kind, source.ref.source_id))
            vectors = {}
            if pieces:
                for key, vector in zip(owners, embedder.posts(pieces)):
                    vectors.setdefault(key, []).append(vector)
        if cancelled():
            return total
        total += write_txn(lambda repo: write(repo, owner, texts, vectors, model, forget=list(stale)))
    return total
