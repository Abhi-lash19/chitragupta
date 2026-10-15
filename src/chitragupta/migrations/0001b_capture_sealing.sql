-- A seal fixes the capture's full set, separately from finalization results.
-- Captured fields remain immutable even during committing (0001a guards).
-- Explicit run DELETE removes its seals/records by FK cascade. The parent is
-- already absent during those cascades, so scoped cleanup/erasure can proceed.
CREATE TABLE import_capture_seals (
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    record_count INTEGER NOT NULL CHECK(typeof(record_count) = 'integer' AND record_count >= 0),
    PRIMARY KEY(owner_id, run_id),
    FOREIGN KEY(owner_id, run_id) REFERENCES import_runs(owner_id, id) ON DELETE CASCADE
);
CREATE TRIGGER validate_capture_seal BEFORE INSERT ON import_capture_seals
WHEN EXISTS (SELECT 1 FROM import_capture_seals WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id)
    OR NEW.record_count != (SELECT count(*) FROM import_records WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id)
    OR (NEW.record_count > 0 AND (
        (SELECT min(ordinal) FROM import_records WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id) != 0
        OR (SELECT max(ordinal) FROM import_records WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id) != NEW.record_count-1))
BEGIN
    SELECT RAISE(ABORT, 'invalid_capture_seal');
END;
CREATE TRIGGER immutable_capture_seal BEFORE UPDATE ON import_capture_seals
BEGIN
    SELECT RAISE(ABORT, 'immutable_capture_seal');
END;
CREATE TRIGGER no_unseal_capture BEFORE DELETE ON import_capture_seals
WHEN EXISTS (SELECT 1 FROM import_runs WHERE owner_id=OLD.owner_id AND id=OLD.run_id)
BEGIN
    SELECT RAISE(ABORT, 'immutable_capture_seal');
END;
CREATE TRIGGER no_append_sealed_capture BEFORE INSERT ON import_records
WHEN EXISTS (SELECT 1 FROM import_capture_seals WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id)
BEGIN
    SELECT RAISE(ABORT, 'sealed_capture');
END;
CREATE TRIGGER no_delete_sealed_record BEFORE DELETE ON import_records
WHEN EXISTS (SELECT 1 FROM import_capture_seals s JOIN import_runs r
    ON r.owner_id=s.owner_id AND r.id=s.run_id WHERE s.owner_id=OLD.owner_id AND s.run_id=OLD.run_id)
BEGIN
    SELECT RAISE(ABORT, 'sealed_capture');
END;
CREATE TRIGGER sealed_record_results BEFORE UPDATE ON import_records
WHEN EXISTS (SELECT 1 FROM import_capture_seals s JOIN import_runs r
    ON r.owner_id=s.owner_id AND r.id=s.run_id
    WHERE s.owner_id=OLD.owner_id AND s.run_id=OLD.run_id AND r.status!='committing')
BEGIN
    SELECT RAISE(ABORT, 'sealed_capture');
END;
