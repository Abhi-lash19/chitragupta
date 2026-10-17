-- Additive Phase 1A repair (current-selection integrity); earlier migrations are unchanged.
-- Composite foreign keys bind current selection to its owner and item, but only on
-- connections that enable PRAGMA foreign_keys. These guards hold without it: an item
-- keeps its identity, its current revision must be one of its own revisions, and the
-- selected observation must be that owner's record of the item's current revision.
-- Choosing another revision of the same item stays possible (Phase 2 user selection).
CREATE TRIGGER immutable_item_identity BEFORE UPDATE OF owner_id, id, namespace, external_id ON items
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id
    OR NEW.namespace IS NOT OLD.namespace OR NEW.external_id IS NOT OLD.external_id
BEGIN
    SELECT RAISE(ABORT, 'immutable_item_identity');
END;
CREATE TRIGGER current_revision_binding_insert BEFORE INSERT ON items
WHEN NEW.current_revision_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM item_revisions v
    WHERE v.owner_id = NEW.owner_id AND v.item_id = NEW.id AND v.id = NEW.current_revision_id)
BEGIN
    SELECT RAISE(ABORT, 'invalid_current_revision');
END;
CREATE TRIGGER current_revision_binding_update BEFORE UPDATE OF current_revision_id ON items
WHEN NEW.current_revision_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM item_revisions v
    WHERE v.owner_id = NEW.owner_id AND v.item_id = NEW.id AND v.id = NEW.current_revision_id)
BEGIN
    SELECT RAISE(ABORT, 'invalid_current_revision');
END;
CREATE TRIGGER current_observation_binding_insert BEFORE INSERT ON current_item_observations
WHEN NOT EXISTS (
    SELECT 1 FROM items i JOIN import_records r ON r.owner_id = i.owner_id AND r.item_id = i.id
    WHERE i.owner_id = NEW.owner_id AND i.id = NEW.item_id AND i.current_revision_id = NEW.revision_id
    AND r.id = NEW.import_record_id AND r.revision_id = NEW.revision_id)
BEGIN
    SELECT RAISE(ABORT, 'invalid_current_observation');
END;
CREATE TRIGGER current_observation_binding_update BEFORE UPDATE ON current_item_observations
WHEN NOT EXISTS (
    SELECT 1 FROM items i JOIN import_records r ON r.owner_id = i.owner_id AND r.item_id = i.id
    WHERE i.owner_id = NEW.owner_id AND i.id = NEW.item_id AND i.current_revision_id = NEW.revision_id
    AND r.id = NEW.import_record_id AND r.revision_id = NEW.revision_id)
BEGIN
    SELECT RAISE(ABORT, 'invalid_current_observation');
END;
