-- D-80 knowledge quality (owner-authorized 2026-11-09). Local backend. ASCII only (checksums are platform-free).
--
-- 1. The knowledge graph is derived data: concepts found in saved sources, their mentions and item-item edges.
--    D-80 changes how concepts are recognised and how connections are judged, so the derived rows are cleared here
--    and the organizer's background pass rebuilds them (no provider call). Concept rows themselves are kept, so
--    every concept id that the owner's feedback, progress, corrections and suggestions refer to stays valid; a
--    concept no source mentions any more simply counts zero sources. Owner feedback, progress, recommendation
--    corrections, suggestions, discoveries and connection judgements are not touched.
-- 2. Cached explanations of a concept or of two connected items, written by a model only when the owner asks.
--    The fingerprint covers exactly what the model was shown (labels, revisions, excerpts); when it changes the
--    explanation is shown as outdated and a new one may be requested. Owner erasure deletes every row.

DELETE FROM graph_edges;
DELETE FROM graph_mentions;
DELETE FROM graph_sources;
UPDATE graph_concepts SET sources = 0;

CREATE TABLE knowledge_explanations (
    owner_id TEXT NOT NULL,
    target TEXT NOT NULL CHECK(target IN ('concept','pair')),
    a_id TEXT NOT NULL CHECK(length(a_id)=32),
    b_id TEXT NOT NULL CHECK(b_id = '' OR length(b_id)=32),
    fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64),
    body_json TEXT NOT NULL CHECK(json_valid(body_json) AND length(body_json) <= 16000),
    sources_json TEXT NOT NULL CHECK(json_valid(sources_json) AND length(sources_json) <= 8000),
    model TEXT NOT NULL CHECK(length(model) BETWEEN 1 AND 80),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, target, a_id, b_id),
    CHECK((target = 'concept') = (b_id = ''))
) WITHOUT ROWID;
