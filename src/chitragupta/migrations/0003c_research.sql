-- Phase 3C research (M5, plus the M6 evidence/report tables). Additive; earlier migrations unchanged.
-- A session is one explicit question. Resources are exact URLs proposed by the user, a saved item or an
-- approved redirect; none is fetched without a matching, unexpired, unrevoked permission row that binds
-- the question version, the resource version and the purpose. Fetch records hold metadata only; page
-- text is kept only as evidence, and only under a save_evidence permission.
CREATE TABLE research_sessions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    question TEXT NOT NULL CHECK(length(question) BETWEEN 1 AND 1000),
    anchor_item_id TEXT,
    question_version INTEGER NOT NULL CHECK(typeof(question_version)='integer' AND question_version>=1),
    permission_version INTEGER NOT NULL CHECK(typeof(permission_version)='integer' AND permission_version>=0),
    state TEXT NOT NULL CHECK(state IN ('open','closed')),
    expires_at TEXT NOT NULL,
    client_operation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, client_operation_id)
);
CREATE TABLE research_resources (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    session_id TEXT NOT NULL,
    url TEXT NOT NULL CHECK(length(url) BETWEEN 1 AND 2048),
    origin TEXT NOT NULL CHECK(origin IN ('user','saved_item','redirect')),
    parent_id TEXT,
    hop INTEGER NOT NULL CHECK(hop BETWEEN 0 AND 3),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, session_id, url),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id)
);
CREATE TABLE research_permissions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    session_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('disclose_search_query','fetch_exact_url','disclose_evidence_to_model',
                                          'save_evidence','save_report')),
    resource_id TEXT,
    question_version INTEGER NOT NULL,
    resource_version INTEGER,
    purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 1 AND 64),
    granted_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    UNIQUE(owner_id, id),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id)
);
CREATE INDEX research_permissions_lookup ON research_permissions(owner_id, session_id, action, resource_id);
CREATE TABLE research_fetches (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    session_id TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    permission_id TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('dispatching','completed','redirect','refused','failed','uncertain')),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 1 AND 40),
    status INTEGER,
    content_type TEXT,
    body_digest TEXT,
    address TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(owner_id, id),
    FOREIGN KEY(owner_id, resource_id) REFERENCES research_resources(owner_id, id)
);
-- Examined evidence: immutable while retained; privacy deletion goes through the controlled path only.
CREATE TABLE research_evidence (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    session_id TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    fetch_id TEXT NOT NULL,
    requested_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    body_digest TEXT NOT NULL,
    extractor TEXT NOT NULL,
    extractor_version TEXT NOT NULL,
    title TEXT NOT NULL CHECK(length(title) <= 300),
    text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 200000),
    text_digest TEXT NOT NULL,
    truncated INTEGER NOT NULL CHECK(truncated IN (0,1)),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, fetch_id),
    FOREIGN KEY(owner_id, fetch_id) REFERENCES research_fetches(owner_id, id)
);
CREATE TRIGGER research_evidence_immutable BEFORE UPDATE ON research_evidence
BEGIN SELECT RAISE(ABORT, 'immutable_evidence'); END;
CREATE TRIGGER research_evidence_no_replace BEFORE INSERT ON research_evidence
WHEN EXISTS (SELECT 1 FROM research_evidence WHERE id=NEW.id OR rowid=NEW.rowid
             OR (owner_id=NEW.owner_id AND fetch_id=NEW.fetch_id))
BEGIN SELECT RAISE(ABORT, 'immutable_evidence'); END;
CREATE TRIGGER research_evidence_delete BEFORE DELETE ON research_evidence
WHEN chitragupta_erasure_authorized(OLD.owner_id) IS NOT 1
BEGIN SELECT RAISE(ABORT, 'immutable_evidence'); END;
-- M6: versioned claim assessments citing exact spans of examined evidence, and immutable report versions
-- with a context manifest. Corrections append versions; evidence deletion removes its citations and the
-- read model reports the assessment as weakened (citation_count no longer matched), never silently whole.
CREATE TABLE research_assessments (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    session_id TEXT NOT NULL,
    claim_key TEXT NOT NULL CHECK(length(claim_key) = 32),
    version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version>=1),
    claim TEXT NOT NULL CHECK(length(claim) BETWEEN 1 AND 500),
    label TEXT NOT NULL CHECK(label IN ('supported','contradicted','qualified','insufficient')),
    note TEXT CHECK(note IS NULL OR length(note) <= 1000),
    author TEXT NOT NULL CHECK(author IN ('user','model')),
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    citation_count INTEGER NOT NULL CHECK(citation_count BETWEEN 0 AND 8),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, session_id, claim_key, version),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id)
);
CREATE TABLE assessment_citations (
    owner_id TEXT NOT NULL,
    assessment_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 8),
    evidence_id TEXT NOT NULL,
    start_cp INTEGER NOT NULL CHECK(start_cp >= 0),
    end_cp INTEGER NOT NULL,
    quote_digest TEXT NOT NULL CHECK(length(quote_digest) = 64),
    PRIMARY KEY(owner_id, assessment_id, ordinal),
    CHECK(end_cp > start_cp),
    FOREIGN KEY(owner_id, assessment_id) REFERENCES research_assessments(owner_id, id),
    FOREIGN KEY(owner_id, evidence_id) REFERENCES research_evidence(owner_id, id)
) WITHOUT ROWID;
CREATE TABLE research_reports (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    session_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, session_id),
    FOREIGN KEY(owner_id, session_id) REFERENCES research_sessions(owner_id, id)
);
CREATE TABLE report_versions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY,
    report_id TEXT NOT NULL,
    number INTEGER NOT NULL CHECK(typeof(number)='integer' AND number>=1),
    author TEXT NOT NULL CHECK(author IN ('user','model')),
    fake INTEGER NOT NULL CHECK(fake IN (0,1)),
    body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 20000),
    manifest_json TEXT NOT NULL,
    manifest_digest TEXT NOT NULL CHECK(length(manifest_digest) = 64),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, report_id, number),
    FOREIGN KEY(owner_id, report_id) REFERENCES research_reports(owner_id, id)
);
CREATE TABLE report_reviews (
    owner_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('accepted','changes_requested')),
    note TEXT CHECK(note IS NULL OR length(note) <= 1000),
    created_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, version_id),
    FOREIGN KEY(owner_id, version_id) REFERENCES report_versions(owner_id, id)
) WITHOUT ROWID;
CREATE TRIGGER research_assessments_immutable BEFORE UPDATE ON research_assessments
BEGIN SELECT RAISE(ABORT, 'immutable_assessment'); END;
CREATE TRIGGER report_versions_immutable BEFORE UPDATE ON report_versions
BEGIN SELECT RAISE(ABORT, 'immutable_report'); END;
CREATE TRIGGER report_reviews_immutable BEFORE UPDATE ON report_reviews
BEGIN SELECT RAISE(ABORT, 'immutable_report'); END;
CREATE TRIGGER research_permissions_fixed BEFORE UPDATE ON research_permissions
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.id IS NOT OLD.id OR NEW.session_id IS NOT OLD.session_id
  OR NEW.action IS NOT OLD.action OR NEW.resource_id IS NOT OLD.resource_id
  OR NEW.question_version IS NOT OLD.question_version OR NEW.resource_version IS NOT OLD.resource_version
  OR NEW.purpose IS NOT OLD.purpose OR NEW.granted_at IS NOT OLD.granted_at OR NEW.expires_at IS NOT OLD.expires_at
  OR OLD.revoked_at IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'immutable_permission'); END;
