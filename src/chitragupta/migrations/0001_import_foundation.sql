CREATE TABLE collections (
    id TEXT NOT NULL PRIMARY KEY,
    owner_id TEXT NOT NULL CHECK(length(owner_id) BETWEEN 1 AND 128),
    namespace TEXT NOT NULL,
    collection_key TEXT NOT NULL,
    source_account_key TEXT,
    label TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, namespace, collection_key)
);
CREATE TABLE items (
    id TEXT NOT NULL PRIMARY KEY,
    owner_id TEXT NOT NULL,
    namespace TEXT NOT NULL,
    external_id TEXT NOT NULL CHECK(typeof(external_id) = 'text' AND length(external_id) > 0),
    current_revision_id TEXT,
    first_seen_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, namespace, external_id),
    FOREIGN KEY(owner_id, id, current_revision_id) REFERENCES item_revisions(owner_id, item_id, id)
);
CREATE TABLE item_revisions (
    id TEXT NOT NULL PRIMARY KEY,
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    content_digest TEXT NOT NULL,
    original_text TEXT NOT NULL,
    content_json TEXT NOT NULL,
    quality_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, item_id, id),
    UNIQUE(owner_id, item_id, schema_version, content_digest),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
);
CREATE TRIGGER immutable_revision BEFORE UPDATE ON item_revisions
BEGIN
    SELECT RAISE(ABORT, 'immutable_revision');
END;
CREATE TABLE import_runs (
    id TEXT NOT NULL PRIMARY KEY,
    owner_id TEXT NOT NULL,
    collection_id TEXT NOT NULL,
    adapter TEXT NOT NULL,
    adapter_version TEXT NOT NULL,
    normalizer_version TEXT NOT NULL,
    file_digest TEXT NOT NULL,
    envelope_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('staged', 'committing', 'completed', 'failed')),
    summary_json TEXT,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, collection_id, adapter, adapter_version, normalizer_version, file_digest),
    FOREIGN KEY(owner_id, collection_id) REFERENCES collections(owner_id, id)
);
CREATE TABLE import_records (
    id TEXT NOT NULL PRIMARY KEY,
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(typeof(ordinal) = 'integer' AND ordinal >= 0),
    item_id TEXT,
    revision_id TEXT,
    raw_json TEXT NOT NULL,
    normalized_json TEXT,
    outcome TEXT NOT NULL CHECK(outcome IN ('accepted', 'partial', 'quarantined', 'duplicate', 'conflict')),
    effect TEXT CHECK(effect IN ('inserted', 'promoted', 'unchanged', 'duplicate', 'conflict', 'quarantined')),
    issues_json TEXT NOT NULL,
    CHECK ((item_id IS NULL AND revision_id IS NULL) OR (item_id IS NOT NULL AND revision_id IS NOT NULL)),
    UNIQUE(owner_id, run_id, ordinal),
    FOREIGN KEY(owner_id, run_id) REFERENCES import_runs(owner_id, id) ON DELETE CASCADE,
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id)
);
CREATE TABLE collection_items (
    owner_id TEXT NOT NULL,
    collection_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    user_removed_at TEXT,
    PRIMARY KEY(owner_id, collection_id, item_id),
    FOREIGN KEY(owner_id, collection_id) REFERENCES collections(owner_id, id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
);
CREATE INDEX import_records_item ON import_records(owner_id, item_id);
CREATE INDEX import_runs_status ON import_runs(owner_id, status, created_at);
CREATE INDEX item_revisions_item ON item_revisions(owner_id, item_id, created_at);
