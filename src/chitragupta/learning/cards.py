"""Evidence-aware card validation and atomic publication (plan M1 card contract; I2, I3, I5).

The model returns code-point spans and the exact quoted text. The trusted
application resolves every span against the one owner-scoped input revision and
stores only the binding plus a digest of the quote. A repeated quote is accepted
only at the exact cited occurrence. Nothing here can mark a claim verified.
"""
from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from .contracts import CardOutput, ContractError


def resolve(card: CardOutput, *, text: str | None, body_state: str, truncated: bool) -> list[tuple]:
    """Return ``(claim_id, ordinal, start, end, quote_digest)`` for every citation, or raise ContractError."""
    limitations = set(card.card.limitations)
    if body_state != "text_present" or not text:
        if not card.card.abstained or "metadata_only" not in limitations:
            raise ContractError("limitation_missing")
        if any(c.citations for c in card.card.claims):
            raise ContractError("citation_without_source")
        return []
    if "metadata_only" in limitations:
        raise ContractError("limitation_mismatch")
    if truncated and "truncated_source" not in limitations:
        raise ContractError("limitation_missing")
    resolved = []
    for claim in card.card.claims:
        for ordinal, citation in enumerate(claim.citations, 1):
            if citation.end > len(text) or text[citation.start:citation.end] != citation.quote:
                raise ContractError("citation_mismatch")
            digest = hashlib.sha256(citation.quote.encode("utf-8")).hexdigest()
            resolved.append((claim.id, ordinal, citation.start, citation.end, digest))
    return resolved


def outcome(card: CardOutput) -> str:
    """``limited`` for abstention (including every metadata-only source), else ``full``."""
    return "limited" if card.card.abstained else "full"


def publish_steps(*, owner, run, card: CardOutput, resolved, fake: bool, persist_categories: bool, at: str):
    """SQL steps that supersede the item's current card and append the new one, in one transaction."""
    card_id = uuid4().hex
    item, revision = run["item_id"], run["revision_id"]
    blocks = [b.model_dump() for b in card.card.blocks]
    steps = [
        ("UPDATE knowledge_cards SET state='superseded' WHERE owner_id=? AND item_id=? AND state IN ('current','stale')",
         (owner, item)),
        ("INSERT INTO knowledge_cards VALUES (?,?,?,?,?,1,?,?,?,?,?,?,'current',?)",
         (owner, card_id, item, revision, run["id"], card.card.title, json.dumps(blocks, ensure_ascii=False),
          json.dumps(list(card.card.limitations)), int(card.card.abstained), outcome(card), int(fake), at)),
    ]
    for claim in card.card.claims:
        steps.append(("INSERT INTO card_claims VALUES (?,?,?,?,?)", (owner, card_id, claim.id, claim.label, claim.text)))
    for claim_id, ordinal, start, end, digest in resolved:
        steps.append(("INSERT INTO claim_citations VALUES (?,?,?,?,?,?,?,?,?)",
                      (owner, card_id, claim_id, ordinal, item, revision, start, end, digest)))
    if persist_categories:
        c = card.categorization
        steps.append(("INSERT INTO classification_suggestions VALUES (?,?,?,?,?,?,?,?)",
                      (owner, run["id"], item, revision, c.intent, json.dumps(list(c.topics), ensure_ascii=False),
                       json.dumps(list(c.categories)), at)))
    return card_id, steps


def read_cards(repo, owner, item_id, *, card_id=None):
    """Cards for one item, newest first, with claims and citation spans (text is re-read from the revision)."""
    where, params = ("owner_id=? AND item_id=?", [owner, item_id])
    if card_id is not None:
        where += " AND id=?"
        params.append(card_id)
    cards = repo._batch([(f"SELECT * FROM knowledge_cards WHERE {where} ORDER BY created_at DESC, id LIMIT 20",
                          tuple(params))])[0]
    if not cards:
        return []
    ids = [c["id"] for c in cards]
    marks = ",".join("?" * len(ids))
    claims, citations = repo._batch([
        (f"SELECT * FROM card_claims WHERE owner_id=? AND card_id IN ({marks}) ORDER BY card_id, claim_id",
         (owner, *ids)),
        (f"SELECT * FROM claim_citations WHERE owner_id=? AND card_id IN ({marks}) ORDER BY card_id, claim_id, ordinal",
         (owner, *ids))])
    result = []
    for c in cards:
        own_claims = []
        for claim in (x for x in claims if x["card_id"] == c["id"]):
            spans = [dict(revision_id=s["revision_id"], start=s["start_cp"], end=s["end_cp"],
                          quote_digest=s["quote_digest"])
                     for s in citations if s["card_id"] == c["id"] and s["claim_id"] == claim["claim_id"]]
            own_claims.append(dict(id=claim["claim_id"], label=claim["label"], text=claim["text"], citations=spans))
        result.append(dict(id=c["id"], item_id=c["item_id"], revision_id=c["revision_id"], run_id=c["run_id"],
                           title=c["title"], blocks=json.loads(c["blocks_json"]),
                           limitations=json.loads(c["limitations_json"]), abstained=bool(c["abstained"]),
                           outcome=c["outcome"], fake=bool(c["fake"]), state=c["state"], created_at=c["created_at"],
                           claims=own_claims))
    return result
