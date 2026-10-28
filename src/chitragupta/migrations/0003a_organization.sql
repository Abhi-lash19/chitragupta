-- Phase 3 M2: broad categories, stable topic identities and effective (manual vs suggested) labels.
-- Additive only. Source text and annotation bytes are never rewritten; effective memberships are a
-- transactional projection of manual choices (which always win, including an explicit empty set)
-- and the current card's suggestion (never a stale one).
CREATE TABLE category_definitions (
    id TEXT NOT NULL PRIMARY KEY CHECK(id IN ('technology','science','business_economics','politics_policy',
        'career_learning','other')),
    label TEXT NOT NULL,
    ordinal INTEGER NOT NULL UNIQUE
) WITHOUT ROWID;
INSERT INTO category_definitions VALUES
    ('technology','Technology',1), ('science','Science',2), ('business_economics','Business & Economics',3),
    ('politics_policy','Politics & Policy',4), ('career_learning','Career & Learning',5), ('other','Other',6);
CREATE TRIGGER category_definitions_fixed_update BEFORE UPDATE ON category_definitions
BEGIN SELECT RAISE(ABORT, 'fixed_categories'); END;
CREATE TRIGGER category_definitions_fixed_delete BEFORE DELETE ON category_definitions
BEGIN SELECT RAISE(ABORT, 'fixed_categories'); END;
CREATE TRIGGER category_definitions_fixed_insert BEFORE INSERT ON category_definitions
WHEN (SELECT count(*) FROM category_definitions) >= 6
BEGIN SELECT RAISE(ABORT, 'fixed_categories'); END;

-- Manual category authority, versioned with the item's annotation (explicit empty = set with no rows).
CREATE TABLE category_overrides (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    override_set INTEGER NOT NULL CHECK(override_set IN (0,1)),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE item_category_choices (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    category_id TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_id, category_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES category_overrides(owner_id, item_id),
    FOREIGN KEY(category_id) REFERENCES category_definitions(id)
) WITHOUT ROWID;

-- Owner-stable topic identities; renames keep old names as aliases.
CREATE TABLE topics (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    display_name TEXT NOT NULL CHECK(length(display_name) BETWEEN 1 AND 40),
    name_key TEXT NOT NULL CHECK(length(name_key) BETWEEN 1 AND 40),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    -- deleted: a user removal that later suggestions may not recreate (membership-only semantics)
    state TEXT NOT NULL CHECK(state IN ('active','deleted')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, name_key)
);
CREATE TABLE topic_aliases (
    owner_id TEXT NOT NULL,
    name_key TEXT NOT NULL CHECK(length(name_key) BETWEEN 1 AND 40),
    topic_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, name_key),
    FOREIGN KEY(owner_id, topic_id) REFERENCES topics(owner_id, id)
) WITHOUT ROWID;

-- Effective projection used by API, filters and the FTS index; rebuilt per item in the same
-- transaction as any annotation change, card publish/staleness, revision change or topic edit.
CREATE TABLE item_effective_categories (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    category_id TEXT NOT NULL,
    origin TEXT NOT NULL CHECK(origin IN ('manual','suggested')),
    PRIMARY KEY(owner_id, item_id, category_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id),
    FOREIGN KEY(category_id) REFERENCES category_definitions(id)
) WITHOUT ROWID;
CREATE INDEX item_effective_categories_filter ON item_effective_categories(owner_id, category_id, origin, item_id);
CREATE TABLE item_topic_memberships (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    topic_id TEXT NOT NULL,
    origin TEXT NOT NULL CHECK(origin IN ('manual','suggested')),
    PRIMARY KEY(owner_id, item_id, topic_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id),
    FOREIGN KEY(owner_id, topic_id) REFERENCES topics(owner_id, id)
) WITHOUT ROWID;
CREATE INDEX item_topic_memberships_topic ON item_topic_memberships(owner_id, topic_id, origin, item_id);
CREATE TABLE item_effective_intent (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    intent TEXT NOT NULL CHECK(intent IN ('learn','research','try','opportunity','reference')),
    origin TEXT NOT NULL CHECK(origin IN ('manual','suggested')),
    PRIMARY KEY(owner_id, item_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
) WITHOUT ROWID;
CREATE INDEX item_effective_intent_filter ON item_effective_intent(owner_id, intent, origin, item_id);
