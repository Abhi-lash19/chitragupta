"""Saved context for Learn (S4) and Ask My Library (S5): retrieve → Prism relevance gate → labelled excerpts.

1. Candidates come from the passage index (``retrieve.search``): the same owner's current, non-removed items,
   their research extracts and accepted reports, and earlier answers. The item being discussed is excluded (it is
   already in the prompt). At most ``per_item`` passages per item keep the set diverse.
2. One Prism request judges every candidate ("would this genuinely help answer the question?"). Only P ≥ 0.5 is
   kept (S0 gate G1: precision@5 0.687 → 0.812; every unanswerable question kept nothing). Nothing relevant
   means no saved context, never padding.
3. The kept excerpts get labels L1, L2, … in relevance order, within a size budget.

Disclosure (D-77 O2): the excerpt text of saved posts, repositories, research and earlier answers, plus the owner's
own note on an item when it has one. Never titles the owner typed, triage state, topics, memories or keys.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..ai import prism
from . import retrieve

KINDS = frozenset({"post", "readme", "evidence", "report", "learn_answer", "library_answer"})
KIND_TEXT = {"post": "saved post", "readme": "saved repository", "evidence": "research source",
             "report": "research report", "learn_answer": "earlier Learn answer",
             "library_answer": "earlier library answer"}
CANDIDATES = 15                  # S0 measured the gate on 15 candidates per question
EXCERPT_CHARS = 1200
NOTE_CHARS = 500
PRISM_CHARS = 600


@dataclass
class Context:
    label: str
    kind: str
    source_id: str
    item_id: str | None
    session_id: str | None
    title: str | None
    heading: str | None
    excerpt: str
    note: str | None = None
    relevance: float | None = None
    via: str | None = None          # the graph relation that brought it in, e.g. "builds_on (owner)"

    def ref(self) -> dict:
        """What the reader sees as a chip (never the excerpt itself)."""
        return {"label": self.label, "kind": self.kind, "item_id": self.item_id, "session_id": self.session_id,
                "title": self.title, "via": self.via}

    def prompt(self) -> dict:
        entry = {"label": self.label, "kind": KIND_TEXT[self.kind], "title": self.title, "text": self.excerpt}
        if self.heading:
            entry["section"] = self.heading
        if self.note:
            entry["owner_note"] = self.note
        if self.via:
            relation, _, who = self.via.partition(" (")
            entry["connection"] = {"relation": relation.replace("_", " "),
                                   "said_by": {"owner)": "the owner", "model)": "a model judgement"}.get(
                                       who, "shared concepts")}
        return entry


def available(repo, owner, exclude_items=()) -> tuple[bool, bool]:
    """(anything else is indexed, any vectors exist): skip retrieval, embedding and Prism when there is nothing."""
    exclude = list(exclude_items)
    marks = ",".join("?" * len(exclude)) or "''"
    other = repo._batch([(f"SELECT 1 FROM knowledge_sources WHERE owner_id=? AND passages>0 "
                          f"AND (item_id IS NULL OR item_id NOT IN ({marks})) LIMIT 1", (owner, *exclude))])[0]
    vectors = repo._batch([("SELECT 1 FROM passage_vectors WHERE owner_id=? LIMIT 1", (owner,))])[0] or \
        repo._batch([("SELECT 1 FROM item_vectors WHERE owner_id=? LIMIT 1", (owner,))])[0]
    return bool(other), bool(vectors)


def candidates(repo, owner, query: str, *, query_vector, model, exclude_items=(), kinds=KINDS,
               limit: int = CANDIDATES, per_item: int = 1) -> list[retrieve.Hit]:
    from ..organize import store
    live = set(store.visible(repo, owner))
    hits = retrieve.search(repo, owner, query, query_vector=query_vector, model=model, live=live,
                           exclude_items=exclude_items, kinds=kinds)
    out, per = [], {}
    for hit in hits:
        key = hit.item_id or hit.session_id or hit.source_id
        if per.get(key, 0) >= per_item:
            continue
        per[key] = per.get(key, 0) + 1
        out.append(hit)
        if len(out) >= limit:
            break
    return out


def graph_expand(repo, owner, hits: list[retrieve.Hit], anchors: list[str], *, limit: int = CANDIDATES,
                 extra: int = 3, query: str = "", drop_rejected: bool = True) -> tuple[list[retrieve.Hit], dict[str, str]]:
    """Add up to ``extra`` items connected to the anchors in the knowledge graph (D-78 step 4). Returns
    (candidates, item -> relation); still Prism-gated after. A rejected partner is never added. With
    ``drop_rejected`` (Learn: the anchor is the post being studied) items the owner rejected as unrelated to it are
    also removed from the search hits; Ask's anchors are only its own top hits, so there a post search found
    stays even when its pair with another hit was rejected."""
    from ..organize import store
    from . import graph
    try:
        via = graph.graph_context(repo, owner, anchors, limit=extra)
        from . import experience
        try:
            retrieved = {}
            evidence_via = experience.graph_context(repo, owner, anchors, limit=extra, query=query, retrieved=retrieved)
        except Exception:
            evidence_via = {}  # optional engine failure must preserve the existing graph path
        via = dict(list((evidence_via | {k: v for k, v in via.items() if k not in evidence_via}).items())[:extra])
        blocked = set().union(*(graph.rejected_partners(repo, owner, a) for a in anchors))             if anchors and drop_rejected else set()
    except Exception:
        return hits, {}                            # the graph is optional: retrieval works without it
    kept = [h for h in hits if h.item_id is None or h.item_id not in blocked]
    have = {h.item_id for h in kept if h.item_id}
    live = set(store.visible(repo, owner))
    missing = [i for i in via if i not in have and i in live and i not in anchors]
    added: list[retrieve.Hit] = []
    if missing:
        best = retrieve._best_passages(repo, owner, missing, [])
        rows = retrieve._passages(repo, owner, set(best.values()))
        for item in missing:
            if item in retrieved:
                doc, unit = retrieved[item]
                uid = f"{item}:{doc['revision']}:{unit['start']}:{unit['end']}"
                added.append(retrieve.Hit(uid, doc["kind"], item, item, None, None, None, unit["text"],
                                          unit["start"], unit["end"], 0.0, {"graph"}))
                continue
            p = rows.get(best.get(item))
            if p is None:
                continue
            added.append(retrieve.Hit(best[item], p["kind"], p["source_id"], p["item_id"], p["session_id"], p["title"],
                                      p["heading"], p["text"], p["start"], p["end"], 0.0, {"graph"}))
    out = kept[:max(0, limit - len(added))] + added
    return out, {i: v for i, v in via.items() if i in {h.item_id for h in out}}


def prism_text(hit: retrieve.Hit) -> str:
    head = " — ".join(p for p in (KIND_TEXT[hit.kind], hit.title, hit.heading) if p)
    return f"{head}\n{hit.text[:PRISM_CHARS]}"


def notes(repo, owner, item_ids) -> dict[str, str]:
    """The owner's own note per item, where there is one (D-77 O2), shortened."""
    ids = [i for i in dict.fromkeys(item_ids) if i]
    out = {}
    for start in range(0, len(ids), 200):
        part = ids[start:start + 200]
        marks = ",".join("?" * len(part))
        for row in repo._batch([(f"SELECT item_id, note FROM item_annotations WHERE owner_id=? AND item_id IN ({marks}) "
                                 f"AND note <> ''", (owner, *part))])[0]:
            out[row[0]] = row[1][:NOTE_CHARS]
    return out


def select(hits: list[retrieve.Hit], probabilities: list[float], *, max_selected: int, total_chars: int,
           note_by_item: dict[str, str] | None = None, threshold: float = prism.GATE_THRESHOLD,
           via_by_item: dict[str, str] | None = None) -> list[Context]:
    """Kept candidates, most relevant first, labelled L1…, within the size budget."""
    ranked = sorted((k for k in range(len(hits)) if probabilities[k] >= threshold), key=lambda k: -probabilities[k])
    out, used = [], 0
    for k in ranked:
        hit = hits[k]
        excerpt = hit.text[:EXCERPT_CHARS]
        if out and used + len(excerpt) > total_chars:
            break
        used += len(excerpt)
        out.append(Context(f"L{len(out) + 1}", hit.kind, hit.source_id, hit.item_id, hit.session_id, hit.title,
                           hit.heading, excerpt, (note_by_item or {}).get(hit.item_id), round(probabilities[k], 4),
                           (via_by_item or {}).get(hit.item_id)))
        if len(out) >= max_selected:
            break
    return out


def gate_state(question: str, anchor_text: str | None) -> dict:
    state = {"question": question[:2000]}
    if anchor_text:
        state["currently_reading"] = prism.framed(anchor_text, 400)
    return state
