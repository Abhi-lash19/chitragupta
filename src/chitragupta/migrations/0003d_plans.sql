-- Phase 3D (M7): dismissed connections, explicit brainstorms and editable action plans. Additive.
-- A dismissal hides one pair only while its reasons are unchanged (reason_digest). Brainstorm and plan
-- versions are append-only and attributed; nothing here can execute a plan step.
CREATE TABLE connection_dismissals (
    owner_id TEXT NOT NULL,
    item_a TEXT NOT NULL,
    item_b TEXT NOT NULL,
    reason_digest TEXT NOT NULL CHECK(length(reason_digest) = 64),
    dismissed_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_a, item_b),
    CHECK(item_a < item_b)
) WITHOUT ROWID;
CREATE TABLE brainstorms (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    question TEXT NOT NULL CHECK(length(question) BETWEEN 1 AND 500),
    item_ids_json TEXT NOT NULL,
    client_operation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, client_operation_id)
);
CREATE TABLE brainstorm_versions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    brainstorm_id TEXT NOT NULL,
    number INTEGER NOT NULL CHECK(typeof(number)='integer' AND number>=1),
    author TEXT NOT NULL CHECK(author IN ('user','model')),
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    body_json TEXT NOT NULL CHECK(length(body_json) <= 40000),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, brainstorm_id, number),
    FOREIGN KEY(owner_id, brainstorm_id) REFERENCES brainstorms(owner_id, id)
);
CREATE TABLE action_plans (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    state TEXT NOT NULL CHECK(state IN ('active','paused','abandoned')),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=0),   -- 0 only inside creation
    brainstorm_id TEXT,
    client_operation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, client_operation_id)
);
CREATE TABLE plan_versions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    plan_id TEXT NOT NULL,
    number INTEGER NOT NULL CHECK(typeof(number)='integer' AND number>=1),
    author TEXT NOT NULL CHECK(author IN ('user','model')),
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    body_json TEXT NOT NULL CHECK(length(body_json) <= 60000),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, plan_id, number),
    FOREIGN KEY(owner_id, plan_id) REFERENCES action_plans(owner_id, id)
);
CREATE TRIGGER brainstorm_versions_immutable BEFORE UPDATE ON brainstorm_versions
BEGIN SELECT RAISE(ABORT, 'immutable_version'); END;
CREATE TRIGGER plan_versions_immutable BEFORE UPDATE ON plan_versions
BEGIN SELECT RAISE(ABORT, 'immutable_version'); END;
