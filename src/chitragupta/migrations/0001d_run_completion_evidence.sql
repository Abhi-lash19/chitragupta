-- Additive Phase 1A repair (independent re-review P1-06); earlier migrations are unchanged.
-- 0001c only requires each completed record to name some existing revision, so a
-- second connection could link a staged run to stale revisions and complete it.
-- Completion now also requires every record carrying a normalized item to link to
-- its own identity and to a revision with its schema version and the same content
-- apart from link origin, which is exactly what the content digest covers.
CREATE TRIGGER run_completion_evidence BEFORE UPDATE OF status ON import_runs
WHEN NEW.status = 'completed' AND NEW.status != OLD.status AND EXISTS (
    SELECT 1 FROM import_records r
    WHERE r.owner_id = NEW.owner_id AND r.run_id = NEW.id AND r.normalized_json IS NOT NULL
    AND NOT EXISTS (
        SELECT 1 FROM items i JOIN item_revisions v
            ON v.owner_id = i.owner_id AND v.item_id = i.id AND v.id = r.revision_id
        WHERE i.owner_id = r.owner_id AND i.id = r.item_id
        AND i.namespace = json_extract(r.normalized_json, '$.namespace')
        AND i.external_id = json_extract(r.normalized_json, '$.external_id')
        AND v.schema_version = json_extract(r.normalized_json, '$.schema_version')
        AND json_remove(v.content_json, '$.links')
            = json_remove(json_extract(r.normalized_json, '$.content'), '$.links')
        AND json_array_length(v.content_json, '$.links')
            = json_array_length(r.normalized_json, '$.content.links')
        AND NOT EXISTS (
            SELECT 1 FROM json_each(r.normalized_json, '$.content.links') link
            WHERE json_remove(link.value, '$.origin')
                IS NOT json_remove(json_extract(v.content_json, '$.links[' || link.key || ']'), '$.origin'))))
BEGIN
    SELECT RAISE(ABORT, 'invalid_run_completion');
END;
