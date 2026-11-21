"""Immediate, attributed original extracts. No model, network, writes or generated facts."""
from ..contracts import SafeError
from . import index
from .chunker import chunk


def source(repo, owner, item_id):
    refs = index.current_sources(repo, owner)
    ref = refs.get(("post", item_id)) or refs.get(("readme", item_id))
    if ref is None:
        raise SafeError("not_found")
    if ref.kind == "readme":
        from ..github import store as github
        revision = github.revision_row(repo, owner, ref.revision)
        if revision is None or revision["item_id"] != item_id:
            raise SafeError("not_found")
        # Evidence offsets refer to the immutable saved Markdown itself, never the
        # cleaned index representation or concatenated repository metadata.
        text = revision["readme_text"] if revision["readme_state"] == "present" else ""
        return index.SourceText(ref, item_id, (text or "")[:index.MAX_SOURCE_CHARS])
    return index.read_texts(repo, owner, [ref])[0]


def read(repo, owner, item_id):
    saved = source(repo, owner, item_id)
    passages = chunk(saved.text)
    chosen = passages[:1]
    usage = next((p for p in passages[1:] if any(t in (p.heading or "").lower()
                  for t in ("usage", "example", "quickstart", "getting started"))), None)
    if usage is not None:
        chosen.append(usage)
    spans = [{"start": p.start, "end": min(p.end, p.start + 1200),
              "quote": saved.text[p.start:min(p.end, p.start + 1200)], "heading": p.heading} for p in chosen]
    return {"item_id": item_id, "revision": saved.ref.revision, "kind": saved.ref.kind,
            "state": "extract" if spans else "limited_context", "spans": spans,
            "attribution": "The README says" if saved.ref.kind == "readme" else "The saved post says",
            "limitation": "Source claims only; repository implementation has not been inspected."
            if saved.ref.kind == "readme" else "Source claims only; no independent verification."}
