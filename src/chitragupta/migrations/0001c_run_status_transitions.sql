-- Additive Phase 1A repair (independent review P1-06); earlier migrations are unchanged.
-- Only finalization may move a run to completed: status changes follow
-- staged -> committing -> completed (or to failed), and completion requires every
-- captured record to carry its effect and every captured item to link to an
-- existing revision. This does not depend on PRAGMA foreign_keys on the writer.
CREATE TRIGGER run_status_transitions BEFORE UPDATE OF status ON import_runs
WHEN NEW.status != OLD.status AND NOT (
    (OLD.status = 'staged' AND NEW.status IN ('committing', 'failed'))
    OR (OLD.status = 'committing' AND NEW.status = 'failed')
    OR (OLD.status = 'committing' AND NEW.status = 'completed'
        AND NEW.summary_json IS NOT NULL AND NEW.completed_at IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM import_records r
            WHERE r.owner_id = NEW.owner_id AND r.run_id = NEW.id
            AND (r.effect IS NULL OR (r.normalized_json IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM item_revisions v
                WHERE v.owner_id = r.owner_id AND v.item_id = r.item_id AND v.id = r.revision_id))))))
BEGIN
    SELECT RAISE(ABORT, 'invalid_run_transition');
END;
