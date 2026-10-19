-- Local Phase 2 extension. Earlier migration files and source rows stay unchanged.
CREATE TABLE item_annotations (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    user_title TEXT CHECK(user_title IS NULL OR length(user_title) BETWEEN 1 AND 120),
    intent_override_set INTEGER NOT NULL CHECK(intent_override_set IN (0,1)),
    intent TEXT CHECK(intent IS NULL OR intent IN ('learn','research','try','opportunity','reference')),
    topics_override_set INTEGER NOT NULL CHECK(topics_override_set IN (0,1)),
    topics_json TEXT NOT NULL,
    workflow_state TEXT NOT NULL CHECK(workflow_state IN ('inbox','in_progress','archived')),
    note TEXT NOT NULL CHECK(length(note)<=4000),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id,item_id),
    CHECK(intent_override_set=1 OR intent IS NULL),
    CHECK(topics_override_set=1 OR topics_json='[]'),
    FOREIGN KEY(owner_id,item_id) REFERENCES items(owner_id,id)
);
CREATE TRIGGER annotation_owner_insert BEFORE INSERT ON item_annotations
WHEN NOT EXISTS(SELECT 1 FROM items WHERE owner_id=NEW.owner_id AND id=NEW.item_id)
BEGIN SELECT RAISE(ABORT,'invalid_annotation_owner'); END;
CREATE TRIGGER annotation_owner_update BEFORE UPDATE ON item_annotations
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.item_id IS NOT OLD.item_id
BEGIN SELECT RAISE(ABORT,'invalid_annotation_owner'); END;

CREATE TABLE revision_selections (
    id TEXT NOT NULL PRIMARY KEY,
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    previous_revision_id TEXT NOT NULL,
    selected_revision_id TEXT NOT NULL,
    selected_at TEXT NOT NULL,
    FOREIGN KEY(owner_id,item_id,previous_revision_id) REFERENCES item_revisions(owner_id,item_id,id),
    FOREIGN KEY(owner_id,item_id,selected_revision_id) REFERENCES item_revisions(owner_id,item_id,id)
);
CREATE INDEX selections_item ON revision_selections(owner_id,item_id);
CREATE TRIGGER immutable_revision_selection BEFORE UPDATE ON revision_selections
BEGIN SELECT RAISE(ABORT,'immutable_revision_selection'); END;
-- Connection-local authorization is armed only by explicit owner-wide erasure.
-- Ordinary SQL connections have no such function and fail closed on DELETE.
CREATE TRIGGER selection_delete_guard BEFORE DELETE ON revision_selections
WHEN chitragupta_erasure_authorized(OLD.owner_id) IS NOT 1
BEGIN SELECT RAISE(ABORT,'immutable_revision_selection'); END;
-- REPLACE deletes without DELETE triggers unless recursive_triggers is on, so an
-- explicit existing rowid is refused as well as an existing id.
CREATE TRIGGER selection_insert_guard BEFORE INSERT ON revision_selections
WHEN EXISTS(SELECT 1 FROM revision_selections WHERE id=NEW.id OR rowid=NEW.rowid)
 OR NOT EXISTS(SELECT 1 FROM item_revisions WHERE owner_id=NEW.owner_id AND item_id=NEW.item_id AND id=NEW.previous_revision_id)
 OR NOT EXISTS(SELECT 1 FROM items WHERE owner_id=NEW.owner_id AND id=NEW.item_id AND current_revision_id=NEW.selected_revision_id)
 OR NOT EXISTS(SELECT 1 FROM item_revisions WHERE owner_id=NEW.owner_id AND item_id=NEW.item_id AND id=NEW.selected_revision_id)
BEGIN SELECT RAISE(ABORT,'invalid_revision_selection'); END;

CREATE TABLE library_entries (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    fts_rowid INTEGER NOT NULL UNIQUE,
    published_at TEXT,
    body_state TEXT NOT NULL CHECK(body_state IN ('text_present','metadata_only')),
    conflict_count INTEGER NOT NULL CHECK(conflict_count>=0),
    PRIMARY KEY(owner_id,item_id),
    FOREIGN KEY(owner_id,item_id,revision_id) REFERENCES item_revisions(owner_id,item_id,id)
);
CREATE INDEX library_published ON library_entries(owner_id,published_at,item_id);
CREATE INDEX library_body_state ON library_entries(owner_id,body_state);
CREATE INDEX collection_first_seen ON collection_items(owner_id,collection_id,first_seen_at,item_id);
CREATE VIRTUAL TABLE items_fts USING fts5(owner_id UNINDEXED,item_id UNINDEXED,revision_id UNINDEXED,
                                       body,author_label,user_title,topics);
