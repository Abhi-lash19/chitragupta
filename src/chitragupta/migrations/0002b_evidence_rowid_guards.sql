-- Additive Phase 2 repair (M6 F2); accepted migrations are unchanged. Same shape as 0002a.
-- The 0001a/0001b/0001f REPLACE guards refuse an existing id or natural key but not an existing rowid.
-- INSERT OR REPLACE reusing a rowid deletes that row without firing any DELETE trigger
-- (recursive_triggers is off): a sealed record or seal even with foreign keys on, an item or a
-- completed run with them off. Without an explicit rowid, NEW.rowid in a BEFORE INSERT trigger never
-- matches an existing row, so normal captures still append. Whole-run DELETE stays the erasure path.
CREATE TRIGGER no_replace_record_rowid BEFORE INSERT ON import_records
WHEN EXISTS (SELECT 1 FROM import_records WHERE rowid=NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'immutable_record_capture');
END;
CREATE TRIGGER no_replace_seal_rowid BEFORE INSERT ON import_capture_seals
WHEN EXISTS (SELECT 1 FROM import_capture_seals WHERE rowid=NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'invalid_capture_seal');
END;
CREATE TRIGGER no_replace_item_rowid BEFORE INSERT ON items
WHEN EXISTS (SELECT 1 FROM items WHERE rowid=NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'immutable_item_identity');
END;
CREATE TRIGGER no_replace_run_rowid BEFORE INSERT ON import_runs
WHEN EXISTS (SELECT 1 FROM import_runs WHERE rowid=NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'immutable_run_capture');
END;
