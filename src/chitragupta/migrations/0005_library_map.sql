-- Library map: an owner-editable category -> topic -> subtopic tree, automatic placements and resumable
-- organize jobs. Additive only: source rows, annotations, manual topics and category choices are untouched
-- (the earlier flat topics stay as "Your topics"). Placements never rewrite source data.

CREATE TABLE taxonomy_nodes (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    parent_id TEXT,
    depth INTEGER NOT NULL CHECK(depth IN (0,1,2)),       -- 0 category, 1 topic, 2 subtopic
    seed_key TEXT CHECK(seed_key IS NULL OR length(seed_key) BETWEEN 1 AND 40),
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 60),
    name_key TEXT NOT NULL CHECK(length(name_key) BETWEEN 1 AND 60),
    description TEXT NOT NULL CHECK(length(description)<=400),
    keywords_json TEXT NOT NULL CHECK(json_valid(keywords_json) AND json_type(keywords_json)='array'),
    origin TEXT NOT NULL CHECK(origin IN ('seed','user')),
    state TEXT NOT NULL CHECK(state IN ('active','archived')),
    ordinal INTEGER NOT NULL CHECK(typeof(ordinal)='integer'),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, seed_key),
    CHECK((depth=0)=(parent_id IS NULL)),
    FOREIGN KEY(owner_id, parent_id) REFERENCES taxonomy_nodes(owner_id, id)
);
-- Sibling names are unique among active nodes (an archived name can be reused).
CREATE UNIQUE INDEX taxonomy_sibling_name ON taxonomy_nodes(owner_id, coalesce(parent_id,''), name_key)
    WHERE state='active';
CREATE INDEX taxonomy_children ON taxonomy_nodes(owner_id, parent_id, state, ordinal);
CREATE TRIGGER taxonomy_parent_depth BEFORE INSERT ON taxonomy_nodes
WHEN NEW.parent_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM taxonomy_nodes p WHERE p.owner_id=NEW.owner_id
    AND p.id=NEW.parent_id AND p.depth=NEW.depth-1)
BEGIN SELECT RAISE(ABORT, 'invalid_taxonomy_parent'); END;
CREATE TRIGGER taxonomy_identity_fixed BEFORE UPDATE ON taxonomy_nodes
WHEN NEW.owner_id<>OLD.owner_id OR NEW.id<>OLD.id OR NEW.parent_id IS NOT OLD.parent_id OR NEW.depth<>OLD.depth
  OR NEW.seed_key IS NOT OLD.seed_key OR NEW.origin<>OLD.origin
BEGIN SELECT RAISE(ABORT, 'invalid_taxonomy_parent'); END;

-- One row per (item, node). origin: who decided; state: accepted (shown in the map), suggested (review inbox)
-- or rejected (the owner said no: never suggested or placed there again automatically).
CREATE TABLE item_placements (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    origin TEXT NOT NULL CHECK(origin IN ('auto','sarvam','manual')),
    state TEXT NOT NULL CHECK(state IN ('accepted','suggested','rejected')),
    score REAL CHECK(score IS NULL OR (score>=-1 AND score<=1)),
    reason TEXT NOT NULL CHECK(reason IN ('keyword_and_meaning','clear_meaning','github_link','keyword',
                                           'like_confirmed','sarvam','owner','candidate')),
    revision_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_id, node_id),
    CHECK(origin<>'manual' OR state<>'suggested'),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id),
    FOREIGN KEY(owner_id, node_id) REFERENCES taxonomy_nodes(owner_id, id)
) WITHOUT ROWID;
CREATE INDEX item_placements_node ON item_placements(owner_id, node_id, state, item_id);

-- Per item: the revision and model it was organized from and where it stands.
-- placed: at least one accepted placement; review: waiting for the owner (or Sarvam); unsorted: fits nothing.
CREATE TABLE item_organize_state (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('placed','review','unsorted')),
    decided_by TEXT NOT NULL CHECK(decided_by IN ('local','sarvam','owner')),
    model TEXT NOT NULL CHECK(length(model) BETWEEN 1 AND 80),
    best_score REAL,
    candidates_json TEXT NOT NULL CHECK(json_valid(candidates_json) AND json_type(candidates_json)='array'),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
) WITHOUT ROWID;
CREATE INDEX item_organize_status ON item_organize_state(owner_id, status, item_id);

-- Local embedding of the item's current revision (float32 little-endian), never sent anywhere.
CREATE TABLE item_vectors (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    model TEXT NOT NULL CHECK(length(model) BETWEEN 1 AND 80),
    dim INTEGER NOT NULL CHECK(dim BETWEEN 1 AND 4096),
    vector BLOB NOT NULL CHECK(length(vector)=4*dim),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
) WITHOUT ROWID;

-- Resumable background work. organize: local embeddings + rules (no provider). decide: the owner asked Sarvam
-- to decide up to item_limit review items within max_micros of the shared Learn allowance.
CREATE TABLE organize_jobs (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    kind TEXT NOT NULL CHECK(kind IN ('organize','decide')),
    trigger TEXT NOT NULL CHECK(trigger IN ('import','owner')),
    state TEXT NOT NULL CHECK(state IN ('queued','running','done','failed','cancelled')),
    total INTEGER NOT NULL DEFAULT 0 CHECK(total>=0),
    done INTEGER NOT NULL DEFAULT 0 CHECK(done>=0),
    placed INTEGER NOT NULL DEFAULT 0 CHECK(placed>=0),
    review INTEGER NOT NULL DEFAULT 0 CHECK(review>=0),
    unsorted INTEGER NOT NULL DEFAULT 0 CHECK(unsorted>=0),
    item_limit INTEGER CHECK(item_limit IS NULL OR item_limit BETWEEN 1 AND 200),
    max_micros INTEGER CHECK(max_micros IS NULL OR max_micros>=0),
    spent_micros INTEGER NOT NULL DEFAULT 0 CHECK(spent_micros>=0),
    calls INTEGER NOT NULL DEFAULT 0 CHECK(calls>=0),
    error TEXT CHECK(error IS NULL OR length(error) BETWEEN 1 AND 64),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(owner_id, id),
    CHECK((kind='decide')=(item_limit IS NOT NULL AND max_micros IS NOT NULL)),
    CHECK((state IN ('done','failed','cancelled'))=(finished_at IS NOT NULL))
);
CREATE INDEX organize_jobs_open ON organize_jobs(owner_id, state, created_at);

-- Which Learn-allowance spend rows were organize decisions (the shared ledger stays the single cap).
CREATE TABLE provider_spend_tags (
    spend_id TEXT NOT NULL PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('organize_decide')),
    job_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(spend_id) REFERENCES learn_spend(id)
) WITHOUT ROWID;
CREATE TRIGGER provider_spend_tags_no_delete BEFORE DELETE ON provider_spend_tags
BEGIN SELECT RAISE(ABORT, 'learn_spend_is_permanent'); END;
