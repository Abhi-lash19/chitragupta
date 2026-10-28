-- Phase 3 M1: budgeted durable routine learning and evidence-aware knowledge cards.
-- Additive only; earlier migrations and source evidence are untouched. Derived rows bind the
-- exact owner-scoped input revision. Content versions are append-only; only controlled state
-- transitions update rows; deletes require the connection-local erasure capability.
CREATE TABLE owner_learning_state (
    owner_id TEXT NOT NULL PRIMARY KEY CHECK(length(owner_id) BETWEEN 1 AND 128),
    budget_account TEXT NOT NULL UNIQUE CHECK(length(budget_account)=32),
    deletion_generation INTEGER NOT NULL CHECK(typeof(deletion_generation)='integer' AND deletion_generation>=0),
    fence INTEGER NOT NULL CHECK(typeof(fence)='integer' AND fence>=0),
    updated_at TEXT NOT NULL
);
CREATE TABLE analysis_policies (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    state TEXT NOT NULL CHECK(state IN ('active','superseded','revoked')),
    provider TEXT NOT NULL CHECK(provider IN ('fake','openrouter','groq','sarvam')),
    fake INTEGER NOT NULL CHECK(fake IN (0,1) AND (fake=1)=(provider='fake')),
    config_hash TEXT NOT NULL CHECK(length(config_hash)=64),
    disclose_source INTEGER NOT NULL CHECK(disclose_source IN (0,1)),
    persist_cards INTEGER NOT NULL CHECK(persist_cards IN (0,1)),
    persist_categories INTEGER NOT NULL CHECK(persist_categories IN (0,1)),
    currency TEXT NOT NULL CHECK(length(currency)=3),
    price_in_mtok_micros INTEGER NOT NULL CHECK(typeof(price_in_mtok_micros)='integer' AND price_in_mtok_micros>=0),
    price_out_mtok_micros INTEGER NOT NULL CHECK(typeof(price_out_mtok_micros)='integer' AND price_out_mtok_micros>=0),
    margin_percent INTEGER NOT NULL CHECK(typeof(margin_percent)='integer' AND margin_percent BETWEEN 0 AND 100),
    max_input_tokens INTEGER NOT NULL CHECK(typeof(max_input_tokens)='integer' AND max_input_tokens BETWEEN 1 AND 32000),
    max_output_tokens INTEGER NOT NULL CHECK(typeof(max_output_tokens)='integer' AND max_output_tokens BETWEEN 1 AND 8000),
    day_cap_micros INTEGER NOT NULL CHECK(typeof(day_cap_micros)='integer' AND day_cap_micros>=0),
    batch_cap_micros INTEGER NOT NULL CHECK(typeof(batch_cap_micros)='integer' AND batch_cap_micros>=0),
    session_cap_micros INTEGER NOT NULL CHECK(typeof(session_cap_micros)='integer' AND session_cap_micros>=0),
    day_request_cap INTEGER NOT NULL CHECK(typeof(day_request_cap)='integer' AND day_request_cap BETWEEN 1 AND 100000),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, version)
);
CREATE UNIQUE INDEX analysis_policy_active ON analysis_policies(owner_id) WHERE state='active';
CREATE TABLE learning_budgets (
    budget_account TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('day','batch','session')),
    period_key TEXT NOT NULL CHECK(length(period_key) BETWEEN 1 AND 64),
    currency TEXT NOT NULL CHECK(length(currency)=3),
    cap_micros INTEGER NOT NULL CHECK(typeof(cap_micros)='integer' AND cap_micros>=0),
    reserved_micros INTEGER NOT NULL CHECK(typeof(reserved_micros)='integer' AND reserved_micros>=0),
    spent_micros INTEGER NOT NULL CHECK(typeof(spent_micros)='integer' AND spent_micros>=0),
    cap_requests INTEGER NOT NULL CHECK(typeof(cap_requests)='integer' AND cap_requests>=0),
    used_requests INTEGER NOT NULL CHECK(typeof(used_requests)='integer' AND used_requests>=0),
    PRIMARY KEY(budget_account, kind, period_key),
    CHECK(reserved_micros + spent_micros <= cap_micros),
    CHECK(used_requests <= cap_requests)
) WITHOUT ROWID;
CREATE TABLE learning_batches (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    policy_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('active','paused','cancelled','completed')),
    target_count INTEGER NOT NULL CHECK(typeof(target_count)='integer' AND target_count BETWEEN 0 AND 100000),
    client_operation_id TEXT CHECK(client_operation_id IS NULL OR length(client_operation_id) BETWEEN 8 AND 64),
    request_digest TEXT NOT NULL CHECK(length(request_digest)=64),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, client_operation_id),
    FOREIGN KEY(owner_id, policy_id) REFERENCES analysis_policies(owner_id, id)
);
CREATE TABLE learning_batch_items (
    owner_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    PRIMARY KEY(owner_id, batch_id, item_id),
    FOREIGN KEY(owner_id, batch_id) REFERENCES learning_batches(owner_id, id),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id)
) WITHOUT ROWID;
CREATE TABLE analysis_runs (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    task TEXT NOT NULL CHECK(task='card'),
    config_hash TEXT NOT NULL CHECK(length(config_hash)=64),
    generation INTEGER NOT NULL CHECK(typeof(generation)='integer' AND generation>=0),
    policy_id TEXT NOT NULL,
    batch_id TEXT,
    state TEXT NOT NULL CHECK(state IN ('queued','approval_paused','budget_paused','leased','retry_wait','uncertain',
        'failed','completed','completed_limited','cancelled','superseded')),
    reason TEXT CHECK(reason IS NULL OR length(reason) BETWEEN 1 AND 64),
    attempts INTEGER NOT NULL CHECK(typeof(attempts)='integer' AND attempts BETWEEN 0 AND 3),
    next_attempt_at TEXT NOT NULL,
    lease_owner TEXT,
    lease_expires_at TEXT,
    fence INTEGER NOT NULL CHECK(typeof(fence)='integer' AND fence>=0),
    deletion_generation INTEGER NOT NULL CHECK(typeof(deletion_generation)='integer' AND deletion_generation>=0),
    client_operation_id TEXT CHECK(client_operation_id IS NULL OR length(client_operation_id) BETWEEN 8 AND 64),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, item_id, revision_id, task, config_hash, generation),
    UNIQUE(owner_id, client_operation_id),
    CHECK((state='leased')=(lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id),
    FOREIGN KEY(owner_id, policy_id) REFERENCES analysis_policies(owner_id, id),
    FOREIGN KEY(owner_id, batch_id) REFERENCES learning_batches(owner_id, id)
);
CREATE INDEX analysis_runs_due ON analysis_runs(owner_id, state, next_attempt_at, id);
CREATE INDEX analysis_runs_item ON analysis_runs(owner_id, item_id, revision_id);
CREATE INDEX analysis_runs_batch ON analysis_runs(owner_id, batch_id, state);
CREATE TABLE analysis_attempts (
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
    FOREIGN KEY(owner_id, run_id) REFERENCES analysis_runs(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE budget_reservations (
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('day','batch','session')),
    budget_account TEXT NOT NULL,
    period_key TEXT NOT NULL,
    amount_micros INTEGER NOT NULL CHECK(typeof(amount_micros)='integer' AND amount_micros>=0),
    state TEXT NOT NULL CHECK(state IN ('held','settled','released')),
    PRIMARY KEY(owner_id, run_id, ordinal, kind),
    FOREIGN KEY(owner_id, run_id, ordinal) REFERENCES analysis_attempts(owner_id, run_id, ordinal),
    FOREIGN KEY(budget_account, kind, period_key) REFERENCES learning_budgets(budget_account, kind, period_key)
) WITHOUT ROWID;
CREATE INDEX budget_reservations_held ON budget_reservations(budget_account, state);
CREATE TABLE classification_suggestions (
    owner_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    intent TEXT CHECK(intent IS NULL OR intent IN ('learn','research','try','opportunity','reference')),
    topics_json TEXT NOT NULL CHECK(json_valid(topics_json) AND json_type(topics_json)='array'),
    categories_json TEXT NOT NULL CHECK(json_valid(categories_json) AND json_type(categories_json)='array'),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, run_id),
    FOREIGN KEY(owner_id, run_id) REFERENCES analysis_runs(owner_id, id),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id)
) WITHOUT ROWID;
CREATE INDEX classification_item ON classification_suggestions(owner_id, item_id);
CREATE TABLE knowledge_cards (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    contract_version INTEGER NOT NULL CHECK(contract_version=1),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 120),
    blocks_json TEXT NOT NULL CHECK(json_valid(blocks_json) AND json_type(blocks_json)='array'),
    limitations_json TEXT NOT NULL CHECK(json_valid(limitations_json) AND json_type(limitations_json)='array'),
    abstained INTEGER NOT NULL CHECK(abstained IN (0,1)),
    outcome TEXT NOT NULL CHECK(outcome IN ('full','limited')),
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    state TEXT NOT NULL CHECK(state IN ('current','stale','superseded')),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, run_id),
    FOREIGN KEY(owner_id, run_id) REFERENCES analysis_runs(owner_id, id),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id)
);
CREATE UNIQUE INDEX knowledge_card_current ON knowledge_cards(owner_id, item_id) WHERE state='current';
CREATE TABLE card_claims (
    owner_id TEXT NOT NULL,
    card_id TEXT NOT NULL,
    claim_id TEXT NOT NULL CHECK(claim_id IN ('c1','c2','c3','c4')),
    label TEXT NOT NULL CHECK(label IN ('source_report','inference','recommendation','unknown')),
    text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 300),
    PRIMARY KEY(owner_id, card_id, claim_id),
    FOREIGN KEY(owner_id, card_id) REFERENCES knowledge_cards(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE claim_citations (
    owner_id TEXT NOT NULL,
    card_id TEXT NOT NULL,
    claim_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 3),
    item_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    start_cp INTEGER NOT NULL CHECK(typeof(start_cp)='integer' AND start_cp>=0),
    end_cp INTEGER NOT NULL CHECK(typeof(end_cp)='integer' AND end_cp>start_cp),
    quote_digest TEXT NOT NULL CHECK(length(quote_digest)=64),
    PRIMARY KEY(owner_id, card_id, claim_id, ordinal),
    FOREIGN KEY(owner_id, card_id, claim_id) REFERENCES card_claims(owner_id, card_id, claim_id),
    FOREIGN KEY(owner_id, item_id, revision_id) REFERENCES item_revisions(owner_id, item_id, id)
) WITHOUT ROWID;

-- Guards. Append-only content: no update, no REPLACE of an existing key or rowid.
CREATE TRIGGER card_claims_immutable BEFORE UPDATE ON card_claims
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER claim_citations_immutable BEFORE UPDATE ON claim_citations
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER classification_immutable BEFORE UPDATE ON classification_suggestions
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER card_claims_no_replace BEFORE INSERT ON card_claims
WHEN EXISTS (SELECT 1 FROM card_claims WHERE owner_id=NEW.owner_id AND card_id=NEW.card_id AND claim_id=NEW.claim_id)
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER claim_citations_no_replace BEFORE INSERT ON claim_citations
WHEN EXISTS (SELECT 1 FROM claim_citations WHERE owner_id=NEW.owner_id AND card_id=NEW.card_id
             AND claim_id=NEW.claim_id AND ordinal=NEW.ordinal)
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER classification_no_replace BEFORE INSERT ON classification_suggestions
WHEN EXISTS (SELECT 1 FROM classification_suggestions WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id)
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER knowledge_cards_no_replace BEFORE INSERT ON knowledge_cards
WHEN EXISTS (SELECT 1 FROM knowledge_cards WHERE id=NEW.id OR rowid=NEW.rowid
             OR (owner_id=NEW.owner_id AND run_id=NEW.run_id))
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
-- A card may only move current -> stale/superseded or stale -> superseded; content never changes.
CREATE TRIGGER knowledge_cards_state_only BEFORE UPDATE ON knowledge_cards
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id OR NEW.item_id IS NOT OLD.item_id
  OR NEW.revision_id IS NOT OLD.revision_id OR NEW.run_id IS NOT OLD.run_id
  OR NEW.contract_version IS NOT OLD.contract_version OR NEW.title IS NOT OLD.title
  OR NEW.blocks_json IS NOT OLD.blocks_json OR NEW.limitations_json IS NOT OLD.limitations_json
  OR NEW.abstained IS NOT OLD.abstained OR NEW.outcome IS NOT OLD.outcome OR NEW.fake IS NOT OLD.fake
  OR NEW.created_at IS NOT OLD.created_at
  OR NOT ((OLD.state='current' AND NEW.state IN ('current','stale','superseded'))
          OR (OLD.state='stale' AND NEW.state IN ('stale','superseded'))
          OR (OLD.state='superseded' AND NEW.state='superseded'))
BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
-- Settled accounting is final; a run's identity never changes.
CREATE TRIGGER analysis_attempts_final BEFORE UPDATE ON analysis_attempts
WHEN OLD.state IN ('settled','released') OR NEW.reserved_micros IS NOT OLD.reserved_micros
  OR NEW.fence IS NOT OLD.fence OR NEW.session_id IS NOT OLD.session_id
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER analysis_attempts_no_replace BEFORE INSERT ON analysis_attempts
WHEN EXISTS (SELECT 1 FROM analysis_attempts WHERE owner_id=NEW.owner_id AND run_id=NEW.run_id AND ordinal=NEW.ordinal)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER analysis_runs_identity BEFORE UPDATE ON analysis_runs
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id OR NEW.item_id IS NOT OLD.item_id
  OR NEW.revision_id IS NOT OLD.revision_id OR NEW.task IS NOT OLD.task OR NEW.config_hash IS NOT OLD.config_hash
  OR NEW.generation IS NOT OLD.generation OR NEW.policy_id IS NOT OLD.policy_id
  OR NEW.batch_id IS NOT OLD.batch_id OR NEW.deletion_generation IS NOT OLD.deletion_generation
  OR NEW.fence < OLD.fence
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER analysis_runs_no_replace BEFORE INSERT ON analysis_runs
WHEN EXISTS (SELECT 1 FROM analysis_runs WHERE id=NEW.id OR rowid=NEW.rowid)
BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
CREATE TRIGGER learning_budgets_no_delete BEFORE DELETE ON learning_budgets
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER learning_budgets_no_replace BEFORE INSERT ON learning_budgets
WHEN EXISTS (SELECT 1 FROM learning_budgets WHERE budget_account=NEW.budget_account AND kind=NEW.kind
             AND period_key=NEW.period_key)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER owner_learning_state_monotonic BEFORE UPDATE ON owner_learning_state
WHEN NEW.budget_account IS NOT OLD.budget_account OR NEW.deletion_generation < OLD.deletion_generation
  OR NEW.fence < OLD.fence OR NEW.owner_id IS NOT OLD.owner_id
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER owner_learning_state_no_delete BEFORE DELETE ON owner_learning_state
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER owner_learning_state_no_replace BEFORE INSERT ON owner_learning_state
WHEN EXISTS (SELECT 1 FROM owner_learning_state WHERE owner_id=NEW.owner_id OR budget_account=NEW.budget_account)
BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
-- Derived content and work leave only through the owner's erasure (or not at all).
CREATE TRIGGER knowledge_cards_delete BEFORE DELETE ON knowledge_cards
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER card_claims_delete BEFORE DELETE ON card_claims
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER claim_citations_delete BEFORE DELETE ON claim_citations
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER classification_delete BEFORE DELETE ON classification_suggestions
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_card'); END;
CREATE TRIGGER analysis_attempts_delete BEFORE DELETE ON analysis_attempts
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER budget_reservations_delete BEFORE DELETE ON budget_reservations
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_accounting'); END;
CREATE TRIGGER analysis_runs_delete BEFORE DELETE ON analysis_runs
WHEN NOT chitragupta_erasure_authorized(OLD.owner_id) BEGIN SELECT RAISE(ABORT, 'immutable_run_identity'); END;
