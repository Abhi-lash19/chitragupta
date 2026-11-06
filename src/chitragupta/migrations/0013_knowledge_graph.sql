-- D-78 roadmap steps 2-6 (owner-authorized 2026-11-06). Additive except one constraint widening; local backend.
--
-- 1. Research: Tavily web search joins the scholarly providers. research_queries.provider and
--    research_candidates.origin carry CHECK lists, which SQLite cannot widen in place, so both tables are rebuilt
--    with the same columns and every row copied unchanged (nothing references them). A local counter enforces the
--    free-tier budget: searches stop at the cap, there is no paid fallback.
-- 2. Knowledge graph: concepts found in saved sources (posts, repositories, research extracts), each mention tied to
--    the exact text it was found in; item-item edges with their evidence; the owner's Confirm/Reject/Correct
--    feedback, which survives rebuilds and revisions; per-source processing state for incremental updates.
--    Derived rows are replaced when their source changes and deleted when it disappears; feedback is kept until
--    owner erasure.
-- 3. Learn/Ask: the graph relation that brought a context passage in (if any); citation support checks (Prism
--    judgements on whether a cited excerpt supports the sentence that cites it - model judgements, not proof).
-- 4. Discoveries: a few evidence-backed connections found when knowledge is indexed, with the owner's response.
-- 5. Learning path: concept progress set only by the owner, corrections to recommendations, and generated
--    experiment/application suggestions (model text, labelled, separate from saved content).
CREATE TABLE research_queries_v2 (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    run_id TEXT NOT NULL,
    round INTEGER NOT NULL,
    provider TEXT NOT NULL CHECK(provider IN ('openalex','arxiv','crossref','tavily')),
    query TEXT NOT NULL CHECK(length(query) BETWEEN 1 AND 300),
    outcome TEXT NOT NULL CHECK(length(outcome) BETWEEN 1 AND 40),
    results INTEGER NOT NULL CHECK(results >= 0),
    created_at TEXT NOT NULL,
    FOREIGN KEY(owner_id, run_id) REFERENCES research_investigations(owner_id, id)
);
INSERT INTO research_queries_v2 SELECT owner_id, id, run_id, round, provider, query, outcome, results, created_at
    FROM research_queries;
DROP TABLE research_queries;
ALTER TABLE research_queries_v2 RENAME TO research_queries;
CREATE TABLE research_candidates_v2 (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    run_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    url TEXT NOT NULL CHECK(length(url) BETWEEN 1 AND 2048),
    title TEXT CHECK(title IS NULL OR length(title) <= 300),
    snippet TEXT CHECK(snippet IS NULL OR length(snippet) <= 600),
    origin TEXT NOT NULL CHECK(origin IN ('saved_link','github_file','openalex','arxiv','crossref','sarvam','tavily')),
    round INTEGER NOT NULL,
    score REAL,
    primary_source REAL CHECK(primary_source IS NULL OR (primary_source >= 0 AND primary_source <= 1)),
    status TEXT NOT NULL CHECK(status IN ('found','read','failed','skipped','excluded')),
    reason TEXT CHECK(reason IS NULL OR length(reason) <= 40),
    resource_id TEXT,
    evidence_id TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, run_id, url),
    FOREIGN KEY(owner_id, run_id) REFERENCES research_investigations(owner_id, id)
);
INSERT INTO research_candidates_v2 SELECT owner_id, id, run_id, session_id, url, title, snippet, origin, round, score,
    primary_source, status, reason, resource_id, evidence_id, created_at FROM research_candidates;
DROP TABLE research_candidates;
ALTER TABLE research_candidates_v2 RENAME TO research_candidates;
CREATE TABLE web_search_usage (
    provider TEXT NOT NULL CHECK(provider IN ('tavily')),
    day TEXT NOT NULL CHECK(length(day)=10),
    requests INTEGER NOT NULL CHECK(requests >= 0),
    PRIMARY KEY(provider, day)
) WITHOUT ROWID;

CREATE TABLE graph_sources (
    owner_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('post','readme','evidence')),
    source_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    item_id TEXT,
    session_id TEXT,
    terms INTEGER NOT NULL CHECK(terms >= 0),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, kind, source_id)
) WITHOUT ROWID;
CREATE TABLE graph_concepts (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    key TEXT NOT NULL CHECK(length(key) BETWEEN 2 AND 80),
    label TEXT NOT NULL CHECK(length(label) BETWEEN 1 AND 80),
    origin TEXT NOT NULL CHECK(origin IN ('term','topic')),
    sources INTEGER NOT NULL DEFAULT 0 CHECK(sources >= 0),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, key),
    UNIQUE(owner_id, id)
);
CREATE TABLE graph_mentions (
    owner_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('post','readme','evidence')),
    source_id TEXT NOT NULL,
    item_id TEXT,
    session_id TEXT,
    revision TEXT NOT NULL,
    start INTEGER NOT NULL CHECK(start >= 0),
    "end" INTEGER NOT NULL CHECK("end" > start),
    quote TEXT NOT NULL CHECK(length(quote) BETWEEN 1 AND 400),
    weight REAL NOT NULL CHECK(weight > 0),
    PRIMARY KEY(owner_id, concept_id, kind, source_id),
    FOREIGN KEY(owner_id, concept_id) REFERENCES graph_concepts(owner_id, id)
) WITHOUT ROWID;
CREATE INDEX graph_mentions_source ON graph_mentions(owner_id, kind, source_id);
CREATE INDEX graph_mentions_item ON graph_mentions(owner_id, item_id);
CREATE TABLE graph_edges (
    owner_id TEXT NOT NULL,
    item_a TEXT NOT NULL,
    item_b TEXT NOT NULL,
    revision_a TEXT NOT NULL,
    revision_b TEXT NOT NULL,
    similarity REAL CHECK(similarity IS NULL OR (similarity >= -1 AND similarity <= 1)),
    shared_json TEXT NOT NULL CHECK(json_valid(shared_json) AND length(shared_json) <= 8000),
    score REAL NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_a, item_b),
    CHECK(item_a < item_b)
) WITHOUT ROWID;
CREATE INDEX graph_edges_b ON graph_edges(owner_id, item_b);
CREATE TABLE graph_feedback (
    owner_id TEXT NOT NULL,
    target TEXT NOT NULL CHECK(target IN ('edge','concept','mention')),
    a_id TEXT NOT NULL,
    b_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('confirmed','rejected','corrected')),
    relation TEXT CHECK(relation IS NULL OR relation IN
        ('builds_on','alternative_to','contradicts','same_idea','uses','related')),
    label TEXT CHECK(label IS NULL OR length(label) BETWEEN 1 AND 80),
    revision_a TEXT,
    revision_b TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, target, a_id, b_id),
    CHECK(action <> 'corrected' OR relation IS NOT NULL OR label IS NOT NULL)
) WITHOUT ROWID;

ALTER TABLE learn_message_context ADD COLUMN via TEXT CHECK(via IS NULL OR length(via) <= 40);
ALTER TABLE library_message_context ADD COLUMN via TEXT CHECK(via IS NULL OR length(via) <= 40);
CREATE TABLE answer_citation_checks (
    owner_id TEXT NOT NULL,
    feature TEXT NOT NULL CHECK(feature IN ('learn','ask')),
    message_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
    label TEXT NOT NULL CHECK(label GLOB 'L[1-9]*' AND length(label) <= 4),
    sentence TEXT NOT NULL CHECK(length(sentence) BETWEEN 1 AND 600),
    verdict TEXT CHECK(verdict IS NULL OR verdict IN ('supported','contradicted','insufficient')),
    confidence REAL CHECK(confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    checked_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, feature, message_id, ordinal)
) WITHOUT ROWID;

CREATE TABLE graph_discoveries (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    item_a TEXT NOT NULL,
    item_b TEXT NOT NULL,
    trigger_item TEXT NOT NULL,
    score REAL NOT NULL,
    evidence_json TEXT NOT NULL CHECK(json_valid(evidence_json) AND length(evidence_json) <= 8000),
    state TEXT NOT NULL CHECK(state IN ('new','useful','not_useful','dismissed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, item_a, item_b),
    UNIQUE(owner_id, id),
    CHECK(item_a < item_b)
);
CREATE INDEX graph_discoveries_state ON graph_discoveries(owner_id, state, created_at);

CREATE TABLE concept_progress (
    owner_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('learning','known','not_interested')),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, concept_id),
    FOREIGN KEY(owner_id, concept_id) REFERENCES graph_concepts(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE recommendation_feedback (
    owner_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('not_relevant','later')),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, concept_id),
    FOREIGN KEY(owner_id, concept_id) REFERENCES graph_concepts(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE learning_suggestions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    concept_id TEXT NOT NULL,
    body_json TEXT NOT NULL CHECK(json_valid(body_json) AND length(body_json) <= 20000),
    sources_json TEXT NOT NULL CHECK(json_valid(sources_json) AND length(sources_json) <= 4000),
    model TEXT NOT NULL CHECK(length(model) BETWEEN 1 AND 80),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    FOREIGN KEY(owner_id, concept_id) REFERENCES graph_concepts(owner_id, id)
);
CREATE INDEX learning_suggestions_concept ON learning_suggestions(owner_id, concept_id, created_at);
