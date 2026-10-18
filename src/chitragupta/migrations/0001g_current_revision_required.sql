-- D-34: keep conservative selection while import evidence references the item.
-- The migration runner rejects existing NULL selections with such evidence;
-- neither the upgrade nor this guard guesses a revision or rewrites source rows.
-- Initial creation (NULL -> revision) and run-first erasure remain possible.
-- This guard does not depend on the writer's PRAGMA foreign_keys setting.
CREATE TRIGGER current_revision_required BEFORE UPDATE OF current_revision_id ON items
WHEN OLD.current_revision_id IS NOT NULL AND NEW.current_revision_id IS NULL
    AND EXISTS (SELECT 1 FROM import_records r
        WHERE r.owner_id = OLD.owner_id AND r.item_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'current_revision_required');
END;
