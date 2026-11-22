CREATE TABLE save_briefs (
    owner_id TEXT NOT NULL, item_id TEXT NOT NULL, revision TEXT NOT NULL, version TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('running','ready','unavailable')), body_json TEXT,
    PRIMARY KEY(owner_id,item_id,revision,version)
);
