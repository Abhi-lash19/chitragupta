-- D-83: owner passphrase (scrypt hash only) and persistent sign-in sessions (SHA-256 of the session id only).
-- Neither the passphrase nor a raw session id is ever stored. Library erasure does not remove these rows.
CREATE TABLE owner_passphrases (
    owner_id TEXT NOT NULL PRIMARY KEY CHECK(length(owner_id) BETWEEN 1 AND 128),
    salt BLOB NOT NULL CHECK(typeof(salt)='blob' AND length(salt)=16),
    hash BLOB NOT NULL CHECK(typeof(hash)='blob' AND length(hash)=32),
    n INTEGER NOT NULL CHECK(n>=16384),
    r INTEGER NOT NULL CHECK(r>=8),
    p INTEGER NOT NULL CHECK(p>=1),
    updated_at TEXT NOT NULL
);
CREATE TABLE owner_sessions (
    id_hash TEXT NOT NULL PRIMARY KEY CHECK(length(id_hash)=64),
    owner_id TEXT NOT NULL CHECK(length(owner_id) BETWEEN 1 AND 128),
    csrf TEXT NOT NULL CHECK(length(csrf) BETWEEN 32 AND 128),
    created_at REAL NOT NULL,
    touched_at REAL NOT NULL CHECK(touched_at>=created_at),
    expires_at REAL NOT NULL CHECK(expires_at>created_at)
);
CREATE INDEX owner_sessions_owner ON owner_sessions(owner_id);
