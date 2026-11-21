-- D-82: additive source references. Raw evidence is unchanged.
CREATE TABLE knowledge_generations (
    owner_id TEXT NOT NULL, id TEXT NOT NULL, fingerprint TEXT NOT NULL,
    config_json TEXT NOT NULL, topics_json TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, id)
);
CREATE TABLE knowledge_publication (
    owner_id TEXT PRIMARY KEY, generation_id TEXT NOT NULL,
    FOREIGN KEY(owner_id, generation_id) REFERENCES knowledge_generations(owner_id, id)
);
CREATE TABLE knowledge_relations (
    owner_id TEXT NOT NULL, item_a TEXT NOT NULL, item_b TEXT NOT NULL,
    revision_a TEXT NOT NULL, revision_b TEXT NOT NULL, body_json TEXT NOT NULL,
    model TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_a, item_b)
);
CREATE TABLE knowledge_relation_jobs (
    owner_id TEXT NOT NULL, item_a TEXT NOT NULL, item_b TEXT NOT NULL,
    revision_a TEXT NOT NULL, revision_b TEXT NOT NULL, version TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('running','complete','failed')),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id,item_a,item_b,revision_a,revision_b,version)
);
CREATE TABLE research_source_refs (
    owner_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 0 AND 7),
    item_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    PRIMARY KEY(owner_id, session_id, ordinal),
    UNIQUE(owner_id, session_id, item_id),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id) ON DELETE CASCADE
);
