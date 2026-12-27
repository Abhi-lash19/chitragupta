# Chitragupta v2 plan: a personal assistant for everything you save

Status: **owner-approved plan, 2026-12-27 (D-83).** Step 1 is in progress on `feat/v2-basics`. Later steps
start in order; each one that spends money, connects a new account, deploys, or reads private data still
needs the owner's explicit go-ahead at that step (see [AGENTS.md](../AGENTS.md)).

Background and audit: [`codebase-architecture.md`](codebase-architecture.md) (on the `docs/codebase-guide`
branch) and the owner's draft [`CHITRAGUPTA_V2_ARCHITECTURE_AND_CLAUDE_CODE_SPEC.md`](CHITRAGUPTA_V2_ARCHITECTURE_AND_CLAUDE_CODE_SPEC.md).
This plan supersedes that draft where they differ: SQLite stays; PostgreSQL is deferred until multi-user.

## Owner decisions (2026-12-27)

- The ₹100 Sarvam allowance is **per calendar month**, not all-time.
- Sign-in: an owner **passphrase** (stored only as a scrypt hash); sessions survive server restarts. The
  one-time launch token keeps working as a fallback. Cloudflare Access email login is added in Step 2.
- Hosting: an **always-on server**, so the phone works while the laptop is closed.
- X: official X API, read-only, **up to $3 per month**; bookmarks and likes.
- Monid: added as an AI lookup tool with source URLs; official free APIs are preferred where they cover the need.
- Browser assistant: controls a browser only, never the whole computer, with no logged-in accounts.

## Steps

1. **Basics:** monthly budget; passphrase sign-in with persistent sessions; owner replaces the expired
   GitHub token. *(This milestone.)*
2. **Always-on server:** the same Docker Compose stack on a small server with Cloudflare Tunnel +
   Cloudflare Access, automatic daily backups copied to Cloudflare R2. Server and price chosen by the owner
   from current offers.
3. **AI-built knowledge graph:** Sarvam reads each item once (batched) and returns concepts, entities,
   claims and the main idea, each quoted verbatim from the source; a free local step merges duplicates
   with bge-small; Prism checks only the strongest pairs. Measured against the D-82 baseline (6/10 useful
   links). Backfill is limited per month so it stays inside ₹100.
4. **X sync:** OAuth 2.0 PKCE (tweet.read, users.read, bookmark.read, like.read, offline.access), an X
   adapter into the existing import pipeline, newest-first incremental sync that stops at the first known
   post, a local monthly $3 counter, and only $3 of prepaid X credit.
5. **More sources and lookup tools:** YouTube liked videos and Reddit saved posts through their official
   OAuth APIs; an AI lookup-tool layer (Hacker News, Wikipedia, YouTube, Reddit, arXiv/Crossref/OpenAlex,
   GitHub, then Monid) whose every result keeps its exact URL and daily cap; Quick Add and phone share target.
6. **Today page and simpler screens:** patterns, related older saves and ideas, always with sources.
7. **Browser assistant:** a headless Playwright browser in its own container on the server, live step view
   with Stop, untrusted-content handling, and saves only after owner confirmation.

PostgreSQL + row-level security is deferred until the tool becomes multi-user.

## Step 1 design

### Monthly allowance

- The month is the **UTC calendar month** (it resets at 00:00 UTC on the 1st, 05:30 IST), matching every
  stored timestamp.
- Shared cap: ₹100 (`BUDGET_CAP_MICROS`) and 400 requests (`REQUEST_CAP`) per month.
- Owner feature caps (`ai_budgets.cap_micros`, `request_cap`) become monthly in the same way. Per-run caps
  are unchanged.
- A call counts in the month it was **reserved** (`learn_spend.created_at`). **Open reservations always
  count**, whatever month they were made in, so a hold is never forgotten at a month boundary.
- No schema change; the ledger stays permanent (no-delete, settle-once triggers unchanged).

### Passphrase sign-in and persistent sessions

- Migration `0017_owner_access` adds `owner_passphrases` (scrypt N=2^15, r=8, p=1, 16-byte salt, 32-byte
  key) and `owner_sessions` (SHA-256 of the session id, CSRF token, wall-clock created/touched/expiry).
  The raw session id and the passphrase are never stored.
- `chitragupta set-passphrase --database D` (and the container `set-passphrase`) asks twice without echo,
  requires 12–512 characters, stores the hash and **revokes every existing session** for the owner (a running
  app notices at its next once-a-minute last-use write).
- `POST /api/v1/session` accepts exactly one of `launch_token` or `passphrase`. The passphrase works any
  number of times; the launch token still works once. Failures stay `401 unauthenticated`; the existing
  5-per-minute sign-in limit applies to both.
- Sessions keep the current limits (30 min idle, 8 h absolute). They are written to the database on
  creation, their last-use time at most once a minute, and deleted on sign-out or expiry, so a restart
  keeps you signed in. The Turso dev backend keeps in-memory sessions only.
- "Erase my library" erases library content, not the passphrase or sessions.

### Rules that must still hold

Source immutability, owner isolation, loopback-only serving (until Step 2), Host/Origin/CSRF checks, the
permanent settle-once spend ledger, no automatic migration on `serve`, no credentials in logs or output.

### Failure cases considered

- A call reserved on 31 Jan and settled on 1 Feb is charged to January; a hold still open on 1 Feb still
  counts in February's check.
- Wrong passphrase, missing passphrase, both fields sent, too short or too long → refused without
  revealing which.
- Brute force → the existing 5-per-minute limit plus scrypt cost.
- Server restart → persisted session accepted until its idle/absolute expiry; expired rows refused and removed.
- Passphrase change → all old sessions stop working immediately.
- Database not migrated → `serve` refuses as today (`migration_required`); `set-passphrase` refuses too.
- A database write failure while recording last use never fails the request.

### Acceptance and tests

- Monthly: last month's settled spend does not count; last month's open hold does count; request cap and
  feature caps reset monthly; existing budget tests still pass.
- Sign-in: passphrase login works repeatedly; wrong one → 401; both fields → 400; sessions survive a new
  `Sessions` instance (restart); sign-out and passphrase change revoke persisted sessions; expired sessions
  refused; only hashes stored; launch token still single-use.
- Full offline Python suite; OpenAPI snapshot and generated types regenerated; web lint, typecheck and build.
