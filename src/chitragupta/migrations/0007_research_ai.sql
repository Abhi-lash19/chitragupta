-- Real AI research (D-75). Additive; earlier migrations unchanged.
-- A run is one owner-started Sarvam step for a research session: "suggest" proposes sources (never fetches
-- or approves them), "report" writes a new report version from approved evidence. Its model call is charged
-- to the shared Learn allowance (learn_spend, linked by spend_id). A run left "running" by a restart is
-- marked "interrupted". Suggestions are proposals only: the owner adds one as an exact-URL resource, and that
-- resource still needs its own approvals before anything is fetched.
CREATE TABLE research_runs (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    session_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('suggest','report')),
    state TEXT NOT NULL CHECK(state IN ('running','done','failed','interrupted')),
    error TEXT CHECK(error IS NULL OR length(error) BETWEEN 1 AND 64),
    spend_id TEXT,
    summary_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(summary_json) AND length(summary_json) <= 4000),
    created_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(owner_id, id),
    CHECK((state='running')=(finished_at IS NULL)),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id)
);
CREATE INDEX research_runs_session ON research_runs(owner_id, session_id, created_at);
CREATE TABLE research_suggestions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    session_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('saved_link','github_file','web')),
    url TEXT NOT NULL CHECK(length(url) BETWEEN 1 AND 2048),
    title TEXT CHECK(title IS NULL OR length(title) <= 300),
    reason TEXT CHECK(reason IS NULL OR length(reason) <= 500),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, session_id, url),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id),
    FOREIGN KEY(owner_id, run_id) REFERENCES research_runs(owner_id, id)
);
CREATE TRIGGER research_suggestions_immutable BEFORE UPDATE ON research_suggestions
BEGIN SELECT RAISE(ABORT, 'immutable_suggestion'); END;
