-- Learn with saved context (Learn/Research/Ask plan S4). Additive; local backend only.
-- Exactly which other saved things an answer was given, under which label ([L1], [L2], …): a passage of a saved
-- post or repository, a research extract or accepted report, or an earlier Learn answer about another item. The
-- excerpt that was sent is kept, so a continuation is grounded on identical text and quotes can be checked
-- against it. Prism's relevance probability is a model judgement, recorded for transparency only.
-- Deleted with its conversation and on erasure.
CREATE TABLE learn_message_context (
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
