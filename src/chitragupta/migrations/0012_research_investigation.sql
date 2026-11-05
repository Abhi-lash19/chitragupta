-- Research investigations (Learn/Research/Ask plan S6). Additive; earlier research tables unchanged.
-- One investigation is one owner-approved "Research this" run on a session: plan → search → read → extract →
-- reflect (≤ rounds) → write → verify, within caps the owner saw before confirming (searches, pages, rounds, ₹).
-- That single approval replaces per-page approvals (D-77 O3): the app adds each page it reads as a session
-- resource and grants its exact-URL permissions with purpose 'investigation', so every fetch still goes through
-- the existing permission ledger, SSRF-safe fetcher and sandboxed extractor, and evidence stays immutable.
-- research_candidates records where each page came from (the saved post, the repository, a scholarly search or
-- Sarvam's proposal) — the resource row itself only knows it was added on the owner's behalf.
-- A run cut short by a restart becomes 'interrupted' and is never resumed or replayed; starting again reuses
-- evidence already saved for the same URL instead of fetching it again.
CREATE TABLE research_investigations (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    session_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('running','waiting_approval','done','failed','interrupted','stopped')),
    stage TEXT NOT NULL CHECK(stage IN ('plan','search','read','extract','reflect','review','write','verify','done')),
    round INTEGER NOT NULL CHECK(round BETWEEN 0 AND 5),
    review_sources INTEGER NOT NULL CHECK(review_sources IN (0,1)),
    caps_json TEXT NOT NULL CHECK(json_valid(caps_json) AND length(caps_json) <= 1000),
    progress_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(progress_json) AND length(progress_json) <= 4000),
    plan_json TEXT CHECK(plan_json IS NULL OR (json_valid(plan_json) AND length(plan_json) <= 8000)),
    error TEXT CHECK(error IS NULL OR length(error) BETWEEN 1 AND 64),
    report_number INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(owner_id, id),
    CHECK((state IN ('running','waiting_approval'))=(finished_at IS NULL)),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id)
);
CREATE INDEX research_investigations_session ON research_investigations(owner_id, session_id, created_at);
CREATE TABLE research_queries (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    run_id TEXT NOT NULL,
    round INTEGER NOT NULL,
    provider TEXT NOT NULL CHECK(provider IN ('openalex','arxiv','crossref')),
    query TEXT NOT NULL CHECK(length(query) BETWEEN 1 AND 300),
    outcome TEXT NOT NULL CHECK(length(outcome) BETWEEN 1 AND 40),
    results INTEGER NOT NULL CHECK(results >= 0),
    created_at TEXT NOT NULL,
    FOREIGN KEY(owner_id, run_id) REFERENCES research_investigations(owner_id, id)
);
CREATE TABLE research_candidates (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    run_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    url TEXT NOT NULL CHECK(length(url) BETWEEN 1 AND 2048),
    title TEXT CHECK(title IS NULL OR length(title) <= 300),
    snippet TEXT CHECK(snippet IS NULL OR length(snippet) <= 600),
    origin TEXT NOT NULL CHECK(origin IN ('saved_link','github_file','openalex','arxiv','crossref','sarvam')),
    round INTEGER NOT NULL,
    score REAL,
    primary_source REAL CHECK(primary_source IS NULL OR (primary_source >= 0 AND primary_source <= 1)),
    status TEXT NOT NULL CHECK(status IN ('found','read','failed','skipped','excluded')),
    reason TEXT CHECK(reason IS NULL OR length(reason) <= 40),
    resource_id TEXT,
    evidence_id TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, run_id, url),
    FOREIGN KEY(owner_id, run_id) REFERENCES research_investigations(owner_id, id)
);
CREATE TABLE research_learnings (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    run_id TEXT NOT NULL,
    round INTEGER NOT NULL,
    text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 1000),
    evidence_id TEXT NOT NULL,
    start INTEGER NOT NULL CHECK(start >= 0),
    "end" INTEGER NOT NULL CHECK("end" > start),
    quote TEXT NOT NULL CHECK(length(quote) BETWEEN 1 AND 1000),
    created_at TEXT NOT NULL,
    FOREIGN KEY(owner_id, run_id) REFERENCES research_investigations(owner_id, id)
);
