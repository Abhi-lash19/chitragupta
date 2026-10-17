-- Additive Phase 1A repair (final closure review); earlier migrations are unchanged.
-- 0001c-0001e guard UPDATE paths only. These guards close the INSERT, REPLACE and
-- DELETE paths for the same invariants and hold without PRAGMA foreign_keys:
-- a run can only begin staged (finalization alone completes it), an item's identity
-- cannot be re-created through REPLACE or delete-and-insert, and items/revisions that
-- evidence still references cannot be deleted. Whole-run deletion remains the
-- explicit cleanup/erasure boundary.
CREATE TRIGGER new_runs_start_staged BEFORE INSERT ON import_runs
WHEN NEW.status IS NOT 'staged' OR NEW.summary_json IS NOT NULL OR NEW.completed_at IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'invalid_new_run');
END;
CREATE TRIGGER no_replace_item BEFORE INSERT ON items
WHEN EXISTS (SELECT 1 FROM items WHERE id = NEW.id
        OR (owner_id = NEW.owner_id AND namespace = NEW.namespace AND external_id = NEW.external_id))
    OR EXISTS (SELECT 1 FROM item_revisions WHERE item_id = NEW.id)
    OR EXISTS (SELECT 1 FROM import_records WHERE item_id = NEW.id)
BEGIN
    SELECT RAISE(ABORT, 'immutable_item_identity');
END;
CREATE TRIGGER item_delete_restrict BEFORE DELETE ON items
WHEN EXISTS (SELECT 1 FROM item_revisions WHERE owner_id = OLD.owner_id AND item_id = OLD.id)
    OR EXISTS (SELECT 1 FROM import_records WHERE owner_id = OLD.owner_id AND item_id = OLD.id)
    OR EXISTS (SELECT 1 FROM current_item_observations WHERE owner_id = OLD.owner_id AND item_id = OLD.id)
    OR EXISTS (SELECT 1 FROM collection_items WHERE owner_id = OLD.owner_id AND item_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'item_in_use');
END;
CREATE TRIGGER revision_delete_restrict BEFORE DELETE ON item_revisions
WHEN EXISTS (SELECT 1 FROM items WHERE owner_id = OLD.owner_id AND id = OLD.item_id AND current_revision_id = OLD.id)
    OR EXISTS (SELECT 1 FROM import_records WHERE owner_id = OLD.owner_id AND revision_id = OLD.id)
    OR EXISTS (SELECT 1 FROM current_item_observations WHERE owner_id = OLD.owner_id AND revision_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'revision_in_use');
END;
