"""Library connections with exact reasons and durable dismissals (plan M7; lexical/topic baseline).

A connection is a pair of the owner's live items plus the specific shared evidence behind it (a shared
effective topic or the same source author, from ``retrieval.related``). Nothing here claims semantic
agreement or endorsement. A dismissal hides the pair only while its reasons stay the same: new shared
evidence shows it again; an unchanged refresh never does.
"""
from __future__ import annotations

import hashlib
import json

from .contracts import SafeError
from .learning.jobs import iso, utcnow
from .library import identifier
from . import retrieval

SCAN_ITEMS = 100
MAX_CONNECTIONS = 50


def _digest(reasons) -> str:
    return hashlib.sha256(json.dumps(sorted(reasons, key=lambda r: json.dumps(r, sort_keys=True)),
                                     sort_keys=True).encode()).hexdigest()


def _pairs(repo, owner) -> dict:
    recent = repo._batch([(
        "SELECT e.item_id FROM library_entries e WHERE e.owner_id=? AND EXISTS (SELECT 1 FROM collection_items m "
        "WHERE m.owner_id=e.owner_id AND m.item_id=e.item_id AND m.user_removed_at IS NULL) "
        "ORDER BY e.rowid DESC LIMIT ?", (owner, SCAN_ITEMS))])[0]
    pairs: dict[tuple[str, str], list] = {}
    for (item,) in recent:
        for match in retrieval.related(repo, owner, item, limit=10):
            key = tuple(sorted((item, match["item_id"])))
            pairs.setdefault(key, match["reasons"])
    return pairs


def connections(repo, owner) -> list[dict]:
    with repo.snapshot():
        pairs = _pairs(repo, owner)
        dismissed = {(r["item_a"], r["item_b"]): r["reason_digest"] for r in repo._batch([(
            "SELECT item_a, item_b, reason_digest FROM connection_dismissals WHERE owner_id=?", (owner,))])[0]}
    shown = [{"item_a": a, "item_b": b, "reasons": reasons, "reason_digest": _digest(reasons),
              "method": "shared_topic_or_author"}
             for (a, b), reasons in pairs.items() if dismissed.get((a, b)) != _digest(reasons)]
    shown.sort(key=lambda c: (-len(c["reasons"]), c["item_a"], c["item_b"]))
    return shown[:MAX_CONNECTIONS]


def dismiss(repo, owner, item_a, item_b, *, at=None) -> None:
    """Dismiss the pair's *current* reasons; refuses a pair that is not currently connected."""
    at = at or utcnow()
    a, b = sorted((identifier(item_a), identifier(item_b)))
    with repo.transaction():
        reasons = next((m["reasons"] for x, y in ((a, b), (b, a))      # either side may list the other first
                        for m in retrieval.related(repo, owner, x, limit=10) if m["item_id"] == y), None)
        if not reasons:
            raise SafeError("not_found")
        repo._batch([("INSERT INTO connection_dismissals VALUES (?,?,?,?,?) ON CONFLICT(owner_id, item_a, item_b) "
                      "DO UPDATE SET reason_digest=excluded.reason_digest, dismissed_at=excluded.dismissed_at",
                      (owner, a, b, _digest(reasons), iso(at)))])
