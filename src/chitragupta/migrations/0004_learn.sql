-- Learn: one conversation per saved post, real provider answers and a finite spend ledger.
-- Additive only. Messages record exactly what happened (complete, streaming, failed, interrupted);
-- only a complete answer is ever presented or reused as context. The spend ledger is non-content
-- and survives clearing a conversation or erasing the library, so a cap can never be reset by deletion.

CREATE TABLE learn_conversations (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    item_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, item_id),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
);

CREATE TABLE learn_messages (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    conversation_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(typeof(ordinal)='integer' AND ordinal>=1),
    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
    content TEXT NOT NULL CHECK(length(content)<=40000),
    state TEXT NOT NULL CHECK(state IN ('complete','streaming','failed','interrupted')),
    reason TEXT CHECK(reason IS NULL OR length(reason) BETWEEN 1 AND 64),
    reply_to TEXT,
    -- The exact source revision the answer was given from (provenance; the post may change later).
    revision_id TEXT,
    provider TEXT,
    model TEXT,
    spend_id TEXT,
    input_tokens INTEGER CHECK(input_tokens IS NULL OR (typeof(input_tokens)='integer' AND input_tokens>=0)),
    output_tokens INTEGER CHECK(output_tokens IS NULL OR (typeof(output_tokens)='integer' AND output_tokens>=0)),
    reasoning_tokens INTEGER CHECK(reasoning_tokens IS NULL OR (typeof(reasoning_tokens)='integer' AND reasoning_tokens>=0)),
    cost_micros INTEGER CHECK(cost_micros IS NULL OR (typeof(cost_micros)='integer' AND cost_micros>=0)),
    usage_source TEXT CHECK(usage_source IS NULL OR usage_source IN ('reported','worst_case','not_sent')),
    unverified_quotes INTEGER CHECK(unverified_quotes IS NULL OR unverified_quotes>=0),
    created_at TEXT NOT NULL,
    completed_at TEXT,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, conversation_id, ordinal),
    -- A question is stored only once it is accepted; an answer always names its question and source revision.
    CHECK((role='user' AND state='complete' AND reply_to IS NULL AND provider IS NULL AND spend_id IS NULL)
       OR (role='assistant' AND reply_to IS NOT NULL AND revision_id IS NOT NULL AND provider IS NOT NULL
           AND model IS NOT NULL AND spend_id IS NOT NULL)),
    CHECK((state='streaming')=(completed_at IS NULL)),
    CHECK(state<>'complete' OR role='user' OR length(content)>0),
    FOREIGN KEY(owner_id, conversation_id) REFERENCES learn_conversations(owner_id, id)
);
CREATE INDEX learn_messages_streaming ON learn_messages(owner_id, state);

-- Every provider request: reserved (worst case) before dispatch, settled once the outcome is known.
-- An unknown outcome settles at the worst case. Not linked to messages so deletion never refunds a cap.
CREATE TABLE learn_spend (
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    owner_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('reserved','settled')),
    reserved_micros INTEGER NOT NULL CHECK(typeof(reserved_micros)='integer' AND reserved_micros>=0),
    spent_micros INTEGER CHECK(spent_micros IS NULL OR (typeof(spent_micros)='integer' AND spent_micros>=0)),
    input_tokens INTEGER CHECK(input_tokens IS NULL OR input_tokens>=0),
    output_tokens INTEGER CHECK(output_tokens IS NULL OR output_tokens>=0),
    usage_source TEXT CHECK(usage_source IS NULL OR usage_source IN ('reported','worst_case','not_sent')),
    created_at TEXT NOT NULL,
    settled_at TEXT,
    CHECK((state='settled')=(spent_micros IS NOT NULL AND settled_at IS NOT NULL AND usage_source IS NOT NULL))
);
-- Spend is append-and-settle only: a settled charge can never be edited or removed.
CREATE TRIGGER learn_spend_no_delete BEFORE DELETE ON learn_spend
BEGIN SELECT RAISE(ABORT, 'learn_spend_is_permanent'); END;
CREATE TRIGGER learn_spend_settle_once BEFORE UPDATE ON learn_spend
WHEN OLD.state='settled' OR NEW.state<>'settled' OR NEW.id<>OLD.id OR NEW.reserved_micros<>OLD.reserved_micros
  OR NEW.owner_id<>OLD.owner_id OR NEW.created_at<>OLD.created_at
BEGIN SELECT RAISE(ABORT, 'learn_spend_is_permanent'); END;
