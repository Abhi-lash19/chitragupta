-- GitHub Stars: the owner's public starred repositories, read-only from GitHub's official API, README-first.
-- Additive only. A repository is a library item (namespace 'github', external_id = GitHub's numeric repository
-- id, which survives renames and transfers), so Learn, placements and annotations attach to it as to a post.
-- The item keeps current_revision_id NULL: the X import, search and reindex projections never see it. Its
-- README and stable metadata live in immutable, digest-addressed revisions here. Unstarring never deletes:
-- the repository and everything learned about it stay, marked as no longer starred.

CREATE TABLE github_repo_revisions (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    item_id TEXT NOT NULL,
    digest TEXT NOT NULL CHECK(length(digest)=64),
    metadata_json TEXT NOT NULL,
    readme_state TEXT NOT NULL CHECK(readme_state IN ('present','missing','not_text')),
    readme_path TEXT CHECK(readme_path IS NULL OR length(readme_path) BETWEEN 1 AND 400),
    readme_sha TEXT CHECK(readme_sha IS NULL OR length(readme_sha) BETWEEN 1 AND 64),
    readme_text TEXT NOT NULL,
    readme_truncated INTEGER NOT NULL CHECK(readme_truncated IN (0,1)),
    created_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, item_id, digest),
    CHECK(readme_state='present' OR (readme_text='' AND readme_truncated=0)),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
);
CREATE TRIGGER github_revision_immutable BEFORE UPDATE ON github_repo_revisions
BEGIN SELECT RAISE(ABORT, 'immutable_revision'); END;

CREATE TABLE github_repos (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    repo_id INTEGER NOT NULL CHECK(typeof(repo_id)='integer' AND repo_id>0),
    full_name TEXT NOT NULL CHECK(length(full_name) BETWEEN 3 AND 200),
    html_url TEXT NOT NULL CHECK(html_url LIKE 'https://github.com/%'),
    default_branch TEXT,
    stargazers INTEGER CHECK(stargazers IS NULL OR stargazers>=0),
    forks INTEGER CHECK(forks IS NULL OR forks>=0),
    pushed_at TEXT,
    starred_at TEXT,
    starred INTEGER NOT NULL CHECK(starred IN (0,1)),
    unstarred_at TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    last_seen_run TEXT,
    current_revision_id TEXT,
    -- README fetching is conditional: skipped while pushed_at is unchanged, and sent with the stored ETag.
    readme_etag TEXT CHECK(readme_etag IS NULL OR length(readme_etag)<=200),
    readme_checked_pushed_at TEXT,
    readme_checked_at TEXT,
    PRIMARY KEY(owner_id, item_id),
    UNIQUE(owner_id, repo_id),
    CHECK((starred=0)=(unstarred_at IS NOT NULL)),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id),
    FOREIGN KEY(owner_id, current_revision_id) REFERENCES github_repo_revisions(owner_id, id)
);
CREATE INDEX github_repos_starred ON github_repos(owner_id, starred, starred_at);
CREATE TRIGGER github_repo_identity BEFORE UPDATE OF owner_id, item_id, repo_id ON github_repos
WHEN NEW.owner_id IS NOT OLD.owner_id OR NEW.item_id IS NOT OLD.item_id OR NEW.repo_id IS NOT OLD.repo_id
BEGIN SELECT RAISE(ABORT, 'immutable_item_identity'); END;

-- One synchronization: a full listing of the stars (resumable: a restart lists again from the first page and
-- skips READMEs already fetched). Unstars are recorded only after a listing completed.
CREATE TABLE github_sync_runs (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    trigger TEXT NOT NULL CHECK(trigger IN ('auto','manual')),
    state TEXT NOT NULL CHECK(state IN ('queued','running','done','failed','cancelled')),
    pages INTEGER NOT NULL DEFAULT 0 CHECK(pages>=0),
    seen INTEGER NOT NULL DEFAULT 0 CHECK(seen>=0),
    added INTEGER NOT NULL DEFAULT 0 CHECK(added>=0),
    updated INTEGER NOT NULL DEFAULT 0 CHECK(updated>=0),
    readmes_fetched INTEGER NOT NULL DEFAULT 0 CHECK(readmes_fetched>=0),
    readmes_unchanged INTEGER NOT NULL DEFAULT 0 CHECK(readmes_unchanged>=0),
    unstarred INTEGER NOT NULL DEFAULT 0 CHECK(unstarred>=0),
    restarred INTEGER NOT NULL DEFAULT 0 CHECK(restarred>=0),
    skipped_private INTEGER NOT NULL DEFAULT 0 CHECK(skipped_private>=0),
    requests INTEGER NOT NULL DEFAULT 0 CHECK(requests>=0),
    rate_limit_remaining INTEGER,
    rate_limit_reset TEXT,
    error TEXT CHECK(error IS NULL OR length(error) BETWEEN 1 AND 64),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(owner_id, id),
    CHECK((state IN ('done','failed','cancelled'))=(finished_at IS NOT NULL))
);
CREATE INDEX github_sync_runs_recent ON github_sync_runs(owner_id, created_at);

-- Public source files read for Learn, at an exact commit. Content is immutable; the commit and blob identify
-- exactly what was read (provenance for answers and for a later Research engine).
CREATE TABLE github_file_reads (
    owner_id TEXT NOT NULL,
    id TEXT NOT NULL PRIMARY KEY CHECK(length(id)=32),
    item_id TEXT NOT NULL,
    commit_sha TEXT NOT NULL CHECK(length(commit_sha)=40),
    path TEXT NOT NULL CHECK(length(path) BETWEEN 1 AND 400),
    blob_sha TEXT NOT NULL CHECK(length(blob_sha) BETWEEN 1 AND 64),
    size INTEGER NOT NULL CHECK(size>=0),
    content TEXT NOT NULL,
    truncated INTEGER NOT NULL CHECK(truncated IN (0,1)),
    fetched_at TEXT NOT NULL,
    UNIQUE(owner_id, id),
    UNIQUE(owner_id, item_id, commit_sha, path),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
);
CREATE TRIGGER github_file_read_immutable BEFORE UPDATE ON github_file_reads
BEGIN SELECT RAISE(ABORT, 'immutable_revision'); END;

-- The file list of a repository at one commit (paths only), so repeated questions do not list it again.
CREATE TABLE github_trees (
    owner_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    commit_sha TEXT NOT NULL CHECK(length(commit_sha)=40),
    paths_json TEXT NOT NULL,
    truncated INTEGER NOT NULL CHECK(truncated IN (0,1)),
    fetched_at TEXT NOT NULL,
    PRIMARY KEY(owner_id, item_id, commit_sha),
    FOREIGN KEY(owner_id, item_id) REFERENCES items(owner_id, id)
);

-- What exactly an answer was given from: the README revision and any source files (path, commit, blob).
CREATE TABLE learn_message_sources (
    owner_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(typeof(ordinal)='integer' AND ordinal>=0),
    kind TEXT NOT NULL CHECK(kind IN ('readme','file')),
    path TEXT CHECK(path IS NULL OR length(path) BETWEEN 1 AND 400),
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 64),
    blob_sha TEXT,
    file_read_id TEXT,
    PRIMARY KEY(owner_id, message_id, ordinal),
    CHECK((kind='file')=(file_read_id IS NOT NULL AND path IS NOT NULL AND blob_sha IS NOT NULL)),
    FOREIGN KEY(owner_id, message_id) REFERENCES learn_messages(owner_id, id),
    FOREIGN KEY(owner_id, file_read_id) REFERENCES github_file_reads(owner_id, id)
);
