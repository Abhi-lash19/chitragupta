"""Citation support checks for Learn and Ask answers (D-78 step 4).

When an answer that was given saved context completes, each sentence that cites a label ("… [L2].") is paired with
the excerpt that label stood for, and one Prism request asks whether the excerpt supports the sentence (at most
``MAX_CHECKS`` sentences; the same supported / contradicted / insufficient options Research uses). The verdicts are
model judgements shown next to the answer, never "verified". A failed check simply records nothing: it never
blocks or changes the answer. Labels the answer cites that were never listed are already counted separately.
"""
from __future__ import annotations

import re

from ..ai import prism
from ..storage import now

MAX_CHECKS = 8
SENTENCE_CHARS = 600
_LABEL = re.compile(r"\[(L\d{1,3})\]")
_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def cited(content: str, labels: set[str]) -> list[tuple[str, str]]:
    """(label, sentence without its markers) for each sentence citing a listed label, in order, deduplicated."""
    out, seen = [], set()
    for sentence in _SPLIT.split(content or ""):
        found = [m for m in _LABEL.findall(sentence) if m in labels]
        if not found:
            continue
        text = " ".join(_LABEL.sub("", sentence).split()).strip(" -*#>")
        text = re.sub(r"\s+([.,;:!?])", r"\1", text)
        if len(text) < 20:
            continue
        for label in dict.fromkeys(found):
            if (label, text) not in seen:
                seen.add((label, text))
                out.append((label, text[:SENTENCE_CHARS]))
    return out[:MAX_CHECKS]


def check(txn, prism_factory, owner, feature: str, message_id: str, content: str, contexts: list, *,
          hold=None, release=None) -> list[dict] | None:
    """Run and store the check for one completed answer. ``contexts``: the knowledge.context.Context list it was
    given. Returns the stored rows, [] when nothing is cited, None when the check could not run."""
    excerpts = {c.label: c.excerpt for c in contexts}
    pairs = cited(content, set(excerpts))
    if not pairs:
        return []
    try:
        answers = prism.call(txn, prism_factory, owner, state={"task": "does each quoted passage support its sentence"},
                             questions=prism.claim_questions([(s, excerpts[label]) for label, s in pairs]),
                             feature=feature, step="cite_check", hold=hold, release=release)
    except Exception:
        return None
    judged = prism.choices(answers, len(pairs), "k", prism.CLAIM_OPTIONS)
    at = now()
    rows = [{"label": label, "sentence": sentence, "verdict": verdict,
             "confidence": None if verdict is None else round(min(max(confidence, 0.0), 1.0), 4)}
            for (label, sentence), (verdict, confidence) in zip(pairs, judged)]

    def save(repo):
        repo._batch([("DELETE FROM answer_citation_checks WHERE owner_id=? AND feature=? AND message_id=?",
                      (owner, feature, message_id))] +
                    [("INSERT INTO answer_citation_checks VALUES (?,?,?,?,?,?,?,?,?)",
                      (owner, feature, message_id, n, r["label"], r["sentence"], r["verdict"], r["confidence"], at))
                     for n, r in enumerate(rows)])
    try:
        txn(save)
    except Exception:
        return None
    return rows


def checks(repo, owner, feature: str, message_id: str) -> dict:
    """The stored check for one answer (owner-scoped) and a summary."""
    rows = [{"label": r["label"], "sentence": r["sentence"], "verdict": r["verdict"], "confidence": r["confidence"]}
            for r in repo._batch([("SELECT * FROM answer_citation_checks WHERE owner_id=? AND feature=? AND message_id=? "
                                   "ORDER BY ordinal", (owner, feature, message_id))])[0]]
    summary = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("supported", "contradicted", "insufficient")}
    return {"message_id": message_id, "feature": feature, "checks": rows, "summary": summary}


def forget(repo, owner, feature: str, message_ids) -> None:
    ids = list(message_ids)
    for start in range(0, len(ids), 200):
        part = ids[start:start + 200]
        marks = ",".join("?" * len(part))
        repo._batch([(f"DELETE FROM answer_citation_checks WHERE owner_id=? AND feature=? AND message_id IN ({marks})",
                      (owner, feature, *part))])
