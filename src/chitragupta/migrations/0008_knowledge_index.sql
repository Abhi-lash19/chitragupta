-- Knowledge index (Learn/Research/Ask plan S2). Additive; earlier migrations unchanged. Local backend only.
-- A source is one indexed text: a saved post or repository README at a revision, a research evidence extract,
-- an accepted research report version, a completed Learn answer or (S5) an Ask My Library answer. Each source
-- is split into passages (heading- and paragraph-aware, at most 2,400 characters) with their exact span in the
-- source text. Passages are searched by words (FTS5, never notes) and by meaning (one bge-small vector each).
-- Everything here is derived and rebuildable: a changed revision re-indexes, a vanished source is forgotten, and
-- erasure deletes every row and merges the FTS segments so no erased text stays in the index.
CREATE TABLE knowledge_sources (
    owner_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('post','readme','evidence','report','learn_answer','library_answer')),
    source_id TEXT NOT NULL CHECK(length(source_id) BETWEEN 1 AND 64),
    revision TEXT NOT NULL CHECK(length(revision) BETWEEN 1 AND 128),
    item_id TEXT CHECK(item_id IS NULL OR length(item_id) BETWEEN 1 AND 64),
    session_id TEXT CHECK(session_id IS NULL OR length(session_id) BETWEEN 1 AND 64),
    title TEXT CHECK(title IS NULL OR length(title) <= 300),
    passages INTEGER NOT NULL CHECK(passages >= 0),
    model TEXT CHECK(model IS NULL OR length(model) BETWEEN 1 AND 80),
    indexed_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, kind, source_id)
) WITHOUT ROWID;
CREATE INDEX knowledge_sources_item ON knowledge_sources(owner_id, item_id);
CREATE TABLE knowledge_passages (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL CHECK(length(id)=32),
    kind TEXT NOT NULL,
    source_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
    start INTEGER NOT NULL CHECK(start >= 0),
    "end" INTEGER NOT NULL CHECK("end" > start),
    heading TEXT CHECK(heading IS NULL OR length(heading) <= 300),
    text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 2400),
    fts_rowid INTEGER NOT NULL,
    item_id TEXT,
    session_id TEXT,
    PRIMARY KEY(owner_id, id),
    UNIQUE(owner_id, kind, source_id, ordinal),
    FOREIGN KEY(owner_id, kind, source_id) REFERENCES knowledge_sources(owner_id, kind, source_id)
) WITHOUT ROWID;
CREATE INDEX knowledge_passages_item ON knowledge_passages(owner_id, item_id);
CREATE INDEX knowledge_passages_fts ON knowledge_passages(fts_rowid);
CREATE VIRTUAL TABLE knowledge_fts USING fts5(
    body, owner_id UNINDEXED, passage_id UNINDEXED, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE passage_vectors (
    owner_id TEXT NOT NULL,
    passage_id TEXT NOT NULL,
    model TEXT NOT NULL CHECK(length(model) BETWEEN 1 AND 80),
    dim INTEGER NOT NULL CHECK(dim BETWEEN 1 AND 4096),
    vector BLOB NOT NULL CHECK(length(vector)=4*dim),
    PRIMARY KEY(owner_id, passage_id),
    FOREIGN KEY(owner_id, passage_id) REFERENCES knowledge_passages(owner_id, id)
) WITHOUT ROWID;
