-- Ask My Library and meaning-based connections (Learn/Research/Ask plan S5). Additive; local backend only.
-- An Ask conversation is a thread of questions across the whole library. Its answers follow Learn's rules:
-- streamed in-process, continued after the per-call limit, checkpointed, marked interrupted after a restart,
-- every call reserved and settled once on learn_spend (feature 'ask'). The saved context each answer was given
-- (labels L1…, excerpts as sent, Prism's relevance) is kept per answer.
CREATE TABLE library_conversations (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 120),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id)
);
CREATE INDEX library_conversations_recent ON library_conversations(owner_id, updated_at);
CREATE TABLE library_messages (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    conversation_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(typeof(ordinal)='integer' AND ordinal>=1),
    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
    content TEXT NOT NULL CHECK(length(content)<=40000),
    state TEXT NOT NULL CHECK(state IN ('complete','streaming','failed','interrupted')),
    reason TEXT CHECK(reason IS NULL OR length(reason) BETWEEN 1 AND 64),
    reply_to TEXT,
    mode TEXT CHECK(mode IS NULL OR mode IN ('library','general')),
    provider TEXT,
    model TEXT,
    spend_id TEXT,
    input_tokens INTEGER CHECK(input_tokens IS NULL OR input_tokens>=0),
    output_tokens INTEGER CHECK(output_tokens IS NULL OR output_tokens>=0),
    reasoning_tokens INTEGER CHECK(reasoning_tokens IS NULL OR reasoning_tokens>=0),
    cost_micros INTEGER CHECK(cost_micros IS NULL OR cost_micros>=0),
    usage_source TEXT CHECK(usage_source IS NULL OR usage_source IN ('reported','worst_case','not_sent')),
    unverified_quotes INTEGER CHECK(unverified_quotes IS NULL OR unverified_quotes>=0),
    unknown_citations INTEGER CHECK(unknown_citations IS NULL OR unknown_citations>=0),
    calls INTEGER CHECK(calls IS NULL OR calls>=0),
    created_at TEXT NOT NULL,
    completed_at TEXT,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, conversation_id, ordinal),
    CHECK((role='user' AND state='complete' AND reply_to IS NULL AND provider IS NULL)
       OR (role='assistant' AND reply_to IS NOT NULL AND mode IS NOT NULL)),
    CHECK((state='streaming')=(completed_at IS NULL)),
    FOREIGN KEY(owner_id, conversation_id) REFERENCES library_conversations(owner_id, id)
);
CREATE INDEX library_messages_streaming ON library_messages(owner_id, state);
CREATE TABLE library_message_context (
    owner_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
    label TEXT NOT NULL CHECK(label GLOB 'L[1-9]*' AND length(label) <= 4),
    kind TEXT NOT NULL CHECK(kind IN ('post','readme','evidence','report','learn_answer','library_answer')),
    source_id TEXT NOT NULL,
    item_id TEXT,
    session_id TEXT,
    title TEXT CHECK(title IS NULL OR length(title) <= 300),
    heading TEXT CHECK(heading IS NULL OR length(heading) <= 300),
    excerpt TEXT NOT NULL CHECK(length(excerpt) BETWEEN 1 AND 2400),
    note TEXT CHECK(note IS NULL OR length(note) <= 600),
    relevance REAL CHECK(relevance IS NULL OR (relevance >= 0 AND relevance <= 1)),
    PRIMARY KEY(owner_id, message_id, ordinal),
    UNIQUE(owner_id, message_id, label)
) WITHOUT ROWID;

-- Meaning-based connections are computed on demand from the item vectors (no stored graph to go stale).
-- What is stored is only what the owner asked for and paid for: Prism's relationship type for a pair, and
-- Sarvam's short explanation, both model-authored and tied to the two items' revisions when judged.
CREATE TABLE connection_judgements (
    owner_id TEXT NOT NULL,
    item_a TEXT NOT NULL,
    item_b TEXT NOT NULL,
    revision_a TEXT NOT NULL,
    revision_b TEXT NOT NULL,
    relation TEXT CHECK(relation IS NULL OR relation IN
        ('builds_on','alternative_to','contradicts','same_idea','uses','unrelated')),
    confidence REAL CHECK(confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    explanation TEXT CHECK(explanation IS NULL OR length(explanation) BETWEEN 1 AND 1200),
    judged_at TEXT,
    explained_at TEXT,
    PRIMARY KEY(owner_id, item_a, item_b),
    CHECK(item_a < item_b)
) WITHOUT ROWID;
