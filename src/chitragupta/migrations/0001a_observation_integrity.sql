-- Additive Phase 1A repair: do not alter the applied 0001 migration or source rows.
CREATE UNIQUE INDEX item_current_revision_identity ON items(owner_id, id, current_revision_id);
CREATE UNIQUE INDEX record_revision_identity ON import_records(owner_id, item_id, revision_id, id);
CREATE TABLE current_item_observations (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    import_record_id TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_id),
    FOREIGN KEY(owner_id, item_id, revision_id)
        REFERENCES items(owner_id, id, current_revision_id) DEFERRABLE INITIALLY DEFERRED,
    FOREIGN KEY(owner_id, item_id, revision_id, import_record_id)
        REFERENCES import_records(owner_id, item_id, revision_id, id) ON DELETE CASCADE
);

-- Operational finalization may link a staged observation, but may not rewrite input.
CREATE TRIGGER immutable_record_capture BEFORE UPDATE OF
    id, owner_id, run_id, ordinal, raw_json, normalized_json ON import_records
BEGIN
    SELECT RAISE(ABORT, 'immutable_record_capture');
END;
CREATE TRIGGER immutable_completed_record BEFORE UPDATE ON import_records
WHEN EXISTS (SELECT 1 FROM import_runs WHERE owner_id=OLD.owner_id AND id=OLD.run_id AND status='completed')
BEGIN
    SELECT RAISE(ABORT, 'immutable_completed_record');
END;
CREATE TRIGGER immutable_run_capture BEFORE UPDATE OF
    id, owner_id, collection_id, adapter, adapter_version, normalizer_version,
    file_digest, envelope_json, created_at ON import_runs
BEGIN
    SELECT RAISE(ABORT, 'immutable_run_capture');
END;
CREATE TRIGGER immutable_completed_run BEFORE UPDATE ON import_runs
WHEN OLD.status='completed'
BEGIN
    SELECT RAISE(ABORT, 'immutable_completed_run');
END;

-- SQLite REPLACE otherwise bypasses UPDATE guards via an implicit delete/insert.
-- Explicit DELETE remains available for scoped cleanup and deliberate erasure.
CREATE TRIGGER no_replace_source_revision BEFORE INSERT ON item_revisions
WHEN EXISTS (SELECT 1 FROM item_revisions WHERE id=NEW.id OR
    (owner_id=NEW.owner_id AND item_id=NEW.item_id AND schema_version=NEW.schema_version
     AND content_digest=NEW.content_digest))
BEGIN
    SELECT RAISE(ABORT, 'immutable_revision');
END;
CREATE TRIGGER no_replace_record_capture BEFORE INSERT ON import_records
WHEN EXISTS (SELECT 1 FROM import_records WHERE id=NEW.id OR
    (owner_id=NEW.owner_id AND run_id=NEW.run_id AND ordinal=NEW.ordinal))
    OR EXISTS (SELECT 1 FROM import_runs WHERE owner_id=NEW.owner_id AND id=NEW.run_id AND status='completed')
BEGIN
    SELECT RAISE(ABORT, 'immutable_record_capture');
END;
CREATE TRIGGER no_replace_run_capture BEFORE INSERT ON import_runs
WHEN EXISTS (SELECT 1 FROM import_runs WHERE id=NEW.id OR
    (owner_id=NEW.owner_id AND collection_id=NEW.collection_id AND adapter=NEW.adapter
     AND adapter_version=NEW.adapter_version AND normalizer_version=NEW.normalizer_version
     AND file_digest=NEW.file_digest))
BEGIN
    SELECT RAISE(ABORT, 'immutable_run_capture');
END;
