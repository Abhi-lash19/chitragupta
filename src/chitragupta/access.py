"""Owner passphrase and persistent sign-in sessions (D-83).

The passphrase is stored only as a scrypt hash (random 16-byte salt). A session is stored only as the SHA-256
of its id, with its CSRF token and wall-clock times, so a server restart keeps the owner signed in. Nothing
here prints, logs or returns a secret. Persistence is local SQLite only (the Turso dev backend keeps in-memory
sessions); any storage failure falls back to "not signed in", never to access.
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import unicodedata
from pathlib import Path

from .contracts import SafeError
from .storage import Repository, now

N, R, P = 2 ** 15, 8, 1
MAXMEM = 64 * 1024 * 1024
MIN_CHARS, MAX_CHARS = 12, 512
TOUCH_SECONDS = 60          # last use is written at most once a minute per session
_FAILED = (sqlite3.Error, SafeError, OSError)


def _secret(passphrase) -> bytes:
    if not isinstance(passphrase, str):
        raise SafeError("invalid_passphrase")
    text = unicodedata.normalize("NFC", passphrase)
    if not MIN_CHARS <= len(text) <= MAX_CHARS or any(unicodedata.category(c) in ("Cc", "Cs") for c in text):
        raise SafeError("invalid_passphrase")
    return text.encode("utf-8")


def _derive(secret: bytes, salt: bytes, n=N, r=R, p=P) -> bytes:
    return hashlib.scrypt(secret, salt=salt, n=n, r=r, p=p, maxmem=MAXMEM, dklen=32)


def id_hash(session_id: str) -> str:
    return hashlib.sha256(session_id.encode("ascii")).hexdigest()


def set_passphrase(repo, owner: str, passphrase: str) -> None:
    """Store a new passphrase hash for ``owner`` and sign out every one of the owner's sessions."""
    secret = _secret(passphrase)
    salt = secrets.token_bytes(16)
    key = _derive(secret, salt)
    with repo.transaction():
        repo._batch([
            ("INSERT INTO owner_passphrases (owner_id, salt, hash, n, r, p, updated_at) VALUES (?,?,?,?,?,?,?) "
             "ON CONFLICT(owner_id) DO UPDATE SET salt=excluded.salt, hash=excluded.hash, n=excluded.n, "
             "r=excluded.r, p=excluded.p, updated_at=excluded.updated_at",
             (owner, salt, key, N, R, P, now())),
            ("DELETE FROM owner_sessions WHERE owner_id=?", (owner,)),
        ])


class SessionStore:
    """Short private connections to the local library for sign-in state (never creates a database)."""

    def __init__(self, path):
        self.path = Path(path)

    def _open(self, readonly: bool):
        if not self.path.is_file():
            raise SafeError("database_unavailable")
        return Repository(self.path, readonly=readonly)

    def verify(self, owner: str, passphrase) -> bool:
        """True only for the owner's current passphrase. A missing passphrase still costs one derivation."""
        try:
            secret = _secret(passphrase)
        except SafeError:
            return False
        try:
            with self._open(True) as repo:
                row = repo.connection.execute("SELECT salt, hash, n, r, p FROM owner_passphrases WHERE owner_id=?",
                                              (owner,)).fetchone()
        except _FAILED:
            row = None
        if row is None:
            _derive(secret, b"\0" * 16)
            return False
        return secrets.compare_digest(_derive(secret, bytes(row[0]), row[2], row[3], row[4]), bytes(row[1]))

    def save(self, digest: str, owner: str, csrf: str, created: float, expires: float) -> None:
        with self._open(False) as repo, repo.transaction():
            repo._batch([("INSERT INTO owner_sessions VALUES (?,?,?,?,?,?)",
                          (digest, owner, csrf, created, created, expires))])

    def load(self, digest: str):
        with self._open(True) as repo:
            row = repo.connection.execute("SELECT owner_id, csrf, created_at, touched_at, expires_at "
                                          "FROM owner_sessions WHERE id_hash=?", (digest,)).fetchone()
        return None if row is None else tuple(row)

    def touch(self, digest: str, touched: float) -> bool:
        """Record last use. False when the row is gone: the session was revoked (sign-out elsewhere, passphrase change)."""
        with self._open(False) as repo, repo.transaction():
            cursor = repo.connection.execute("UPDATE owner_sessions SET touched_at=max(touched_at, ?) WHERE id_hash=?",
                                             (touched, digest))
            return cursor.rowcount > 0

    def delete(self, digest: str) -> None:
        with self._open(False) as repo, repo.transaction():
            repo._batch([("DELETE FROM owner_sessions WHERE id_hash=?", (digest,))])
