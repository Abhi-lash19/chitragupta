"""Placement policy: local meaning (embeddings) + keyword evidence (FTS5) + the owner's corrections.

Thresholds come from the 2026-11-01 measurements in docs/library-map.md (invented labelled set plus aggregate
counts on the real library), not from defaults:
- top-3 topics contain the right one 80% of the time, top-8 96%: suggestions show 3, Sarvam sees 8.
- a top-1 lead (margin) of ≥ 0.05 over the runner-up was right 100% of the time on the invented set (14% of
  posts), so it is accepted without a keyword.
- a topic keyword is accepted only when that topic is also among the 3 closest meanings.
- best similarity < 0.50 with no keyword: the post fits no topic (≈ 7% of the real library) → Unsorted.
- a post ≥ 0.85 similar to one the owner (or Sarvam) placed follows that placement; the most similar pair of
  different-topic invented posts was 0.70.
Rejected placements are never proposed again; manual placements are never changed here.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SUGGEST_K = 3
CANDIDATE_K = 8
MARGIN = 0.05
FLOOR = 0.50
NEAR = 0.85
MAX_KEYWORD_TOPICS = 2


@dataclass(frozen=True)
class Node:
    id: str
    depth: int
    parent_id: str | None
    category_id: str
    github: bool                   # inside the GitHub category


@dataclass
class Decision:
    status: str                                    # placed | review | unsorted
    accepted: list[tuple[str, float | None, str]] = field(default_factory=list)   # (node, score, reason)
    suggested: list[tuple[str, float]] = field(default_factory=list)
    candidates: list[tuple[str, float]] = field(default_factory=list)
    best: float | None = None


def decide(scores: dict[str, float], nodes: dict[str, Node], *, keyword_hits: set[str], github_link: bool,
           rejected: set[str], confirmed_neighbours: list[tuple[float, list[str]]]) -> Decision:
    """``scores``: similarity of the post to every active topic/subtopic node (GitHub ones included).
    ``confirmed_neighbours``: (similarity, node ids) for owner/Sarvam-placed posts most similar to this one."""
    general = sorted(((s, n) for n, s in scores.items() if nodes[n].depth == 1 and not nodes[n].github
                      and n not in rejected), reverse=True)
    best = general[0][0] if general else None
    top3 = [n for _, n in general[:SUGGEST_K]]
    accepted: list[tuple[str, float | None, str]] = []
    for similarity, placed in confirmed_neighbours:
        if similarity >= NEAR:
            for node in placed:
                if node in nodes and node not in rejected and not nodes[node].github \
                        and node not in [a[0] for a in accepted]:
                    accepted.append((node, scores.get(node), "like_confirmed"))
            break
    if not accepted:
        keyed = [n for n in top3 if n in keyword_hits][:MAX_KEYWORD_TOPICS]
        accepted = [(n, scores[n], "keyword_and_meaning") for n in keyed]
    if not accepted and len(general) >= 2 and general[0][0] - general[1][0] >= MARGIN and general[0][0] >= FLOOR:
        accepted = [(general[0][1], general[0][0], "clear_meaning")]
    elif not accepted and len(general) == 1 and general[0][0] >= FLOOR:
        accepted = [(general[0][1], general[0][0], "clear_meaning")]
    # A subtopic follows its accepted topic only on its own keyword evidence.
    for topic, _, _ in list(accepted):
        if nodes[topic].depth != 1:
            continue
        children = sorted(((scores.get(n, -1.0), n) for n in keyword_hits
                           if n in nodes and nodes[n].parent_id == topic and n not in rejected), reverse=True)
        if children:
            accepted.append((children[0][1], scores.get(children[0][1]), "keyword"))
    topical = bool(accepted)
    if github_link:
        repo_nodes = sorted(((s, n) for n, s in scores.items() if nodes[n].github and nodes[n].depth == 1
                             and n not in rejected), reverse=True)
        if repo_nodes:
            accepted.append((repo_nodes[0][1], repo_nodes[0][0], "github_link"))
    # A repository is already visible under GitHub; its technical topic still goes to review when uncertain.
    if topical:
        status = "placed"
    elif best is not None and (best >= FLOOR or keyword_hits):
        status = "review"
    else:
        status = "placed" if accepted else "unsorted"
    taken = {a[0] for a in accepted}
    suggested = [(n, s) for s, n in general[:SUGGEST_K] if n not in taken] if status == "review" else []
    return Decision(status, accepted, suggested, [(n, s) for s, n in general[:CANDIDATE_K]], best)
