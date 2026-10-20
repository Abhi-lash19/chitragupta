-- Additive Phase 2 repair (D-57); accepted migrations are unchanged.
-- no_replace_source_revision (0001a) refuses an existing id or content identity but not an existing
-- rowid. With foreign keys off, INSERT OR REPLACE reusing a revision's rowid deleted that revision
-- without firing any DELETE trigger (recursive_triggers is off), silently losing source history.
-- Without an explicit rowid, NEW.rowid in a BEFORE INSERT trigger never matches an existing row,
-- so normal revisions still append.
CREATE TRIGGER no_replace_revision_rowid BEFORE INSERT ON item_revisions
WHEN EXISTS (SELECT 1 FROM item_revisions WHERE rowid=NEW.rowid)
BEGIN
    SELECT RAISE(ABORT, 'immutable_revision');
END;
