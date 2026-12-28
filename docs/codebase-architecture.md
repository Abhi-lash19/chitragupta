# Chitragupta codebase architecture: high-level and low-level flows

> **What this is.** A code-derived map of how Chitragupta is built and how it works, from the overall
> system down to individual files and functions. It was written by reading the source at commit `56b91bf`
> (24 December 2026). Every statement refers to code that exists; constants are quoted with their real
> values. Where the code does not settle a question, this document says **unclear**.
>
> **What this is not.** It is not a decision record, an approval, a status report or a runbook. Product
> scope, decisions and approval status live in [`README.md`](../README.md) and
> [`decisions-and-progress.md`](decisions-and-progress.md). Feature user guides live in
> [`learn.md`](learn.md), [`ask.md`](ask.md), [`research.md`](research.md),
> [`knowledge-graph.md`](knowledge-graph.md), [`library-map.md`](library-map.md),
> [`github-stars.md`](github-stars.md) and [`docker.md`](docker.md). If this file and the code disagree, the
> code wins.

All Python paths are relative to `src/chitragupta/`; frontend paths are relative to `web/`.

---

## Contents

1. [The system in one picture](#1-the-system-in-one-picture)
2. [Repository layout](#2-repository-layout)
3. [Processes, threads and workers](#3-processes-threads-and-workers)
4. [Data layer: storage, migrations, SQLite and Turso](#4-data-layer-storage-migrations-sqlite-and-turso)
5. [Import: from an XUtil export to stored items](#5-import-from-an-xutil-export-to-stored-items)
6. [The HTTP API: security, sessions, dispatch](#6-the-http-api-security-sessions-dispatch)
7. [Library search, labels and topics](#7-library-search-labels-and-topics)
8. [Automatic organizer (library map)](#8-automatic-organizer-library-map)
9. [GitHub Stars](#9-github-stars)
10. [Knowledge index and hybrid retrieval](#10-knowledge-index-and-hybrid-retrieval)
11. [AI spending: one ledger, three levels of caps](#11-ai-spending-one-ledger-three-levels-of-caps)
12. [Learn (one saved item)](#12-learn-one-saved-item)
13. [Ask My Library (whole library)](#13-ask-my-library-whole-library)
14. [Knowledge graph, connections, explanations, topics, learning path, briefs](#14-knowledge-graph-connections-explanations-topics-learning-path-briefs)
15. [Research](#15-research)
16. [Routine learning (cards), lessons, tutor, memory and drafts](#16-routine-learning-cards-lessons-tutor-memory-and-drafts)
17. [Isolation and sandboxes](#17-isolation-and-sandboxes)
18. [Frontend (Next.js)](#18-frontend-nextjs)
19. [Docker, container tools and CI](#19-docker-container-tools-and-ci)
20. [Tests](#20-tests)
21. [File index](#21-file-index)
22. [Observations and unclear points](#22-observations-and-unclear-points)

---

## 1. The system in one picture

Chitragupta is a private, single-owner application that runs on one computer. A Python backend (FastAPI)
owns all data and rules; a Next.js frontend only renders screens and forwards API calls. Data lives in
one SQLite file (or, for bounded development tests only, the remote `chitragupta-dev` Turso database).

```mermaid
flowchart TB
    subgraph Sources["Where saved things come from"]
        X["XUtil JSON export of X bookmarks<br/>(file upload or CLI)"]
        GH["GitHub starred repositories<br/>(read-only REST API)"]
    end

    subgraph Backend["Python backend (single process, 127.0.0.1)"]
        ING["ingestion.py + planning.py<br/>validate, normalize, dedupe"]
        STORE["storage.py / library.py<br/>owner-scoped repository"]
        DB[("SQLite library<br/>migrations 0001 to 0016")]
        ORG["organize/ thread<br/>embed + classify into topics"]
        IDX["knowledge/index + graph<br/>passages, vectors, concepts"]
        API["api/ FastAPI<br/>SecurityMiddleware + routes"]
        AI["learn/ ask/ research/ knowledge/<br/>Sarvam calls through one spend ledger"]
    end

    subgraph Frontend["Next.js frontend (127.0.0.1:3000)"]
        UI["Pages and components"]
        PROXY["app/api/[...path]/route.ts<br/>forwards /api to FastAPI"]
    end

    EXT["External services, only with owner keys:<br/>Sarvam, GitHub, Tavily, arXiv, Crossref, OpenAlex,<br/>approved exact URLs"]

    X --> ING --> STORE --> DB
    GH --> STORE
    DB --> ORG --> DB
    DB --> IDX --> DB
    UI --> PROXY --> API --> STORE
    API --> AI --> DB
    AI <--> EXT
    ORG -. "optional, owner-started decide job" .-> EXT
```

**Core rules visible throughout the code**

| Rule | Where it is enforced |
|---|---|
| Original source content is immutable and kept separate from anything generated | `item_revisions` immutability triggers (migration `0001`/`0001a`), separate tables for cards, answers, relations |
| Every row is scoped to an owner | `owner_id` columns; `LocalService._call` checks `session.owner == settings.owner_id` |
| No automatic schema migration on server start | `cli.py serve` calls `repository.verify()` only; `verify()` raises `migration_required` |
| Paid model calls are reserved before they are sent and settled exactly once | `learn/conversations.py: reserve_micros / settle_call`, `learning/budgets.py` |
| Model output is untrusted and validated before it is stored | Pydantic contracts (`learning/contracts.py`), verbatim quote checks (`cards.resolve`, `reports._assess`, `experience.validate`) |
| The owner's corrections win over automatic and model decisions | `organize/store.correct`, `organization.py` effective labels, `graph.set_feedback` |
| Only loopback access | `Settings` forces host `127.0.0.1`; `SecurityMiddleware` requires client `127.0.0.1` and an allowed `Host` |

---

## 2. Repository layout

| Path | Contents |
|---|---|
| `src/chitragupta/` | The Python package (backend, CLI, container entry point) |
| `src/chitragupta/migrations/` | Numbered SQL migrations, applied in filename order |
| `src/chitragupta/api/` | FastAPI app, security middleware, service dispatch, one `*_routes.py` + `*_schemas.py` pair per feature |
| `src/chitragupta/learn/`, `ask/` | Learn and Ask My Library conversations (Sarvam) |
| `src/chitragupta/ai/` | Shared spending caps, Prism judgements, background-run helpers, answer style rules |
| `src/chitragupta/organize/` | Local embedding model and the automatic topic organizer |
| `src/chitragupta/github/` | GitHub Stars client, sync, storage, code-file inspection |
| `src/chitragupta/knowledge/` | Passage index, retrieval, knowledge graph, explanations, topics, learning path, briefs |
| `src/chitragupta/research/` | Research sessions, exact-URL fetch, sandboxed extraction, search, investigation, reports |
| `src/chitragupta/learning/` | Routine card queue, provider boundary, Windows isolation, lessons, tutor, memory, drafts |
| `web/` | Next.js App Router frontend (`src/app`, `src/components`, `src/lib`, `src/mocks`, `tests`) |
| `tests/` | Python `unittest` suites and synthetic fixtures |
| `docker/`, `compose*.yaml` | Images and Compose setup |
| `requirements-*.in` / `*.lock` | Hash-locked Python dependency sets |
| `.github/workflows/` | `ci.yml` (pull-request checks), `publish.yml` |

The console script is declared in `pyproject.toml`: `chitragupta = "chitragupta.cli:main"`; `python -m
chitragupta` does the same through `__main__.py`.

---

## 3. Processes, threads and workers

```mermaid
flowchart LR
    subgraph P1["uvicorn process: chitragupta serve (workers=1)"]
        REQ["Request handling<br/>(FastAPI)"]
        T1["thread 'organize'<br/>Organizer._loop"]
        T2["thread 'github-sync'<br/>GitHubSync._loop"]
        T3["threads 'learn-answer'<br/>Learn and Ask answers (max 2)"]
        T4["threads 'knowledge-run'<br/>BackgroundRuns (max 2)"]
        T5["research runs and investigations<br/>(ResearchAI, Investigations)"]
    end
    W1["subprocess: knowledge/engine_worker.py<br/>BERTopic + GraphRAG, d82-packages"]
    W2["isolated extractor<br/>Windows AppContainer or Linux seccomp"]
    W3["AppContainer echo worker<br/>(isolation preflight only)"]
    REQ --> T3
    REQ --> T4
    REQ --> T5
    T1 --> W1
    T4 --> W1
    T5 --> W2
    REQ -. "openrouter.activate()" .-> W3
```

| Unit | Started by | Purpose |
|---|---|---|
| uvicorn, one worker | `cli.py serve` → `uvicorn.run(app, host, port, workers=1, access_log=False, proxy_headers=False)` | All HTTP requests |
| `organize` daemon thread | `Organizer.wake()` (`organize/runner.py`) | Embeds and places items, runs the passage index, graph and topic refresh |
| `github-sync` daemon thread | `GitHubSync.start()` (`github/sync.py`), only when a token file is valid | Periodic Stars sync |
| `learn-answer` daemon threads | `LearnRunner._spawn` (`learn/runner.py`); `MAX_ACTIVE = 2` | Streams one Learn or Ask answer |
| `knowledge-run` threads | `ai/runs.py: BackgroundRuns`, `max_active=2` | Briefs, explanations, suggestions, relation checks |
| Research runners | `research/assist.py: ResearchAI` (`MAX_ACTIVE = 2`), `research/investigate.py: Investigations` | Source suggestions, reports, full investigations |
| `engine_worker.py` subprocess | `knowledge/engines.py: run` (`subprocess.run`, 120 s default timeout) | BERTopic fitting and GraphRAG context |
| Extraction worker | `research/extract.py` | Parses fetched HTML/PDF with no network and no file writes |

`create_app(start_background=True)` installs a lifespan that calls `service.start_background()` on start
(organizer wake, GitHub sync start, recovery of interrupted research runs) and, on shutdown, only
`service.github.stop_all()` and `service.research_ai.stop_all()`. The other threads are daemon threads.

---

## 4. Data layer: storage, migrations, SQLite and Turso

### 4.1 Repository classes

```mermaid
flowchart TB
    R["Repository (storage.py)<br/>transaction, _batch, verify, migrate,<br/>preview, commit_export, cleanup_staging"]
    L["LibraryRepository (library.py)<br/>items, annotations, revisions, removal,<br/>list/search, HTTP import, erasure, reindex"]
    S["LibsqlRepository (libsql_compat.py)<br/>bounded Hrana batches"]
    T["TursoLibraryRepository (dev_database.py)<br/>erase_library refused"]
    R --> L
    R --> S
    L --> T
    S --> T
```

Arrows point from a base class to its subclass.

- **`storage.Repository.__init__`** refuses symlinks and Windows reparse points (`unsafe_database_path`),
  creates new files privately (Windows ACLs via `windows_security.create_private_file`; POSIX `O_EXCL`,
  mode `0600`), requires a private regular file (`database_not_private`), opens `file:...?mode=ro|rw`
  with `isolation_level=None`, `timeout=5`, and verifies `PRAGMA foreign_keys=ON`.
- **`transaction()`** is `BEGIN IMMEDIATE` … `COMMIT`, rolling back on any exception.
- **`_batch(steps)`** refuses non-`SELECT` statements outside a transaction (`batch_requires_transaction`).
  Locally it runs statements one by one; on Turso it becomes bounded fail-stop Hrana batches.
- **`dev_database.open_library(settings, readonly)`** returns `LibraryRepository(path)` for the local
  backend or `TursoLibraryRepository(Phase1BConfig)` for `--backend turso`.

### 4.2 Migrations

`storage.migration_files(library=True)` reads every `migrations/*.sql` in name order. `Repository.migrate()`:

1. In one transaction, creates `schema_migrations(version, checksum, applied_at)` if needed and reads it.
2. `_verify` checks for unknown versions, history gaps and checksum mismatches (it also accepts the legacy
   cp1252 checksum recorded by an older Windows build, `legacy_checksums`).
3. Splits each pending file into statements (`sqlite3.complete_statement`) and records it.
4. For migrations listed in `_FOLLOW_UP` it flushes and runs Python follow-up work:
   `0001a` backfills current observations, `0001b` seals existing captures, `0001g` checks every item has a
   current revision, `0002_library_search` rebuilds the search index, `0003a_organization` recomputes
   labels and rebuilds the index.
5. Runs `PRAGMA foreign_key_check`. Any SQLite error becomes `migration_failed`; the whole chain rolls back.

`verify()` raises `migration_required` when files are pending. `serve`, the API and the learning CLI only
verify; `chitragupta migrate`, `chitragupta import --commit` and the container `migrate`/`new-library`
commands apply migrations.

| Migration | Adds |
|---|---|
| `0001_import_foundation` | `collections`, `items`, `item_revisions` (immutable), `import_runs`, `import_records`, `collection_items` |
| `0001a`–`0001g` | `current_item_observations`, `import_capture_seals`, run status transitions, immutability and delete guards, "current revision required" |
| `0002_library_search` | `item_annotations`, `revision_selections`, `library_entries`, FTS5 `items_fts(body, author_label, user_title, topics)` |
| `0002a`, `0002b` | Rowid no-replace guards |
| `0003_derived_knowledge` | Routine learning: policies, budgets, batches, runs, attempts, reservations, cards, claims, citations, suggestions |
| `0003a_organization` | Categories, overrides, topics, aliases, effective categories/topics/intent |
| `0003b_lessons_memory`, `0003ba` | Workflow runs, lessons, sections, tutor messages, activities, memory tables |
| `0003c_research` | Research sessions, resources, permissions, fetches, evidence, assessments, reports, reviews |
| `0003d_plans` | Retired brainstorm/plan tables (`library.RETIRED_TABLES`) |
| `0003da_assist_runs` | Draft runs, attempts, budget links, proposals |
| `0004_learn`, `0004a` | `learn_conversations`, `learn_messages`, `learn_spend` (no-delete and settle-once triggers) |
| `0005_library_map` | `taxonomy_nodes`, `item_placements`, `item_organize_state`, `item_vectors`, `organize_jobs`, `provider_spend_tags` |
| `0006_github_stars` | `github_repos`, `github_repo_revisions`, `github_sync_runs`, `github_file_reads`, `github_trees`, `learn_message_sources` |
| `0007_research_ai` | `research_runs`, `research_suggestions` |
| `0008_knowledge_index` | `knowledge_sources`, `knowledge_passages`, `passage_vectors`, FTS5 `knowledge_fts` |
| `0009_ai_platform` | `feature`, `run_id`, `step` columns on `learn_spend`; `ai_budgets` |
| `0010_learn_context` | `learn_message_context` |
| `0011_library_ask` | `library_conversations`, `library_messages`, `library_message_context`, `connection_judgements` |
| `0012_research_investigation` | Investigations, queries, candidates, learnings |
| `0013_knowledge_graph` | `web_search_usage`, `graph_*` tables, `answer_citation_checks`, `graph_discoveries`, `concept_progress`, `recommendation_feedback`, `learning_suggestions` |
| `0014_knowledge_quality` | `knowledge_explanations` |
| `0015_knowledge_experience` | `knowledge_generations`, `knowledge_publication`, `knowledge_relations`, `knowledge_relation_jobs`, `research_source_refs` |
| `0016_save_briefs` | `save_briefs` |

### 4.3 Turso (development target only)

- **`libsql_compat.Phase1BConfig`** accepts only: remote opt-in `YES_PHASE1B_DEV_ONLY`, environment `dev`,
  database name `chitragupta-dev`, engine `libsql`, a `libsql://` URL whose host equals the expected host and
  does not contain "personal", a canonical UUID run id, `max_seconds` ≤ 900 and `max_requests` ≤ 200. Its
  `repr` hides the URL, host and token.
- **`hrana_http.HranaHttpConnection`** is a standard-library Hrana 3 client: one HTTPS POST per request to
  `/v3/pipeline` on port 443, a fresh TLS connection each time (TLS ≥ 1.2, certificate and hostname
  checked), no redirects, proxies or retries. Request ≤ 1 MiB, response ≤ 4 MiB, ≤ 500 batch steps. A
  non-blocking lock refuses concurrent use.
- **`LibsqlConnectionAdapter`** counts every request, reserves one slot for the final `COMMIT`/`ROLLBACK`,
  and becomes terminal (`remote_commit_unknown`, `remote_transaction_unknown`, …) after an uncertain
  outcome. `LocalService` then sets `remote_stopped` and answers `database_unavailable`.
- **`dev_database.load_dev_config`** reads only the allow-listed `CHITRAGUPTA_*` keys from the ignored
  `.env.chitragupta-dev` file. `serve --backend turso` passes `max_requests=200`.
- On Turso, `erase_library` is refused (`remote_erasure_not_authorized`), `learning-run` is refused, and
  Learn, research fetch, library map, GitHub and Ask are unavailable (local backend only).

---

## 5. Import: from an XUtil export to stored items

### 5.1 High-level

```mermaid
flowchart LR
    F["JSON file<br/>(CLI path or HTTP upload ≤ 10 MiB)"] --> P["parse_export_bytes<br/>envelope checks"]
    P --> N["normalize(row)<br/>per tweet"]
    N -->|valid| OK["SourceRecord with item"]
    N -->|broken| Q["quarantined record<br/>(item = None)"]
    OK --> PL["planning.plan<br/>inserted / promoted / unchanged /<br/>duplicate / conflict"]
    Q --> PL
    PL --> S1["Transaction 1: stage + seal<br/>import_runs, import_records,<br/>import_capture_seals"]
    S1 --> S2["Transaction 2: finalize<br/>items, item_revisions,<br/>current observations, FTS,<br/>labels, learning queue"]
```

### 5.2 Parsing and normalization (`ingestion.py`, `contracts.py`)

`contracts.Limits`: `max_bytes` 10 MiB, `max_records` 20 000, `max_depth` 32, `max_array_items` 1 000,
`max_body_bytes` 256 KiB.

`parse_export_bytes(raw, limits)` stops the whole file on: size (`input_too_large`), invalid UTF-8/JSON,
excessive nesting (`_check_depth` before parsing), duplicate keys, NaN/Infinity, no top-level `tweets` list
(`invalid_envelope`), too many records, `count` not equal to `len(tweets)` (`count_mismatch`), a non-object
row, or bad `owner`/`folder`/`generatedAt` types. It returns an `ImportEnvelope` whose `file_digest` is the
SHA-256 of the raw bytes.

`normalize(row, ordinal, limits)` turns each tweet into a `SourceRecord`:

- **Quarantine** (record kept, no item): wrong field or array-element types, a non-digit `id`
  (`invalid_identity`), arrays or body too large, an x.com status URL that disagrees with `id`
  (`identity_url_conflict`).
- **Soft issues** (item kept, outcome `partial`): unknown fields, missing body, invalid timestamps, negative
  metrics (set to None), unsafe URLs (dropped), ambiguous inline URLs, missing reply/quote context, etc.
- `canonical_url` is always `https://x.com/i/web/status/{id}`. Links are merged from structured links, text
  URLs and quoted/retweeted URLs, de-duplicated, each with its `origin`.
- `quality` records `body_state` (`text_present` or `metadata_only`), field states, `possible_truncation`
  and issues.

`NormalizedItemV1.content_digest` hashes the schema version, namespace, external id and the content with
link origins removed (`evidence_content`), so the same evidence observed differently is recognized.

### 5.3 Planning (`planning.py`, no database access)

`plan(envelope, current, observations, pinned)` classifies each record:

| Situation | Effect / outcome |
|---|---|
| Quarantined | `quarantined` |
| Same raw row twice in one file | `duplicate` |
| Identity never seen | `inserted`, revision selected |
| Same evidence as stored | `unchanged`; observation replaced only if `prefer_observation` says the new one is not poorer |
| Incoming contains all stored evidence and more | `promoted` (or `conflict` with `user_selected_revision` if the owner pinned a revision) |
| Stored contains all incoming evidence | `unchanged`, outcome `partial`, issue `poorer_observation` |
| Otherwise | `conflict` with `revision_conflict` |

### 5.4 The import command, step by step (`cli.py`, `storage.py`)

```mermaid
sequenceDiagram
    participant U as Owner
    participant CLI as cli.execute
    participant ING as ingestion
    participant R as LibraryRepository
    U->>CLI: chitragupta import file [--database D] [--commit] [--allow-partial]
    CLI->>ING: read_export(file) → parse + normalize
    alt no --commit, or quarantined rows without --allow-partial
        CLI->>R: preview (read-only, verify + plan)
        R-->>U: summary JSON (status dry_run or refused, exit 2 if refused)
    else --commit
        CLI->>R: migrate()
        CLI->>R: commit_export(envelope)
        R->>R: Tx1 stage records + seal capture
        R->>R: Tx2 re-read sealed capture, plan, write items/revisions/observations, sync search, labels, learning
        R-->>U: summary JSON (inserted/promoted/unchanged/...)
    end
```

Low-level details of `commit_export`:

1. **Replay key** = (owner, collection, adapter, adapter version, normalizer version, file digest). If a
   completed run with this key exists, the stored capture is re-read and compared with the supplied file
   (`staged_capture_mismatch` on any difference) and the stored summary is returned as `replayed`.
2. **Transaction 1 (stage):** inserts `import_runs` (status `staged`) and one `import_records` row per
   record (raw JSON, normalized JSON or NULL, outcome, issues), then `_seal_capture` reads it back and
   inserts `import_capture_seals`. After this commit the input is durable but no item is visible.
3. **Transaction 2 (finalize):** `_capture(require_seal=True)` re-validates every stored row against the
   envelope; the stored rows (not the supplied file) are re-planned; then per record `_record_writes`
   inserts the item and revision if new, updates `items.current_revision_id`, upserts `collection_items`,
   updates the `import_records` row with its effect, and upserts `current_item_observations` (the
   provenance link). In the same transaction, `_sync_learning`, `_sync_organization` and `_sync_library`
   (`search.sync_item`) update derived state. The run becomes `completed`.
4. Database triggers (`run_status_transitions`, sealing and immutability triggers) enforce the same rules
   independently of Python.

The HTTP path is the same code: `POST /api/v1/imports/preview` → `LibraryRepository.preview_import`, and
`POST /api/v1/imports?expected_digest=…` → `commit_import`, which re-parses the bytes and refuses
`upload_changed` if the digest differs from what the preview showed. After a successful HTTP import the
service seeds the taxonomy, enqueues an `organize` job and wakes the organizer.

`chitragupta cleanup-staging` previews, and with `--commit` deletes, this owner's `staged`/`failed` runs
older than 24 hours.

---

## 6. The HTTP API: security, sessions, dispatch

### 6.1 Request path

```mermaid
sequenceDiagram
    participant B as Browser
    participant N as Next.js API route handler
    participant M as SecurityMiddleware
    participant RT as Feature router
    participant S as LocalService
    participant D as Domain module and repository
    B->>N: /api/v1/... (cookie, X-CSRF-Token, Origin)
    N->>M: same path to CHITRAGUPTA_API_ORIGIN (default http://127.0.0.1:8000)<br/>allow-listed headers + X-Forwarded-Host
    M->>M: Host, client IP, Sec-Fetch-Site, Origin, session, CSRF,<br/>rate limit, query allowlist, body type and size
    M->>RT: replayed body
    RT->>S: service(request).call(operation, ...)
    S->>D: read-only snapshot, or write under write_lock + transaction
    D-->>B: JSON, or NDJSON stream for Learn/Ask
```

### 6.2 `SecurityMiddleware` checks, in order

1. `Host` must be in `Settings.hosts` (`127.0.0.1` or `localhost` with the API or frontend port), else 421.
2. `X-Forwarded-Host`, if present, must also be allowed, else 421.
3. The TCP client must be `127.0.0.1`, else 421.
4. `Sec-Fetch-Site: cross-site` → 403. Every non-GET request needs an allowed `Origin` → 403.
5. `HEAD` and `OPTIONS` → 400.
6. Session: `POST /api/v1/session` and `GET /api/v1/health` need no cookie; everything else needs the
   `chitragupta_session` cookie (401). Writes need `X-CSRF-Token` equal to the session's token (403).
7. Rate limits per session: reads 300/60 s, mutations 60/60 s, imports 10/hour; session creation 5/60 s
   (429).
8. Per-path query-string allowlist; unknown or repeated keys → 400.
9. Body: uploads ≤ 10 MiB; JSON bodies ≤ 65 536 bytes and must be `application/json` (415); every other
   request must have an empty body (413). JSON is pre-checked for depth, duplicate keys and non-finite
   numbers. `POST /imports` takes a non-blocking import lock (409 `import_in_progress`).
10. Every response gets `cache-control: private, no-store`, `nosniff`, `no-referrer` and
    `cross-origin-resource-policy: same-origin`.

Errors always use one envelope, `{"error": {"code": "<fixed_code>"}}` (`api/errors.py`); request input is
never echoed. Validation errors become `400 invalid_request` instead of FastAPI's default 422.

### 6.3 Sign-in (launch token)

```mermaid
sequenceDiagram
    participant T as Terminal
    participant U as /unlock page
    participant API as FastAPI
    T->>T: chitragupta serve prints "One-time local launch token: ..."
    U->>API: POST /api/v1/session {launch_token}
    API->>API: Sessions.create: compare_digest, new sid + csrf, launch_token = None
    API-->>U: Set-Cookie chitragupta_session (HttpOnly, SameSite=Strict, Path=/api)<br/>body {authenticated, csrf_token, expires_at}
    U->>API: later requests: cookie + X-CSRF-Token on writes
```

- The launch token is created in `Sessions.__init__` (`secrets.token_urlsafe(32)`) and **works once**:
  `create()` sets it to `None`. Sessions live only in memory, so a restart signs everyone out.
- Expiry: idle 1 800 s, absolute 28 800 s by default (`Settings.idle_seconds`, `absolute_seconds`).
- `DELETE /api/v1/session` signs out.

### 6.4 `LocalService` dispatch (`api/service.py`)

`LocalService` holds `Settings`, `Sessions`, a `write_lock` (RLock), an `import_lock`, an `epoch`
counter, and the runners: `learn` (`LearnRunner`), `organizer`, `github` (`GitHubSync`), `research_ai`,
`ask` (`AskRunner`), `links`, `investigations` and `knowledge` (`api/knowledge_service.Knowledge`).

`_call(request, operation, **args)` in order:

1. `health` → read-only `verify()`; returns `ok` or `migration_required`.
2. The session owner must equal `settings.owner_id`.
3. Learn, library map, GitHub, Ask, connection and AI operations require the local backend.
4. Work that may be slow or call providers happens **before** the write lock: `ask.saved_context`,
   `learn.saved_context`, `_learn_files` (GitHub code reading), connection classify/explain, knowledge
   actions.
5. Reads use a read-only repository snapshot; writes run under `write_lock` in a transaction.
6. `erase_library` increments `epoch` and stops every runner; a `commit_import` whose request epoch is
   older is refused.
7. `SafeError` and `sqlite3.Error` are mapped to API codes by `safe_failure`; uncertain Turso outcomes set
   `remote_stopped`.

On Turso, every call runs under `write_lock` so a request never reconnects after an uncertain mutation.

### 6.5 Endpoint groups (all under `/api/v1`)

| Router | Main endpoints |
|---|---|
| `routes.py` | `/health`, `/session`, `/items`, `/items/{id}` (+ revisions, provenance, annotation, current-revision, removal), `/search`, `/imports/preview`, `/imports`, `/erasure` |
| `learn_routes.py` | `GET/DELETE /items/{id}/learn`, `POST /items/{id}/learn/messages` (stream), `/learn/messages/{id}/continue`, `/stream`, `/stop` |
| `ask_routes.py` | `/ask`, `/ask/conversations/{id}`, `POST /ask/messages` (stream), continue/stream/stop, `/items/{id}/connections` (+ `classify`, `{other}/explain`) |
| `ai_routes.py` | `GET /ai/spending`, `PUT /ai/spending/{feature}` |
| `library_map_routes.py` | `/library-map` (+ `status`, `search`, `review`, `nodes`, `organize`, `decide`, `jobs/{id}/cancel`), `/items/{id}/placements` |
| `organization_routes.py` | `/organization/categories`, `/organization/topics` (create, rename, merge, delete), `/topics/{id}/items`, `/dashboard`, `/items/{id}/related`, `/items/{id}/categories` |
| `github_routes.py` | `/github/status`, `/github/sync`, `/github/repos`, `/github/repos/{id}` |
| `knowledge_routes.py` | `/items/{id}/brief`, `/knowledge` (overview), `/knowledge/neighborhood`, `/knowledge/relations/{a}/{b}`, concepts, feedback, discoveries, `/learning-path` (+ progress, correction, suggestions), citation checks, `/web-search`, concept and pair explanations |
| `research_routes.py` | `/research` (create, list), `/research/{id}` (get, update, delete, close), resources, permissions, fetches, evidence, assessments, report and report versions, suggestions, `report/sarvam`, investigations (start, stop, review) |
| `learning_routes.py` | `/learning` coverage, policy, reconcile, batches, `/items/{id}/cards`, regenerate |
| `lesson_routes.py`, `memory_routes.py`, `draft_routes.py` | Lessons and tutor messages; memory settings and entries; research drafts |

FastAPI's `/docs`, `/redoc` and `/openapi.json` are disabled. The contract is exported offline with
`python -m chitragupta.api.openapi_export web/openapi.json` (`create_app()` with no service), and the
frontend's `schema.gen.ts` is generated from that file.

---

## 7. Library search, labels and topics

### 7.1 Search index (`search.py`)

- Two projections are maintained by **application code** (not triggers): `library_entries` (one row per
  item: revision, FTS rowid, published date, body state, conflict count) and FTS5 `items_fts` with
  columns `body`, `author_label`, `user_title`, `topics`. Private notes are never indexed.
- `sync_item` runs inside the writing transaction after imports, annotation, category, revision and removal
  changes and topic edits. `chitragupta reindex [--check]` rebuilds or checks the projections.
- `literal_query(q)` NFC-normalizes the text, allows ≤ 256 characters and ≤ 8 terms, and turns each term
  into a quoted FTS phrase joined with `AND`.

### 7.2 Listing and search (`library.LibraryRepository.list_items`)

Joins `items` → `library_entries` → optional `item_annotations`, filters by collection membership and
removal, workflow, intent, body state, category, label origin, conflicts and topic. With a query it adds
`items_fts MATCH ?` and orders by `bm25(items_fts)` (up to 500 rows); without one it uses keyset paging by
import or publish date. Page size 1–50.

### 7.3 Effective labels (`organization.py`)

A manual choice (including an explicit empty override) wins; otherwise the suggestion from the item's
**current** knowledge card is used, but only if that card was made from the item's current revision.
`recompute` rewrites `item_effective_categories`, `item_topic_memberships` and `item_effective_intent` in
chunks of 50. Topic rename keeps the old name as an alias; merge and delete support preview and reindex
affected items.

### 7.4 Related items and dashboard (`retrieval.py`)

`related()` lists up to 10 items that share an active topic or the same author handle, ranked by number of
reasons. `dashboard()` returns recent items, category counts, top topics and in-progress items. Neither
uses FTS or embeddings.

---

## 8. Automatic organizer (library map)

### 8.1 High-level

```mermaid
flowchart TB
    W["Organizer.wake()<br/>server start, after import, map read,<br/>topic edit, end of GitHub sync"] --> C{"open job?"}
    C -- "no, but pending items" --> E["enqueue organize job"]
    C -- yes --> J["claim job"]
    E --> J
    J -->|organize| O["embed pending items (batches of 16)<br/>bge-small-en-v1.5, 350-word windows, max 4"]
    O --> K["classifier.decide"]
    K --> P["placed"]
    K --> R["review (3 suggestions)"]
    K --> U["unsorted"]
    J -->|decide, owner-started| D["Sarvam picks among stored candidates<br/>8 posts per call, capped by job budget"]
    C -- "nothing pending" --> I["_index: passage index, graph, topics"]
```

### 8.2 Embedding (`organize/embedder.py`)

- Model `BAAI/bge-small-en-v1.5`, tag `bge-small-en-v1.5@aa8f8b06`, 384 dimensions, a pinned Qdrant ONNX
  snapshot whose 5 files are checked by SHA-256. Directory: `CHITRAGUPTA_MODELS_DIR` or
  `tmp/phase3-models`.
- Telemetry off (`ORT_DISABLE_TELEMETRY=1`), Hugging Face offline.
- `posts(texts)`: query-instructed windows of 350 words, at most 4, summed and re-normalized.
  `passages(texts)`: no prefix (topic prototypes). `query(text)`: prefixed.
- Missing packages or model → `embeddings_unavailable` / `embedding_model_missing`; wrong files →
  `embedding_model_mismatch`.

### 8.3 Placement policy (`organize/classifier.py: decide`)

Constants: `SUGGEST_K = 3`, `CANDIDATE_K = 8`, `MARGIN = 0.05`, `FLOOR = 0.50`, `NEAR = 0.85`,
`MAX_KEYWORD_TOPICS = 2`.

1. If the closest owner/Sarvam-confirmed example has similarity ≥ 0.85, copy its topics (`like_confirmed`).
2. Else accept up to 2 topics from the top 3 by meaning that also have keyword hits
   (`keyword_and_meaning`; keywords are FTS5 phrase matches, or a whole-word regex for repositories).
3. Else accept the best topic if it leads the runner-up by ≥ 0.05 and scores ≥ 0.50 (`clear_meaning`).
4. A subtopic is added only with its own keyword hit.
5. A GitHub link adds the best node in the **GitHub** category (`github_link`).
6. Status: `placed` if any topic was accepted; else `review` if best ≥ 0.50 or any keyword hit; else
   `placed` if only the GitHub node was accepted, otherwise `unsorted`.

Items that already have an accepted manual or Sarvam placement keep it (`keep_owner_decision`).
`store.save_decision` deletes only `origin='auto'` placements and inserts with `ON CONFLICT DO NOTHING`, so
manual placements and rejections are never overwritten.

### 8.4 Jobs, decide step and recovery (`organize/runner.py`, `organize/store.py`)

- Jobs live in `organize_jobs`; one open job per kind. `BATCH = 16`, `CALL_SECONDS = 120`,
  `RETRY_SECONDS = 600`.
- **Decide job** (owner-started `POST /library-map/decide` with `item_limit` 1–200 and `max_micros`):
  batches of up to 8 review items, each offered only its stored top-8 candidates minus rejected nodes;
  output ≤ 2 048 tokens; every call reserved on the shared ledger with feature `organize`; the job stops
  with `job_budget_reached` before exceeding `max_micros`. `decide.parse` drops a post's answer if it picks
  a topic outside its choices or more than 2 topics.
- **Recovery:** job rows persist and `pending()` is based on revision and model, so an interrupted organize
  job continues. A failed automatic organize job blocks automatic retries for 600 s.
- With no job open, the thread runs `_index`: `knowledge.index.run_pending`, `knowledge.graph.run_pending`
  (one batch each, no provider) and, when nothing is pending, `knowledge.topics.refresh`.

### 8.5 Read views (`organize/views.py`)

Tree with rolled-up counts, node pages (`PAGE = 25`; sorts newest, oldest, best match, A–Z, Z–A), review
and unsorted pages, and map search that fuses topic matches, FTS bm25, item-vector similarity (≥ 0.50) and
passage retrieval with reciprocal-rank fusion (k = 60).

---

## 9. GitHub Stars

### 9.1 Sync flow

```mermaid
sequenceDiagram
    participant T as github-sync thread
    participant GH as api.github.com
    participant DB as SQLite
    T->>T: due? (first run, 6 h after success, 30 min after failure, rate-limit reset)
    loop pages of 100 (max 200)
        T->>GH: GET /user/starred (Accept star+json, follow Link rel=next)
        GH-->>T: starred repos
        loop each repo
            T->>DB: upsert items + github_repos (added / updated / restarred / unchanged)
            opt README needed (no revision, or pushed_at changed)
                T->>GH: GET /repos/{full_name}/readme (If-None-Match ETag)
                T->>DB: immutable github_repo_revisions row (digest of metadata + README)
            end
        end
    end
    T->>DB: mark repos not seen this run as unstarred (nothing deleted)
    T->>T: organizer.wake()
```

- **Client (`github/client.py`):** GET only, only `api.github.com`, token from the ignored
  `.env.chitragupta-github-local` (only key `GITHUB_STARS_TOKEN`). Timeouts 10 s connect / 30 s read, body
  ≤ 8 MiB, up to 3 attempts on network/5xx errors, stops when `x-ratelimit-remaining` ≤ 50, honours a
  `retry-after` of ≤ 60 s once. Sync runs cap at 3 000 requests.
- **Storage (`github/store.py`):** repositories are items with `namespace='github'`. README text up to
  200 000 characters. Private repositories are skipped. Unstarred repositories stay in the library, marked
  `starred=0`.
- **Triggers:** server start, every `GET /github/status`, and `POST /github/sync` ("Sync now").

### 9.2 Reading code at an exact commit (`github/inspect.py`)

Used by Learn (and by Research source suggestions) when the question looks like a code question
(`wants_code`: a code-question pattern or a path-like word):

1. Resolve the default branch to one 40-hex commit (`GET /repos/{full_name}/commits/{branch}`).
2. Get the recursive tree for that commit, cached in `github_trees` (≤ 20 000 paths).
3. `choose(paths, question)`: files ≤ 100 000 bytes with a source extension or manifest name; exact path
   mentions first, then scored word matches, then root manifests and entry points; at most 3 files.
4. Fetch each file with `contents/{path}?ref={commit}`; store ≤ 8 000 characters in `github_file_reads`.
5. The Learn client is capped at 5 requests (`MAX_REQUESTS = 2 + MAX_FILES`). Nothing is cloned or run.

---

## 10. Knowledge index and hybrid retrieval

This is the shared search engine used by Learn, Ask, map search and the knowledge features.

### 10.1 What is indexed (`knowledge/index.py`)

`KINDS = ("post", "readme", "evidence", "report", "learn_answer", "library_answer")`:

- current, non-removed posts and README revisions;
- all saved research evidence;
- only the latest **accepted** research report version;
- completed Learn and Ask answers.

Notes, annotations, memories and credentials are never indexed. Each source text is capped at 60 000
characters.

### 10.2 Indexing pipeline

```mermaid
flowchart LR
    P["index.plan<br/>new / changed / other model / stale"] --> RT["read_texts"]
    RT --> CH["chunker.chunk<br/>~1200 chars, max 2000,<br/>heading path kept"]
    CH --> EM["embedder.posts<br/>(if model ready)"]
    EM --> WR["index.write (one transaction)<br/>knowledge_sources, knowledge_passages,<br/>knowledge_fts, passage_vectors"]
```

Batches of 12 sources. If the embedding model is missing, passages are stored for word search only and
re-queued for vectors later. `write()` re-checks that each source is still current before replacing its
rows.

### 10.3 Query (`knowledge/retrieve.py: search`)

Three legs, fused with reciprocal-rank fusion (`RRF_K = 60`, `POOL = 60`, meaning floor `FLOOR = 0.50`):

1. **Words:** `knowledge_fts MATCH` over up to 16 content words joined with `OR`, ordered by bm25, 120
   results.
2. **Passage meaning:** cosine against cached passage vectors, ≥ 0.50, 120 results.
3. **Item meaning:** cosine against the organizer's `item_vectors`, ≥ 0.50, live items only.

Item-level RRF over the three legs, plus 0.001 × passage-level RRF as a tie-break; passages with no item
(evidence, reports, Ask answers) use passage-level RRF. There is no reranker.

### 10.4 Saved context for answers (`knowledge/context.py`)

`candidates` (up to 15, one hit per item) → `graph_expand` (adds up to 3 graph-connected items; any
failure is ignored) → Prism relevance gate (keep P ≥ 0.5) → `select` (labels `L1…`, 1 200-character
excerpts, total character budget).

---

## 11. AI spending: one ledger, three levels of caps

All paid Sarvam calls (chat and Prism) go through one table, `learn_spend`.

```mermaid
flowchart TB
    C["caller wants a model call"] --> R["reserve_micros: worst-case cost<br/>ceil(cost × 1.10) for chat"]
    R --> S1{"shared cap:<br/>≤ ₹100 and < 400 rows?"}
    S1 -- no --> X1["budget_exhausted"]
    S1 -- yes --> S2{"feature cap<br/>(ai_budgets, owner-set)?"}
    S2 -- no --> X2["feature_budget_exhausted"]
    S2 -- yes --> S3{"run cap<br/>(if run_id + run_cap)?"}
    S3 -- no --> X3["run_budget_exhausted"]
    S3 -- yes --> INS["INSERT learn_spend state='reserved'"]
    INS --> CALL["send once (no retries)"]
    CALL --> SET["settle_call exactly once:<br/>reported usage / 0 if not sent / full hold if unknown"]
```

- **Prices (`learn/sarvam.py`):** model `sarvam-105b` at `https://api.sarvam.ai/v1/chat/completions`;
  15 micro-rupees per input token and 60 per output token. Prism (`ai/prism.py`, model `sarvam-prism`,
  `.../v2/systemone`) costs 4 micro-rupees per input token with a 20 % margin.
- **Shared allowance (`learn/conversations.py`):** `BUDGET_CAP_MICROS = 100_000_000` (₹100) and
  `REQUEST_CAP = 400` across every feature.
- **Feature caps (`ai/budgets.py`):** features `learn`, `ask`, `research`, `organize`, `connections`;
  optional `cap_micros` and `request_cap` set through `PUT /ai/spending/{feature}` with a version check.
  Default per-run caps: research and ask ₹1.5 (`1_500_000`).
- **Recovery:** holds of live runs are registered before commit; `LocalService.live_spends()` unions every
  runner's open holds so restart recovery charges only orphaned reservations, at their full worst case.
- **Key file:** `.env.chitragupta-ai-local` (or `CHITRAGUPTA_AI_ENV_FILE`), ≤ 4 096 bytes, regular file,
  no symlink. Learn/Ask/Research refuse to send anything unless it holds `SARVAM_API_KEY`,
  `SARVAM_DATA_RETENTION=none` (`learn_retention_unconfirmed`) and `SARVAM_TRAINING=opted_out`
  (`learn_training_unconfirmed`). The key is re-read on every question and never logged.
- **Sarvam client:** httpx with `retries=0`, `trust_env=False`, no redirects, 10 s connect / 60 s read; HTTP
  400/404/413/422/401/403/429 are classified as "not executed" (charged 0).

---

## 12. Learn (one saved item)

### 12.1 High-level

```mermaid
sequenceDiagram
    participant UI as LearnPanel
    participant API as POST /items/{id}/learn/messages
    participant SVC as LocalService
    participant RUN as LearnRunner
    participant SV as Sarvam
    UI->>API: {text}
    API->>SVC: learn_send
    SVC->>SVC: before lock: code files (repos), saved context (retrieve + Prism gate)
    SVC->>RUN: send() under write_lock: checks, reserve, insert question + streaming answer
    RUN-->>UI: NDJSON "started"
    RUN->>SV: stream chat (low reasoning effort)
    loop deltas
        SV-->>RUN: text
        RUN-->>UI: "delta" (and "ping" every 5 s when idle)
        RUN->>RUN: checkpoint to DB every 3 s
    end
    RUN->>RUN: settle, finish (remove unknown [Ln], count unverified quotes)
    RUN->>SV: Prism citation check (≤ 8 cited sentences)
    RUN-->>UI: "done" {answer, budget}
```

### 12.2 Low-level steps

1. **Before the write lock** (`LocalService._call`, op `learn_send`):
   - `_learn_files` reads up to 3 repository files at an exact commit when the item is a GitHub repository
     and the question looks like a code question (§9.2). Any failure means README-only.
   - `LearnRunner.saved_context`: skipped for "continue" phrases; otherwise retrieves other saved sources
     (§10.4), runs one Prism relevance call (feature `learn`, step `relevance`) and keeps at most 5 items /
     6 000 characters. Any exception returns no context; it never blocks the answer.
2. **Accept the question** (`LearnRunner.send` → `_begin` → `conversations.prepare`, under `write_lock`):
   - setup checks (key file and confirmations), per-call output limit (`SARVAM_PLAN`: starter 4 096,
     pro 16 384, business 128 000, capped at 16 384);
   - question 1–2 000 characters, NFC, no control characters;
   - **post payload:** author, handle, date, text ≤ 24 000 bytes, ≤ 10 links, owner note ≤ 1 000 characters;
     **repository payload:** metadata, README ≤ 12 000 bytes, source files ≤ 8 000 bytes each;
   - `build_context`: system message with instructions, `<saved_post>`/`<saved_repository>` JSON (with `<`
     escaped), optional `<saved_context>` and `<earlier_conversation>`; recent turns in full (≤ 12 turns /
     28 000 bytes), older turns condensed (≤ 8 000 bytes); dropped first if the estimate exceeds 50 000
     tokens;
   - reserve the worst case; insert the user message, an assistant message in state `streaming`, its source
     refs and context rows; at most 2 active answers in the process (`answer_in_progress`).
3. **Answer thread** (`LearnRunner._run`): up to `MAX_CALLS = 4` calls per answer within
   `ANSWER_SECONDS = 480` (each call ≤ 150 s). A clean `length` finish triggers an automatic continuation
   call with the last 12 000 bytes of the answer; repeated text is removed by `join_continuation`. The
   answer is capped at 40 000 characters.
4. **Finish states:** `stop` → `complete`; `length` → `interrupted/output_limit`; content filter, stop by
   owner, time-out → `interrupted` with that reason; no text → `failed`.
5. **Restart:** nothing resumes automatically. The next Learn write runs `recover`, which marks orphaned
   `streaming` answers `interrupted/app_restarted` and charges orphaned holds in full. The owner can press
   **Continue** (or type a continue phrase); a continuation reuses the same file reads and is refused with
   `stale_input` if the item's revision changed.
6. **Streaming transport:** `application/x-ndjson` via `StreamingResponse`, events `started`, `delta`,
   `ping`, `done`. A page that reconnects calls `GET /learn/messages/{id}/stream`, which replays current
   content and follows, or returns one `done` for finished answers.

---

## 13. Ask My Library (whole library)

```mermaid
flowchart TB
    Q["question"] --> RET["retrieve up to 20 passages<br/>(2 per item) + graph expansion"]
    RET --> G["Prism relevance gate<br/>keep P ≥ 0.5, ≤ 10 items, ≤ 12 000 chars"]
    G -->|"gate failed"| SU["refuse: search_unavailable"]
    G -->|"nothing kept"| NM["store fixed answer<br/>'Nothing saved in your library covers this.'<br/>₹0, no model call"]
    G -->|"context kept"| ANS["Sarvam answer with [L1].. labels<br/>(run cap ₹1.5 by default)"]
    NM --> GEN["optional: owner asks again with general=true<br/>(no saved context, 'In general,')"]
    ANS --> CHK["remove unknown labels, count unverified quotes,<br/>Prism citation check"]
```

- `AskRunner` (`ask/runner.py`) subclasses `LearnRunner`; storage is `ask/store.py` (`library_conversations`,
  `library_messages`, `library_message_context`).
- If the relevance check cannot run, `saved_context` returns `None` and `send` refuses with
  `search_unavailable`, so Ask never claims "nothing saved" when it could not look.
- Answers stream and continue exactly like Learn. Each Ask answer has its own run id, so its total cost is
  bounded by the Ask run cap.
- `/items/{id}/connections` (`knowledge/links.py`) lists items close in meaning (cosine ≥ 0.60, up to 8),
  plus shared-topic, same-author and graph links. **Classify** makes one Prism call to type up to 8
  connections; **Explain** makes one 400-token Sarvam call for one pair.

---

## 14. Knowledge graph, connections, explanations, topics, learning path, briefs

### 14.1 Building the graph (`knowledge/graph.py`, no model call)

```mermaid
flowchart LR
    S["post / readme / evidence sources<br/>(new or changed revisions)"] --> E["extract(text)<br/>≤ 24 terms, each with an exact quote"]
    E --> W["write_sources<br/>graph_concepts, graph_mentions, graph_sources"]
    W --> CE["compute_edges<br/>shared concepts + item similarity → assess"]
    CE --> D["discover<br/>≤ 3 per pass, ≤ 10 open"]
```

- **Concepts:** single words, pairs and triples scored deterministically (names, CamelCase and acronyms
  score higher; common English words and boilerplate are excluded). A concept is active when found in
  between 2 and `max(8, 8 % of sources)` sources, not rejected, and not subsumed by a longer phrase.
- **Edges (`assess`):** combine shared-concept evidence with item similarity, for example evidence ≥ 2.4 →
  `strong/shared_concepts`; similarity ≥ 0.80 alone is only `weak/similar`; near-duplicates (similarity
  ≥ 0.93 and term overlap ≥ 0.6) are `strong/duplicate`. Top 8 edges per item, each with up to 4 quote pairs.
- **Discoveries:** strong shared-concept edges with evidence ≥ 1.2 and quotes on both sides; never
  re-proposed for a pair with feedback, an earlier discovery or a Prism judgement; one open discovery per
  item.
- **Feedback (`set_feedback`):** confirm, reject or correct an edge (relation from `builds_on`,
  `alternative_to`, `contradicts`, `same_idea`, `uses`, `related`); reject or relabel a concept. Feedback
  stores both revisions so it can be flagged as outdated, and survives rebuilds.

### 14.2 Paid knowledge actions (all explicit, all on the shared ledger)

| Action | Module | Calls |
|---|---|---|
| Check connection · paid (`POST /knowledge/relations/{a}/{b}`) | `experience.generate` | GraphRAG context (local worker), then 1–4 Sarvam calls: relation (900 tokens), review (100), optional narrower retry and review. Quotes must be verbatim (12–600 chars). Stored in `knowledge_relations`, tied to both revisions and `MODEL_VERSION = "d82-relations-v5"`. |
| Concept / pair explanation | `explain.generate` | One Sarvam call (1 200 tokens), cached by a fingerprint of the input; reading a cached one is free; outdated when inputs change |
| Learning-path suggestions | `learning_path.generate` | One Sarvam call (1 800 tokens); entries that cite no listed source are dropped |
| Save brief | `briefs.generate` | One Sarvam call (600 tokens); only when `CHITRAGUPTA_SAVE_BRIEFS=enabled` and the source has ≥ 48 characters |
| Connection classify / explain | `links.Links` | One Prism call / one 400-token Sarvam call |

### 14.3 Local engines (`knowledge/engines.py`, `engine_worker.py`)

- Runs `python -B engine_worker.py <sys.prefix>/d82-packages` as a subprocess with JSON on stdin/stdout
  (payload ≤ 16 000 000 characters). The packages (`bertopic==0.17.4`, `graphrag==3.3.0`) live in a
  separate `--target` directory and are added to `sys.path` only inside the worker.
- The worker sets offline/telemetry-off environment flags, patches socket functions to raise, and blocks
  imports of optional model back-ends. Its own comment says **"No OS isolation claim"**: unlike the
  research extractor, it has no AppContainer or seccomp sandbox.
- **BERTopic** (`topics.refresh`) clusters precomputed bge-small vectors (no UMAP; HDBSCAN
  `min_cluster_size=3, min_samples=2`) for 12–2 000 documents; topic ids are kept stable across refits;
  results are stored as JSON generations.
- **GraphRAG** `LocalSearchMixedContext.build_context` assembles relation context for the relation check
  and for Learn/Ask graph expansion, with no embedder and no community summaries.

### 14.4 Learning path and briefs

- `learning_path.recommendations` (no model): concepts in ≥ 2 live items, scored by association with
  concepts you marked `learning` or `known`, minus `not_interested`/`not_relevant`, up to 8, each with a
  reason and evidence items. Your marks also feed Learn/Ask as `owner_progress`.
- `briefs.read` (no model): the first passage plus the first usage/example/quick-start passage of the saved
  text, each ≤ 1 200 characters, with an attribution line.

---

## 15. Research

### 15.1 Session lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open: create_session (question, optional K-sources)
    Open --> Open: suggest sources (no fetch)
    Open --> Open: add_resource + set_permissions (per URL)
    Open --> Open: fetch (needs fetch_exact_url, save_evidence)
    Open --> Open: assess claims / save report version
    Open --> Investigating: Research this (one approved, capped run)
    Investigating --> Open: done / stopped / failed
    Open --> Closed: close_session (all permissions revoked)
    Open --> Closed: 24 h expiry
```

### 15.2 Permissions (`research/sessions.py`)

Actions: `disclose_search_query`, `fetch_exact_url`, `disclose_evidence_to_model`, `save_evidence`,
`save_report`. Resource permissions are bound to one resource id and version **and** to the current
question version, and expire with the session or after 24 h. Changing the question makes earlier
permissions inactive. At most 50 resources per session.

### 15.3 Fetching one exact URL (`research/fetch.py`)

1. `parse_target`: `http`/`https` only, default ports only, no credentials, IDNA-encoded host.
2. `validated_address`: resolve once; refuse the whole name if any address is not global unicast
   (loopback, private, link-local, multicast, 6to4, Teredo, …).
3. Connect to the validated address and re-check the peer; TLS ≥ 1.2 with certificate and hostname checks.
4. One GET, no proxy, cookies, retries or redirects. A 3xx becomes a new `redirect` resource (≤ 3 hops)
   that needs its own approval.
5. Only `text/html`, `text/plain`, `application/pdf`; ≤ 2 MiB (8 MiB for PDF); 20 s overall, 10 s connect.

`sessions.run_fetch` runs in three phases: `fetch_prepare` (transaction: permission check, `dispatching`
row), `fetch_dispatch` (network + extraction, no database), `fetch_record` (transaction: re-check
permissions; evidence is saved only if `save_evidence` is still active). The API refuses fetching unless
the server was started with research fetch enabled (`research_fetch_disabled`).

### 15.4 Extraction (`research/extract.py`, `extract_worker.py`)

The parser never runs in the API process:

- **Windows:** a fresh AppContainer with zero capabilities (§17), limits 30 s wall, 20 s CPU, 512 MiB.
- **Linux x86-64:** `sandbox_linux.py` sets rlimits, `no_new_privs` and a seccomp filter that denies
  sockets, exec, fork and file writes; the worker must prove the sandbox in its output.
- **Anything else:** `isolation_unavailable`; there is no in-process fallback.
- Inside: readability-lxml or a standard-library HTML parser, `pypdf` for PDFs (≤ 60 pages or 12 s); text
  ≤ 200 000 characters.

### 15.5 Investigation ("Research this", `research/investigate.py`)

```mermaid
flowchart LR
    PL["plan<br/>(Sarvam JSON, K-sources)"] --> SE["search<br/>arXiv, Crossref, OpenAlex,<br/>Tavily if key + daily/monthly cap"]
    SE --> RK["rank candidates<br/>similarity + source prior + host quality"]
    RK --> RD["read<br/>≤ 2 per host first, sandboxed extraction"]
    RD --> EX["extract learnings<br/>quotes must match the full page"]
    EX --> RF{"reflect:<br/>done? rounds/pages left?"}
    RF -- more --> SE
    RF -- done --> WR["write report"]
    WR --> VE["verify<br/>Prism checks claim/quote pairs"]
    VE --> SV["save new report version"]
```

- **Caps (`Caps`):** searches 0–12 (default 6), pages 1–20 (default 12), rounds 1–3 (default 2), spend up to
  the research run cap (default ₹1.5).
- **Web search (`research/search.py`):** Tavily only with a valid key file, `search_depth "basic"`, counted
  in `web_search_usage` before sending: 40 per day, 800 per month. arXiv calls are spaced ≥ 3.1 s apart.
  Social hosts (x.com, twitter.com, t.co, facebook.com, …) are excluded; only https results are kept.
- **Citations:** each quote (8–600 characters) must be found verbatim (whitespace-insensitive) in the text
  sent; `reports._assess` finally requires `evidence.text[start:end] == quote`. A finding with no surviving
  citation becomes `insufficient`. Prism verification can downgrade `supported` → `qualified` →
  `insufficient`.
- **Report body:** "In short", "Explained", findings with quotes, and "Pages that could not be read".
- **Versioning:** every run appends a `report_versions` row with a manifest of the assessments and evidence
  it used; earlier versions are never edited; a version becomes `stale` when its manifest no longer matches.
  The owner reviews each version once; only the latest accepted version is indexed.
- **From Knowledge:** a research session can be created with up to 8 saved sources (K1, K2…) at exact
  revisions. Every model call re-checks that those revisions are still current and fails with `stale_input`
  otherwise. K-sources are background context only; report citations must point to fetched evidence.

The simpler **Suggest sources** and **Write report with Sarvam** paths (`research/assist.py: ResearchAI`)
store suggestions without fetching, and write reports only from evidence the owner allowed to be disclosed.

---

## 16. Routine learning (cards), lessons, tutor, memory and drafts

This is the Phase 3 queue machinery in `learning/`. It is driven by CLI commands and API endpoints; there
is no schedule.

### 16.1 Card queue (`learning/jobs.py`, `worker.py`)

```mermaid
stateDiagram-v2
    [*] --> queued: reconcile / batch / import sync
    queued --> leased: claim_next (fence + lease)
    leased --> dispatching: begin_dispatch (attempt row + budget reserve committed)
    dispatching --> completed: card valid and citations exact
    dispatching --> completed_limited: card abstained (e.g. metadata only)
    dispatching --> retry_wait: not_sent (attempt < 3)
    dispatching --> uncertain: timeout / rate limited / route mismatch (hold kept, no retry)
    dispatching --> failed: invalid output / refused
    leased --> budget_paused: budget_exhausted
    leased --> approval_paused: no policy / context too large / provider mismatch
    queued --> superseded: revision changed / deleted / policy changed
    queued --> cancelled: removed from library
```

- **Commands:** `learning-status` (read-only coverage buckets), `learning-reconcile --limit N` (queue up to
  1 000 items lacking work for the current policy), `learning-run --max-jobs (≤ 620) --max-seconds (≤ 900)
  --provider fake|openrouter [--work cards|workflows|drafts]`. Local backend only; the database must
  already exist.
- **Policy:** exact fields (provider, currency, prices, margin, token limits, day/batch/session caps, day
  request cap, expiry ≤ 30 days, disclosure and persistence flags). Its `config_hash` includes the provider
  route identity and prompt identity, so changing them supersedes open work.
- **Leases:** 90 s minimum; an expired lease after dispatch becomes `uncertain` and is never re-sent.
  At most 3 attempts; backoff 30 s then 120 s.
- **Cards (`contracts.py`, `cards.py`):** strict JSON (title ≤ 120, ≤ 4 blocks and claims, summary ≤ 600,
  explanation ≤ 1 000, ≤ 5 topics, ≤ 3 categories). Every citation must satisfy
  `text[start:end] == quote`; metadata-only items must produce an abstaining card with the `metadata_only`
  limitation. Publishing supersedes the previous current card and updates labels and search.
- **Budgets (`learning/budgets.py`):** integer micro-units; day, batch and session scopes; a database
  `CHECK(reserved + spent ≤ cap)`.

### 16.2 Providers (`learning/providers.py`, `openrouter.py`)

- Working providers: the offline **fake** provider (an `httpx.MockTransport`, never opens a socket) and an
  OpenAI-compatible adapter for **OpenRouter**. `openrouter.PINNED_ROUTE = None` in the code, so the CLI and
  API refuse OpenRouter (`provider_not_verified`) until a route is pinned.
- A pinned route would send provider preferences `only=[slug]`, `allow_fallbacks=False`,
  `data_collection="deny"`, all `max_price` fields 0; responses with a different upstream, a fallback or a
  non-zero cost are treated as `uncertain`.
- One HTTP attempt per dispatch: `temperature=0`, `response_format=json_object`, 30 s timeout, response
  ≤ 256 KiB, no retries, redirects or proxies.
- `learning/canary.py` and `openrouter_diagnose.py` are fixed-date, request-capped one-off tools for the
  recorded provider checkpoints; they refuse to run on other dates.

### 16.3 Lessons, tutor, memory and drafts

| Feature | Module | Summary |
|---|---|---|
| Lessons | `lessons.py` | 1–8 selected items at their current revisions; sources ≤ 16 000 tokens (never truncated); output sections each labelled `source_supported` (must cite exactly) or `explanatory`; versions, owner-authored versions, progress |
| Tutor | `lessons.py` | Idempotent turns (`turn_key`), actions ask / explain_simply / show_example / go_deeper / practice; last 8 messages plus an extractive summary as context |
| Memory | `memory.py` | Off by default (four flags); inferred interests/preferences from ≥ 3 tutor activities; sensitive topics are skipped; owner can confirm, edit, disable, reject or clear ("clear my memory") |
| Research drafts | `learning/assist.py` | Draft from evidence the owner allowed to disclose; quotes must match; proposals are never adopted automatically |
| Shared queue | `workflows.py` | Same lease/fence/attempt protocol as cards; these kinds run only with the fake provider |

---

## 17. Isolation and sandboxes

| Component | Mechanism | What it can do |
|---|---|---|
| `learning/isolation.py` (Windows) | AppContainer with **zero capabilities**, job object (1 process, memory and CPU limits, kill on close), restricted handle list, no child processes, low integrity; private runtime image with hash-checked Python and packages | No network, reads only its image, writes only its scratch folder. Verified before resuming the process (token must be AppContainer, 0 capabilities, low integrity) |
| `isolation.preflight()` | Runs `isolation_echo_worker.py` once and checks the echoed nonce and token | Gate before OpenRouter activation; the provider HTTP call itself runs in the main process |
| `research/sandbox_linux.py` | rlimits, `PR_SET_NO_NEW_PRIVS`, seccomp filter | No sockets, exec, fork or writes; proof reported and checked |
| `knowledge/engine_worker.py` | Separate interpreter process, offline flags, socket patching | Defence against accidental downloads only; no OS isolation |
| `windows_security.py` | ctypes ACL helpers | Database and folders readable only by the current user, SYSTEM and Administrators |

---

## 18. Frontend (Next.js)

### 18.1 Structure

| Area | Files | Role |
|---|---|---|
| Root layout | `src/app/layout.tsx` | Dynamic rendering (fresh CSP nonce per request), `ApiProvider` + `AppShell`, no indexing |
| CSP | `src/proxy.ts` | Per-request nonce Content-Security-Policy (`default-src 'self'`, no inline styles in production, `frame-ancestors 'none'`); excludes `/api` |
| API transport | `src/app/api/[...path]/route.ts` | Forwards `/api/*` unchanged to `CHITRAGUPTA_API_ORIGIN` (must be `http://127.0.0.1:<port>`); copies only allow-listed headers; adds `X-Forwarded-Host`; 11 MiB body cap; 120 s timeout; network failure → `503 database_unavailable` |
| Security headers | `next.config.ts` | `no-referrer`, `nosniff`, same-origin COOP/CORP, restrictive Permissions-Policy; image hosts allow-list (`pbs.twimg.com`) |
| Client | `src/lib/api/` | `ApiClient` interface; `HttpApiClient` (real); `MockApiClient` (synthetic); `schema.gen.ts` generated from `web/openapi.json` |

**Mock vs real:** `createApiClient()` returns the in-memory `MockApiClient` whenever
`NODE_ENV === "development"` (so `npm run dev` always shows synthetic data, scenario chosen with
`?scenario=`), and `HttpApiClient` in production builds. Production bundles are scanned by the integrated
security test to prove no mock client or fixture sentinel is included.

### 18.2 Pages

| URL | Shows |
|---|---|
| `/` | Home dashboard: topic map, review count, mini concept graph, Ask allowance, GitHub Stars, discoveries, learning path, Continue / Recently added |
| `/library?view=everything\|posts\|stars\|review` | Topic map, full post list with search and filters, starred repositories, review inbox |
| `/home/map/[id]` | One category/topic/subtopic with its posts and editing |
| `/items/[id]` | One saved post: source, brief, card, Learn, Research, connections, concepts, organize panels |
| `/github/[id]` | One starred repository: README, brief, Learn, Research, connections, placements |
| `/knowledge?view=graph\|concepts\|discoveries\|path` | Knowledge graph and related views |
| `/ask` | Ask My Library |
| `/research`, `/research/[id]` | Research sessions and workspace |
| `/lessons`, `/learning`, `/memory`, `/ai-spending` | Lessons, routine learning controls, memory, spending limits |
| `/import` | Upload → preview → commit, import history, GitHub Stars sync |
| `/data-controls` | Image preference, end session, library erasure |
| `/unlock` | Launch-token form |
| `/gallery` | Unlinked test page for the answer renderer |

### 18.3 Streaming answer rendering

1. `LearnPanel.send` / `AskView.send` → `useAnswerStream().run` (`src/lib/answer-stream.ts`).
2. `HttpApiClient.stream` POSTs with `Accept: application/x-ndjson`, splits the body on newlines and passes
   each JSON event to the hook (`started` → insert messages, `delta` → append text, `done` → final answer).
   If the connection drops before `done`, it re-attaches up to 10 times, then reloads.
3. `RichText` (`rich-text.tsx`, lazy-loaded) renders Markdown with raw HTML skipped, an element allowlist
   (no `img`), `rehype-sanitize`, `safeHref` for links (https or internal paths only), citation chips for
   `[L1]`/`[S1]` labels that exist in the answer's context, lazy syntax highlighting, and fenced ```` graph ````
   JSON diagrams validated by `parseGraphSpec` (≤ 50 nodes, 100 edges) and laid out with dagre.

### 18.4 Knowledge graph rendering

`/knowledge` loads `GET /knowledge?limit=400`. The **source neighbourhood** view (`source-neighborhood.tsx`)
draws one item and up to 12 neighbours with Cytoscape (preset circular layout) and offers *Check connection
· paid*, *Reject connection* and *Create Research draft*. The **concept graph** (`concept-graph.tsx`) uses
Cytoscape with the fCoSE layout (seeded for repeatability), community groups and zoom-level label tiers; it
is drawn when `?concept=` is present. The Home mini graph is a hand-written SVG layout.

---

## 19. Docker, container tools and CI

- **Compose (`compose.yaml`):** two hardened containers (read-only filesystem, all capabilities dropped,
  `no-new-privileges`). The frontend shares the backend's network namespace, so Next.js reaches FastAPI at
  `127.0.0.1:8000`; only the frontend port is published, on `127.0.0.1`. Key files are mounted read-only
  into the backend as Compose secrets. The library lives in the `chitragupta-data` volume.
- **Container entry (`container.py`):**

| Command | Behaviour |
|---|---|
| `serve` | Refuses if no library exists, the library lock is held, an unfinished journal/WAL exists, or integrity/schema is not current; then runs `cli.main(["serve", ...])` |
| `check` | Integrity check, foreign keys, migration status and counts (read-only) |
| `backup` | SQLite online backup into a private staging file, integrity check, copy, SHA-256 verify, rename to `chitragupta-<UTC>[-label].sqlite3` |
| `restore NAME` | Under the lock; verifies the copy; keeps the existing library as `.before-restore-<stamp>` |
| `import` | Copies an existing library in only when none exists; verifies byte-for-byte |
| `migrate` | Backup first (`before-migrate`), then `LibraryRepository.migrate()` |
| `new-library` | Creates and migrates a new library only when none exists |

- **CI (`.github/workflows/ci.yml`, pull requests):** offline Python suite with hash-locked dependencies;
  web lint, build, typecheck and OpenAPI type drift; then both images are built and smoke-tested on a new
  synthetic library with empty key files (health 200, unauthenticated 401, wrong Host 421, FastAPI not
  reachable from the host, backup/restore/persistence).

---

## 20. Tests

| Suite | How it runs | What it covers |
|---|---|---|
| Python (`tests/`) | `python -B -m unittest discover -q` with `PYTHONPATH=src` | Ingestion, storage, API contract and security, Hrana/Turso fakes (`tests/hrana_server.py`), learning jobs and isolation, Learn/Ask, knowledge, research, GitHub, container |
| Web mock e2e | `npm run test:e2e` (Next dev on 3100, mock client) | Every route × state × viewport, keyboard, rich-text safety, screenshots |
| Web integrated | `npm run test:integrated` (production Next on 3200 + real API on 8100 over a disposable database) | Session, import flow, learning, lessons, research, Learn streaming against a loopback Sarvam stand-in, library map, GitHub stand-in, knowledge, security headers and bundle scans, erasure |

---

## 21. File index

### 21.1 Core

| File | Purpose |
|---|---|
| `__main__.py` | `python -m chitragupta` entry |
| `cli.py` | Commands `import`, `cleanup-staging`, `migrate`, `reindex`, `serve`, `verify-dev`, `learning-status/-reconcile/-run`; prints JSON, never raw exceptions |
| `config_paths.py` | Paths of key files and the model folder (environment override or repo default) |
| `contracts.py` | `SafeError`, import limits, canonical JSON and digests, `NormalizedItemV1`, `ImportEnvelope`, `ImportSummary` |
| `ingestion.py` | XUtil export parsing and per-tweet normalization |
| `planning.py` | Pure import decision logic |
| `storage.py` | Base repository: safe open, transactions, migrations, staged import, cleanup |
| `library.py` | Library repository: items, annotations, revisions, removal, list/search, HTTP import, erasure, reindex |
| `search.py` | `library_entries` + `items_fts` maintenance and query building |
| `retrieval.py` | Related items and dashboard shelves (no FTS/embeddings) |
| `organization.py` | Categories, topics, aliases, effective labels |
| `taxonomy_seed.py` | Static category → topic → subtopic seed (`ai`, `engineering`, `devops`, `career`, `github`, `business`) |
| `container.py` | Docker entry commands and library lock |
| `dev_database.py` | Dev Turso config loading and backend selection |
| `libsql_compat.py` | Bounded Turso repository adapter |
| `hrana_http.py` | Hrana 3 over HTTP client |
| `windows_security.py` | Private Windows ACLs |
| `dev_verification.py`, `phase3_dev_verification.py`, `phase1b_live.py` | One-off, request-capped Dev database verification harnesses with exclusive receipts under `tmp/` |

### 21.2 API (`api/`)

| File | Purpose |
|---|---|
| `app.py` | `create_app`, router registration, lifespan, OpenAPI contract cleanup |
| `security.py` | `Sessions`, `SecurityMiddleware` |
| `settings.py` | Frozen `Settings` (no I/O, no environment reads) |
| `errors.py` | Error codes → HTTP status, single error envelope |
| `service.py` | `LocalService` operation dispatch, locks, runners |
| `knowledge_service.py` | Knowledge operations dispatch and background runs |
| `routes.py` + `schemas.py` | Core library endpoints and shared Pydantic bases |
| `*_routes.py` / `*_schemas.py` | One pair per feature (ai, ask, draft, github, knowledge, learn, learning, lesson, library_map, memory, organization, research) |
| `openapi_export.py` | Deterministic OpenAPI snapshot writer |

### 21.3 Features

| File | Purpose |
|---|---|
| `learn/sarvam.py` | Sarvam chat client, key file, prices, plan limits |
| `learn/conversations.py` | Learn context, ledger, persistence, continuation, recovery |
| `learn/runner.py` | `LearnRunner`, `Live` stream object, answer thread |
| `ask/runner.py`, `ask/store.py` | Ask My Library runner and storage |
| `ai/budgets.py`, `ai/prism.py`, `ai/runs.py`, `ai/style.py` | Feature caps, Prism judgements, background-run helper, answer format rules |
| `organize/embedder.py`, `classifier.py`, `decide.py`, `store.py`, `runner.py`, `views.py` | Embedding, placement policy, Sarvam decide prompt, storage, organizer thread, read views |
| `github/client.py`, `sync.py`, `store.py`, `inspect.py` | GitHub client, Stars sync, storage, file reading at a commit |
| `knowledge/chunker.py`, `index.py`, `retrieve.py`, `context.py`, `citations.py` | Passage index, hybrid retrieval, answer context, citation checks |
| `knowledge/graph.py`, `links.py`, `explain.py`, `experience.py` | Graph building, connections, explanations, revision-bound relation checks |
| `knowledge/topics.py`, `engines.py`, `engine_worker.py` | BERTopic/GraphRAG worker interface and process |
| `knowledge/learning_path.py`, `briefs.py` | Learning path and save briefs |
| `research/sessions.py`, `fetch.py`, `extract.py`, `extract_worker.py`, `sandbox_linux.py` | Sessions and permissions, exact-URL fetch, isolated extraction |
| `research/search.py`, `assist.py`, `investigate.py`, `reports.py` | Search providers, suggestions and simple reports, investigations, assessments and report versions |
| `learning/contracts.py`, `context.py`, `providers.py`, `openrouter.py` | Output contracts, card request building, provider adapters, OpenRouter route handling |
| `learning/jobs.py`, `worker.py`, `budgets.py`, `cards.py`, `workflows.py` | Card queue, finite worker, budgets, card validation/publishing, shared workflow queue |
| `learning/lessons.py`, `memory.py`, `assist.py` | Lessons and tutor, memory, research drafts |
| `learning/isolation.py`, `isolation_echo_worker.py` | Windows AppContainer isolation |
| `learning/diagnostics.py`, `canary.py`, `openrouter_diagnose.py` | Opt-in content-free diagnostics and fixed-date provider checks |

---

## 22. Observations and unclear points

These were noticed while reading the code. They are recorded as facts about the current code, not as
decisions.

- **Re-signing in:** the launch token is single-use and only created when the service starts. Nothing in
  `api/` issues a new one, so after a session expires the owner must restart `serve` to sign in again.
- **`npm run dev` never reaches the real API:** development mode always uses `MockApiClient`. Testing against
  FastAPI needs a production build (`npm run build && npm start`) or the integrated test setup.
- **Two `safeHref` functions:** `src/lib/safe-href.ts` (https and internal paths only, used for answers) and
  `src/lib/format.ts` (also allows http, used by `item-panels.tsx`).
- **Unused components:** `TeachMe` and `SourceSelector` (`components/source-selector.tsx`) are not imported
  anywhere else in `web/src`.
- **Concept graph visibility:** `/knowledge?view=graph` draws the fCoSE concept graph only when `?concept=`
  is in the URL; otherwise only the source neighbourhood is shown. Whether this is intended is unclear.
- **Error-code list drift:** `api/schemas.ErrorCode` (used in OpenAPI) lacks `web_search_not_configured` and
  `web_search_key_invalid`, which exist in `api/errors.STATUS`.
- **Organizer error mapping:** `learn_training_unconfirmed` is not in `organize/runner.KNOWN_ERRORS`, so a
  decide job failing for that reason would be recorded as `internal_error`.
- **Decide-job resume:** the set of items already tried in a decide job is kept only in memory, so after a
  restart the same review items can be offered again.
- **Paused card runs:** no code was found that re-queues `approval_paused` runs other than batch resume, or
  that resolves `uncertain` runs and their kept holds other than owner erasure.
- **K-sources in Research:** the investigation prompts (`PLAN_INSTRUCTIONS`, `WRITE_INSTRUCTIONS`) do not
  mention the K references; they are sent as `selected_library_sources` context only.
- **Out-of-date docstring:** `research/sessions.py` says no search adapter is configured, which no longer
  matches `research/search.py` and `research/investigate.py`.
- **`import --commit` migrates:** unlike `serve`, the CLI import commit path calls `repository.migrate()`
  before writing.
