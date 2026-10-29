-- Phase 3C/3D model-assisted drafting (M6 research drafts, M7 brainstorms and plans). Additive.
-- The committed workflow_runs kind CHECK covers lesson/tutor/memory only, so these runs get their own
-- tables with the *same* columns, guards and budget protocol as workflow_runs/_attempts/_budget_links;
-- the shared engine in learning/workflows.py serves both table sets. A run references one parent
-- (research session, brainstorm or plan) and only ever proposes a new attributed version.
CREATE TABLE assist_runs (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('research_draft','brainstorm','plan')),
    parent_id TEXT NOT NULL CHECK(length(parent_id)=32),
    config_hash TEXT NOT NULL CHECK(length(config_hash)=64),
    policy_id TEXT NOT NULL,
    client_operation_id TEXT NOT NULL CHECK(length(client_operation_id) BETWEEN 8 AND 64),
    request_digest TEXT NOT NULL CHECK(length(request_digest)=64),
    state TEXT NOT NULL CHECK(state IN ('queued','approval_paused','budget_paused','leased','retry_wait','uncertain',
        'failed','completed','cancelled','superseded')),
    reason TEXT CHECK(reason IS NULL OR length(reason) BETWEEN 1 AND 64),
    attempts INTEGER NOT NULL CHECK(typeof(attempts)='integer' AND attempts BETWEEN 0 AND 3),
    next_attempt_at TEXT NOT NULL,
    lease_owner TEXT,
    lease_expires_at TEXT,
    fence INTEGER NOT NULL CHECK(typeof(fence)='integer' AND fence>=0),
    deletion_generation INTEGER NOT NULL CHECK(typeof(deletion_generation)='integer' AND deletion_generation>=0),
    memory_generation INTEGER NOT NULL CHECK(typeof(memory_generation)='integer' AND memory_generation>=0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, client_operation_id),
    CHECK((state='leased')=(lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)),
    FOREIGN KEY(owner_id, policy_id) REFERENCES analysis_policies(owner_id, id)
);
CREATE INDEX assist_runs_due ON assist_runs(owner_id, state, next_attempt_at, id);
CREATE INDEX assist_runs_parent ON assist_runs(owner_id, kind, parent_id, created_at);
CREATE TABLE assist_attempts (
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(typeof(ordinal)='integer' AND ordinal BETWEEN 1 AND 3),
    fence INTEGER NOT NULL CHECK(typeof(fence)='integer' AND fence>=1),
    session_id TEXT NOT NULL CHECK(length(session_id)=32),
    state TEXT NOT NULL CHECK(state IN ('dispatched','settled','released','uncertain')),
    outcome TEXT CHECK(outcome IS NULL OR length(outcome) BETWEEN 1 AND 32),
    reason TEXT CHECK(reason IS NULL OR length(reason) BETWEEN 1 AND 64),
    reserved_micros INTEGER NOT NULL CHECK(typeof(reserved_micros)='integer' AND reserved_micros>=0),
    spent_micros INTEGER CHECK(spent_micros IS NULL OR (typeof(spent_micros)='integer' AND spent_micros>=0)),
    input_tokens INTEGER CHECK(input_tokens IS NULL OR input_tokens>=0),
    output_tokens INTEGER CHECK(output_tokens IS NULL OR output_tokens>=0),
    dispatched_at TEXT NOT NULL,
    settled_at TEXT,
    PRIMARY KEY(owner_id, run_id, ordinal),
    FOREIGN KEY(owner_id, run_id) REFERENCES assist_runs(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE assist_budget_links (
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('day','batch','session')),
    budget_account TEXT NOT NULL,
    period_key TEXT NOT NULL,
    amount_micros INTEGER NOT NULL CHECK(typeof(amount_micros)='integer' AND amount_micros>=0),
    state TEXT NOT NULL CHECK(state IN ('held','settled','released')),
    PRIMARY KEY(owner_id, run_id, ordinal, kind),
    FOREIGN KEY(owner_id, run_id, ordinal) REFERENCES assist_attempts(owner_id, run_id, ordinal),
    FOREIGN KEY(budget_account, kind, period_key) REFERENCES learning_budgets(budget_account, kind, period_key)
) WITHOUT ROWID;
-- Proposed outputs, never adopted automatically: the user adopts one explicitly (a new attributed version).
CREATE TABLE assist_proposals (
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('research_draft','brainstorm','plan')),
    parent_id TEXT NOT NULL,
    body_json TEXT NOT NULL CHECK(length(body_json) <= 60000),
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    state TEXT NOT NULL CHECK(state IN ('proposed','adopted','dismissed')),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, run_id),
    FOREIGN KEY(owner_id, run_id) REFERENCES assist_runs(owner_id, id)
);
CREATE TRIGGER assist_attempts_final BEFORE UPDATE ON assist_attempts
WHEN OLD.state IN ('settled','released') OR NEW.reserved_micros IS NOT OLD.reserved_micros
  OR NEW.fence IS NOT OLD.fence OR NEW.session_id IS NOT OLD.session_id
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER assist_attempts_no_replace BEFORE INSERT ON assist_attempts
WHEN EXISTS (SELECT 1 FROM assist_attempts WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id AND ordinal=NEW.ordinal)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER assist_runs_identity BEFORE UPDATE ON assist_runs
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id OR NEW.kind IS NOT OLD.kind
  OR NEW.parent_id IS NOT OLD.parent_id OR NEW.config_hash IS NOT OLD.config_hash OR NEW.policy_id IS NOT OLD.policy_id
  OR NEW.client_operation_id IS NOT OLD.client_operation_id OR NEW.request_digest IS NOT OLD.request_digest
  OR NEW.deletion_generation IS NOT OLD.deletion_generation OR NEW.memory_generation IS NOT OLD.memory_generation
  OR NEW.fence < OLD.fence
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER assist_runs_no_replace BEFORE INSERT ON assist_runs
WHEN EXISTS (SELECT 1 FROM assist_runs WHERE id=NEW.id OR rowid=NEW.rowid
             OR (owner_id=NEW.owner_id AND client_operation_id=NEW.client_operation_id))
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER assist_attempts_delete BEFORE DELETE ON assist_attempts
WHEN chitragupta_erasure_authorized(OLD.owner_id) IS NOT 1 BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER assist_budget_links_delete BEFORE DELETE ON assist_budget_links
WHEN chitragupta_erasure_authorized(OLD.owner_id) IS NOT 1 BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER assist_budget_links_close_once BEFORE UPDATE ON assist_budget_links
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.run_id IS NOT OLD.run_id OR NEW.ordinal IS NOT OLD.ordinal
  OR NEW.kind IS NOT OLD.kind OR NEW.budget_account IS NOT OLD.budget_account
  OR NEW.period_key IS NOT OLD.period_key OR NEW.amount_micros IS NOT OLD.amount_micros
  OR NOT (OLD.state='held' AND NEW.state IN ('held','settled','released'))
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER assist_budget_links_no_replace BEFORE INSERT ON assist_budget_links
WHEN EXISTS (SELECT 1 FROM assist_budget_links WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id
             AND ordinal=NEW.ordinal AND kind=NEW.kind)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
