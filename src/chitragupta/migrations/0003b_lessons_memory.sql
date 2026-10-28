-- Phase 3 M3-M4: selected-source lessons, resumable tutor history and automatic non-sensitive memory.
-- Additive only. Content versions are append-only; progress/control rows change by CAS; deletes
-- happen only through controlled application operations (clear/delete/erasure).

-- Non-bookmark model work shares the routine budget/reservation semantics (I6, I7).
CREATE TABLE workflow_runs (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('lesson','tutor','memory')),
    lesson_id TEXT,
    message_id TEXT,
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
    -- exactly the parent references each kind needs: no zero/multiple incompatible parents
    CHECK((kind='lesson' AND lesson_id IS NOT NULL AND message_id IS NULL)
       OR (kind='tutor' AND lesson_id IS NOT NULL AND message_id IS NOT NULL)
       OR (kind='memory' AND lesson_id IS NOT NULL)),
    CHECK((state='leased')=(lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)),
    FOREIGN KEY(owner_id, policy_id) REFERENCES analysis_policies(owner_id, id),
    FOREIGN KEY(owner_id, lesson_id) REFERENCES lessons(owner_id, id)
);
CREATE INDEX workflow_runs_due ON workflow_runs(owner_id, state, next_attempt_at, id);
CREATE TABLE workflow_attempts (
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
    FOREIGN KEY(owner_id, run_id) REFERENCES workflow_runs(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE workflow_budget_links (
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('day','batch','session')),
    budget_account TEXT NOT NULL,
    period_key TEXT NOT NULL,
    amount_micros INTEGER NOT NULL CHECK(typeof(amount_micros)='integer' AND amount_micros>=0),
    state TEXT NOT NULL CHECK(state IN ('held','settled','released')),
    PRIMARY KEY(owner_id, run_id, ordinal, kind),
    FOREIGN KEY(owner_id, run_id, ordinal) REFERENCES workflow_attempts(owner_id, run_id, ordinal),
    FOREIGN KEY(budget_account, kind, period_key) REFERENCES learning_budgets(budget_account, kind, period_key)
) WITHOUT ROWID;

-- Lessons: explicit selected sources, append-only versions/sections, CAS progress.
CREATE TABLE lessons (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 120),
    objective TEXT NOT NULL CHECK(length(objective) BETWEEN 1 AND 300),
    depth TEXT NOT NULL CHECK(depth IN ('intro','standard','deep')),
    current_version_id TEXT,
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id)
);
CREATE TABLE lesson_sources (
    owner_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 8),
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    PRIMARY KEY(owner_id, lesson_id, ordinal),
    UNIQUE(owner_id, lesson_id, item_id),
    FOREIGN KEY(owner_id, lesson_id) REFERENCES lessons(owner_id, id),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id)
) WITHOUT ROWID;
CREATE TABLE lesson_versions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    lesson_id TEXT NOT NULL,
    number INTEGER NOT NULL CHECK(typeof(number)='integer' AND number>=1),
    parent_version_id TEXT,
    author TEXT NOT NULL CHECK(author IN ('generated','user')),
    run_id TEXT,
    source_digest TEXT NOT NULL CHECK(length(source_digest)=64),
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, lesson_id, number),
    CHECK((author='generated')=(run_id IS NOT NULL)),
    FOREIGN KEY(owner_id, lesson_id) REFERENCES lessons(owner_id, id),
    FOREIGN KEY(owner_id, run_id) REFERENCES workflow_runs(owner_id, id)
);
CREATE TABLE lesson_sections (
    owner_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 12),
    kind TEXT NOT NULL CHECK(kind IN ('overview','explanation','example','analogy','exercise','summary')),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 120),
    body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 4000),
    label TEXT NOT NULL CHECK(label IN ('source_supported','explanatory','user_interpretation')),
    PRIMARY KEY(owner_id, version_id, ordinal),
    FOREIGN KEY(owner_id, version_id) REFERENCES lesson_versions(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE section_citations (
    owner_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    section_ordinal INTEGER NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 6),
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    start_cp INTEGER NOT NULL CHECK(typeof(start_cp)='integer' AND start_cp>=0),
    end_cp INTEGER NOT NULL CHECK(typeof(end_cp)='integer' AND end_cp>start_cp),
    quote_digest TEXT NOT NULL CHECK(length(quote_digest)=64),
    PRIMARY KEY(owner_id, version_id, section_ordinal, ordinal),
    FOREIGN KEY(owner_id, version_id, section_ordinal) REFERENCES lesson_sections(owner_id, version_id, ordinal),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id)
) WITHOUT ROWID;
CREATE TABLE lesson_progress (
    owner_id TEXT NOT NULL,
    lesson_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    section_ordinal INTEGER NOT NULL CHECK(section_ordinal BETWEEN 1 AND 12),
    state TEXT NOT NULL CHECK(state IN ('opened','in_progress','completed')),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    updated_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, lesson_id, version_id, section_ordinal),
    FOREIGN KEY(owner_id, version_id, section_ordinal) REFERENCES lesson_sections(owner_id, version_id, ordinal),
    FOREIGN KEY(owner_id, lesson_id) REFERENCES lessons(owner_id, id)
) WITHOUT ROWID;

-- Tutor history: one logical response per turn key; edits supersede, never rewrite cited history.
CREATE TABLE tutor_messages (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    lesson_id TEXT NOT NULL,
    turn_key TEXT NOT NULL CHECK(length(turn_key) BETWEEN 8 AND 64),
    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
    action TEXT NOT NULL CHECK(action IN ('ask','explain_simply','show_example','go_deeper','practice','answer')),
    text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 4000),
    state TEXT NOT NULL CHECK(state IN ('current','superseded')),
    replaces_id TEXT,
    reply_to_id TEXT,
    run_id TEXT,
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, lesson_id, turn_key, role, replaces_id),
    FOREIGN KEY(owner_id, lesson_id) REFERENCES lessons(owner_id, id)
);
CREATE INDEX tutor_messages_lesson ON tutor_messages(owner_id, lesson_id, created_at, id);
CREATE TABLE context_summaries (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    lesson_id TEXT NOT NULL,
    through_message_id TEXT NOT NULL,
    text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 4000),
    state TEXT NOT NULL CHECK(state IN ('valid','invalid')),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    FOREIGN KEY(owner_id, lesson_id) REFERENCES lessons(owner_id, id)
);
CREATE TABLE summary_support (
    owner_id TEXT NOT NULL,
    summary_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    PRIMARY KEY(owner_id, summary_id, message_id),
    FOREIGN KEY(owner_id, summary_id) REFERENCES context_summaries(owner_id, id),
    FOREIGN KEY(owner_id, message_id) REFERENCES tutor_messages(owner_id, id)
) WITHOUT ROWID;

-- Minimal bounded learning activity (the only input to automatic memory inference).
CREATE TABLE learning_activities (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    lesson_id TEXT NOT NULL,
    message_id TEXT,
    kind TEXT NOT NULL CHECK(kind IN ('tutor_request','section_completed','lesson_started')),
    signal TEXT NOT NULL CHECK(length(signal) BETWEEN 1 AND 64),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    FOREIGN KEY(owner_id, lesson_id) REFERENCES lessons(owner_id, id)
);
CREATE INDEX learning_activities_recent ON learning_activities(owner_id, created_at, id);

-- Memory: independent controls, attributed support, corrections and suppression digests.
CREATE TABLE memory_settings (
    owner_id TEXT NOT NULL PRIMARY KEY,
    extraction INTEGER NOT NULL CHECK(extraction IN (0,1)),
    storage INTEGER NOT NULL CHECK(storage IN (0,1)),
    use_in_context INTEGER NOT NULL CHECK(use_in_context IN (0,1)),
    disclosure INTEGER NOT NULL CHECK(disclosure IN (0,1)),
    generation INTEGER NOT NULL CHECK(typeof(generation)='integer' AND generation>=0),
    -- watermark: activity at or before the last clear is never mined again
    cleared_at TEXT,
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    updated_at TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE memory_entries (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    memory_key TEXT NOT NULL CHECK(length(memory_key) BETWEEN 1 AND 80),
    kind TEXT NOT NULL CHECK(kind IN ('interest','preference','recurring_goal')),
    state TEXT NOT NULL CHECK(state IN ('inferred','confirmed','disabled')),
    text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 200),
    origin TEXT NOT NULL CHECK(origin IN ('inferred','user')),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    last_supported_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, memory_key)
);
CREATE TABLE memory_support (
    owner_id TEXT NOT NULL,
    entry_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    PRIMARY KEY(owner_id, entry_id, activity_id),
    FOREIGN KEY(owner_id, entry_id) REFERENCES memory_entries(owner_id, id),
    FOREIGN KEY(owner_id, activity_id) REFERENCES learning_activities(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE memory_suppressions (
    owner_id TEXT NOT NULL,
    key_digest TEXT NOT NULL CHECK(length(key_digest)=64),
    evidence_digest TEXT NOT NULL CHECK(length(evidence_digest)=64),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, key_digest, evidence_digest)
) WITHOUT ROWID;

-- Guards: append-only content and controlled deletes (erasure capability or a clear operation).
CREATE TRIGGER lesson_versions_immutable BEFORE UPDATE ON lesson_versions
BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER lesson_sections_immutable BEFORE UPDATE ON lesson_sections
BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER section_citations_immutable BEFORE UPDATE ON section_citations
BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER lesson_sources_immutable BEFORE UPDATE ON lesson_sources
BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER lesson_versions_no_replace BEFORE INSERT ON lesson_versions
WHEN EXISTS (SELECT 1 FROM lesson_versions WHERE id=NEW.id OR rowid=NEW.rowid
             OR (owner_id=NEW.owner_id AND lesson_id=NEW.lesson_id AND number=NEW.number))
BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER lesson_sections_no_replace BEFORE INSERT ON lesson_sections
WHEN EXISTS (SELECT 1 FROM lesson_sections WHERE owner_id=NEW.owner_id AND version_id=NEW.version_id
             AND ordinal=NEW.ordinal)
BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER tutor_messages_text_immutable BEFORE UPDATE ON tutor_messages
WHEN NEW.text IS NOT OLD.text OR NEW.role IS NOT OLD.role OR NEW.turn_key IS NOT OLD.turn_key
  OR NEW.lesson_id IS NOT OLD.lesson_id OR NEW.created_at IS NOT OLD.created_at
  OR NOT (OLD.state='current' OR NEW.state='superseded')
BEGIN SELECT RAISE(ABORT, 'immutable_message'); END;
CREATE TRIGGER tutor_messages_no_replace BEFORE INSERT ON tutor_messages
WHEN EXISTS (SELECT 1 FROM tutor_messages WHERE id=NEW.id OR rowid=NEW.rowid)
BEGIN SELECT RAISE(ABORT, 'immutable_message'); END;
CREATE TRIGGER workflow_attempts_final BEFORE UPDATE ON workflow_attempts
WHEN OLD.state IN ('settled','released') OR NEW.reserved_micros IS NOT OLD.reserved_micros
  OR NEW.fence IS NOT OLD.fence OR NEW.session_id IS NOT OLD.session_id
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER workflow_attempts_no_replace BEFORE INSERT ON workflow_attempts
WHEN EXISTS (SELECT 1 FROM workflow_attempts WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id AND ordinal=NEW.ordinal)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER workflow_runs_identity BEFORE UPDATE ON workflow_runs
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id OR NEW.kind IS NOT OLD.kind
  OR NEW.lesson_id IS NOT OLD.lesson_id OR NEW.message_id IS NOT OLD.message_id
  OR NEW.config_hash IS NOT OLD.config_hash OR NEW.policy_id IS NOT OLD.policy_id
  OR NEW.client_operation_id IS NOT OLD.client_operation_id OR NEW.request_digest IS NOT OLD.request_digest
  OR NEW.deletion_generation IS NOT OLD.deletion_generation OR NEW.memory_generation IS NOT OLD.memory_generation
  OR NEW.fence < OLD.fence
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER workflow_runs_no_replace BEFORE INSERT ON workflow_runs
WHEN EXISTS (SELECT 1 FROM workflow_runs WHERE id=NEW.id OR rowid=NEW.rowid)
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER workflow_attempts_delete BEFORE DELETE ON workflow_attempts
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER workflow_budget_links_delete BEFORE DELETE ON workflow_budget_links
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER lesson_versions_delete BEFORE DELETE ON lesson_versions
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER lesson_sections_delete BEFORE DELETE ON lesson_sections
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
CREATE TRIGGER section_citations_delete BEFORE DELETE ON section_citations
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_lesson'); END;
