# Phase 2 implementation plan (draft): private responsive library

Status: **DRAFT for owner approval. Not approved. Planning only.** Updated 2026-10-18 from the reviewed tree on
`phase1b/libsql-compatibility`. Nothing in this document authorizes
implementation, dependency installation, live database access, or publication. Authoritative sources:
`AGENTS.md`, `README.md`, `docs/mvp1-foundation.md` (Phase 2 section), `docs/data-and-ingestion.md`,
`docs/decisions-and-progress.md` (D-07 and remaining questions), `docs/phase1a.md`, `docs/phase1b-readiness.md`.
Where this plan proposes something those documents do not state, it is labelled **Proposal** or **Assumption**.

## 1. Entry criteria (all required before Phase 2 coding starts)

| # | Criterion | Source | Current state (as documented) |
| --- | --- | --- | --- |
| E1 | Phase 1A final independent closure records every P1 criterion PASS | mvp1-foundation Checkpoint A; phase1a-closure | **PASS:** final Phase 1A reconciliation records independent repair review, private acceptance and owner-executed P1-08 |
| E2 | P1-08 resolved for the accepted final tree (isolated Windows wheel build/test) or explicitly dispositioned by owner | phase1a-closure, decisions D-26/D-32 | **PASS:** owner-executed P1-08 on reviewed HEAD `92e4f7ff43ce` / manifest `3cdc371a…`; see Phase 1A closure evidence |
| E3 | Phase 1B transport plus the accepted repository contract proven offline and independently reviewed | decisions D-24, D-25; phase1b-readiness | **PASS offline:** independent transport/shared-contract review, 24/24 offline checks and Phase 1A closure |
| E4 | Separately approved live D1-01..D1-05 executed on `chitragupta-dev` with synthetic data, including the disposable FTS5 create/query/update/delete/rebuild probe | mvp1-foundation Phase 1B; phase1b-readiness steps 1-6 | Not executed |
| E5 | D1-06 independent compatibility review returns PASS (not "change design"/BLOCKED) | mvp1-foundation: "Phase 2 may not proceed on an assumed compatibility pass" | Not started |
| E6 | Explicit owner approval of Phase 2 scope (this plan or a revision), plus every section 12 decision needed before M1 | AGENTS rule 3; mvp1-foundation "After its own approval" | Not given; D-35/O10 remain proposals |
| E7 | Git rule 7 satisfied: use an approved clean branch; otherwise owner decides how existing work is preserved | AGENTS rule 7 | Must be checked immediately before Phase 2 work; this draft grants no branch operation |

If D1-06 finds FTS5, triggers, deferred FKs or transactions unsupported, Phase 2 search/storage design is blocked
pending review; do not substitute another search service (data-and-ingestion, Turso gate).

The no-live-database UI workflow in sections 5 and 9 applies only **after** E1–E7. It removes live database
dependence from the routine frontend development loop; it does not waive the reviewed Phase 1B compatibility entry
gate or prove API security, persistence, migration or erasure behavior.

## 2. Scope and non-scope

**In scope (exactly mvp1-foundation Phase 2):** migration `0002`; database-free FastAPI/Pydantic contract
declarations with OpenAPI-generated TypeScript types; one typed in-memory mock client; one Next.js App Router +
strict TypeScript + Tailwind responsive desktop/mobile UI; import review (browser upload → preview → commit);
literal FTS search; source/card-ready item detail; manual triage and notes; conflict (revision) selection; erasure;
upload cleanup and owner scoping before browser uploads; learning shown only as "not enabled" with no outputs.

**Out of scope:** Phase 3 tables/jobs/categories/cards/batch runner (`0003`); any AI provider SDK or paid call;
official X API, scraping, link/avatar/media fetching; deep research; scheduling, cron, service workers, deployment,
hosting manifests, CI; non-loopback access; remote real-data writes (dev gate and UI approval do not authorize them);
any access to `chitragupta-personal`; Redux, tRPC, BFF, Next.js route handlers or Server Actions carrying domain
logic, a second ORM or migration history, a design-system framework, analytics or telemetry.

## 3. Existing system facts this plan builds on (verified by reading)

- Package `chitragupta` (Python `>=3.12,<3.13`, `dependencies = []`, optional `phase1b = ["libsql==0.1.11"]`).
  Tests use stdlib `unittest` with an outbound-socket sentinel (`tests/helpers.py`); no pytest.
- `storage.Repository`: local SQLite only, private-file checks, `PRAGMA foreign_keys=ON`, `BEGIN IMMEDIATE`
  transactions, ordered checksummed migrations with Python backfill hooks (`0001a`, `0001b`), `verify()` returns
  `migration_required`, `preview()`, `commit_export()`, `cleanup_staging()`. Every method takes an explicit `owner_id`
  validated by `context_value` (1-128 chars, no control chars). `LibsqlRepository` subclasses it over the bounded
  stdlib Hrana transport (`hrana_http.py`, D-25); the native `libsql` client is never used remotely.
- Current schema (`0001` through `0001g`): `collections`, `items` (`current_revision_id`), immutable `item_revisions`
  (`original_text`, `content_json`, `quality_json`), `import_runs` (status staged/committing/completed/failed),
  `import_records` (outcome/effect/issues), `collection_items` (`user_removed_at`), `current_item_observations`,
  `import_capture_seals`; REPLACE, capture, completed-run, identity/selection and insert/delete guards. D-34 implements
  `0001g` with legacy-state refusal; independent review and local Phase 1A closure PASS. Internal IDs are `uuid4().hex`.
- `content_json` holds `canonical_url`, `author{author,authorName,authorAvatar,authorId}`, `published_at`,
  `language`, `relationships`, `links[{url,comparison_key,origin}]`, `media[{url,kind}]`, `hashtags`, `mentions`.
  `quality_json` holds `body_state` (`text_present`/`metadata_only`), `possible_truncation`, `issues`, etc.
  **Publication time exists only inside JSON**; there is no sortable column.
- `ingestion.read_export(path)` reads a bounded regular file (10 MiB, 20,000 records, depth 32, 256 KiB body) and
  emits fixed `SafeError` codes. There is no bytes entry point.
- `0001b` permits record deletion only via parent-run cascade (`no_delete_sealed_record`); individual
  record/observation deletion is blocked by design.

## 4. Repository layout (Proposal)

```text
src/chitragupta/
  library.py          # owner-scoped read models + validated write ops (annotations, revision selection, erasure)
  search.py           # literal query grammar, FTS sync/rebuild/consistency check
  api/
    __init__.py
    app.py            # create_app(settings) factory; no import-time I/O, no auto-migration
    settings.py       # server-side config: DB path, owner ID, ports, allowed hosts (env, never NEXT_PUBLIC)
    security.py       # Host/Origin/fetch-metadata checks, session store, CSRF, headers, rate limits
    errors.py         # fixed error envelope; overrides FastAPI validation handler (no input echo)
    schemas.py        # Pydantic request/response models (extra="forbid" on requests)
    routes.py         # thin handlers calling library/search/storage; no SQL in handlers
  migrations/0002_library_search.sql   # new; 0001/0001a/0001b untouched
web/                  # Next.js App Router app; own package.json + lockfile; never imports Python/DB
  src/app/, src/components/, src/lib/api/{client.ts, http-client.ts, mock-client.ts, schema.gen.ts}
  src/mocks/{fixtures.ts, scenarios.ts}  # deterministic invented records/responses only
  openapi.json        # committed snapshot exported from create_app()
tests/                # unittest: test_library.py, test_search.py, test_migration_0002.py, test_api_*.py
web/tests/            # browser flows (tool needs approval, section 9)
```

Python API dependencies become a new optional extra (e.g. `api`) with a hash-locked lockfile; core ingestion stays
dependency-free. `.gitignore` already covers `node_modules/`, `.next/`, `coverage/`.

### Contract-first typed mock boundary (Proposal; not implementation approval)

After E1–E7 and dependency/tool approval, Phase 2 begins with request/response/error models and route declarations
that can export OpenAPI without opening a database, migrating, binding a socket or reading credentials. FastAPI
remains the authoritative HTTP contract. The OpenAPI snapshot generates `schema.gen.ts`; generation drift is a
failure. Components depend on one narrow typed `ApiClient` interface:

- `HttpApiClient` performs same-origin `/api/v1` requests with the approved no-store/session/CSRF rules.
- `MockApiClient` returns the same generated success/error types from deterministic in-memory scenarios. It contains
  no SQL, migration, ingestion, authorization or revision-selection implementation and makes no network call.
- Mock state is bounded to the running browser/test process, resets on reload and never uses local/session storage,
  IndexedDB, a service worker, telemetry or real file content. Production builds refuse mock mode; build-output
  scans prove fixture sentinels and mock selectors are absent from the production client bundle.

The invented scenario catalog covers: empty library; ordinary paginated results; metadata-only items; long Unicode,
bidi and instruction-like text; unsafe URL/markup strings rendered inert; conflicts and revision comparison; removed
items; search/no-results; import preview with accepted/partial/quarantined positions; staged/committing/completed
polling; annotation version conflict; erasure preview; and fixed 401/403/409/412/413/422/429/503 responses. IDs,
timestamps and cursors are fixed strings. A second-owner fixture may only produce `404 not_found`; mock coverage is a
UI-state check, not evidence of backend owner isolation.

This permits professional UI development without a live or local database. Actual persistence, owner isolation,
Host/Origin/CSRF, caching, import, search, migration and erasure acceptance still require FastAPI with disposable
local SQLite. No routine UI development or browser screenshot connects to `chitragupta-dev`.

## 5. Migration `0002_library_search` (new, forward-only)

Docs assign `0002` "annotations and derived FTS index with tested synchronization/backfill; conflict resolution
support. Empty DB and populated `0001` upgrade preserve provenance and notes." Proposed contents:

1. **`item_annotations`** (logical model fields): `owner_id`, `item_id` (PK pair; composite FK to `items`),
   `user_title` (NULL or 1-120 chars), `intent_override_set` (0/1) + `intent` (NULL or
   learn/research/try/opportunity/reference; NULL when override unset), `topics_override_set` (0/1) + `topics_json`,
   `workflow_state` (inbox/in_progress/archived, default inbox), `note` (bounded), `updated_at`.
   **Proposal:** add `version INTEGER` for optimistic concurrency (not in logical model). The explicit `*_set`
   flags preserve the documented "cleared intent/empty topics" vs "no override" distinction for Phase 3.
2. **`items_fts`** FTS5 table: UNINDEXED `owner_id`, `item_id`, `revision_id`; indexed `body` (current revision
   `original_text`), `author_label`, `user_title`, `topics` (effective topics = user override only in Phase 2).
   Tokenizer **Proposal:** `unicode61 remove_diacritics 2`, and only if the Phase 1B probe used the same tokenizer
   (the readiness doc does not name one). Generated card prose and private notes are not indexed.
3. **Proposal (not named in docs): `library_entries`** derived projection, PK `(owner_id, item_id)`, composite FK to
   `items`, `revision_id`, `fts_rowid UNIQUE`, `published_at` (nullable text), `body_state`, `conflict_count`.
   Reason: FTS tables cannot carry FKs/uniqueness, and keyset ordering by publication time and filtering by
   `body_state` would otherwise need SQL JSON functions, which docs forbid relying on without engine verification.
4. **Proposal: `revision_selections`** append-only log (`id`, `owner_id`, `item_id`, `previous_revision_id`,
   `selected_revision_id`, `selected_at`), composite FKs to `item_revisions(owner_id,item_id,id)`, UPDATE-blocking
   trigger, REPLACE guard consistent with `0001a`. Records user conflict resolution provenance. The latest event pins
   the item; Phase 2 exposes selecting another revision but no automatic-unpin action. Later imports retain new
   revisions/observations and conflicts but cannot auto-promote over a pinned choice.
5. Indexes: `library_entries(owner_id, published_at, item_id)`, `(owner_id, body_state)`,
   `collection_items(owner_id, collection_id, first_seen_at, item_id)`.
6. Backfill: Python hook in `Repository.migrate()` (same pattern as `0001a`/`0001b`) builds projection + FTS rows for
   every item with a current revision, in the migration transaction; failure rolls back the whole upgrade.

No accepted `0001*` file or checksum changes belong to Phase 2; any approved D-34 `0001g` must already be closed by
Phase 1A. API/web startup never migrates; it calls `verify()` and refuses with
`migration_required`. **Proposal:** explicit CLI `chitragupta migrate --database` and
`chitragupta reindex --database [--check]`. Applying `0002`/FTS to `chitragupta-dev` needs its own access approval
("later schema/client/engine changes rerun affected checks on the dev target with appropriate permission").

## 6. Domain operations (Python, deterministic, owner-scoped)

All operations take a trusted `owner_id` from the request context, use bound parameters, run in one
`BEGIN IMMEDIATE` transaction, and keep FTS/projection in sync **in the same transaction** (application-maintained,
not FTS triggers; FTS triggers were not part of the Phase 1B probe).

| Operation | Rules |
| --- | --- |
| Import finalize hook | `commit_export` updates projection/FTS for each item whose current revision or membership changed. If an item has a user selection event, retain incoming revisions/observations but do not automatically change its current revision. Requires a small change to Phase 1A `storage.py`; the accepted Phase 1A regression suite must stay green. |
| Parse uploaded bytes | **Proposal:** refactor `read_export` into `parse_export_bytes(raw, limits)` + the existing path wrapper, preserving every limit, code and test. Avoids writing request copies to disk. |
| Update annotation | Validate enums/bounds; `If-Match` version; upsert; reindex `user_title`/`topics`. Never touches source rows. |
| Select current revision | Only a revision of the same owner/item; expected current revision must match (409 otherwise); update `items.current_revision_id`, re-select the best compatible completed observation of that revision via `prefer_observation`, append `revision_selections`, and reindex in one transaction. Deferred FK and accepted current-revision guards must pass. This creates/updates the user pin. |
| Remove/restore membership | Set/clear `collection_items.user_removed_at` explicitly; replay never clears it (existing rule). Removed items are excluded from default list/search. |
| Library erasure | Owner-wide only (see decision O5): delete FTS/projection/annotations/selections, delete runs (cascades records, seals, current observations), null `current_revision_id`, delete memberships, revisions, items, collections; verify zero owner rows and `foreign_key_check`. Uses existing cascade paths; no guard changes. |
| Rebuild/check index | Deterministic rebuild from source tables; check reports aggregate mismatch counts only. |

## 7. FastAPI API surface (`/api/v1`, JSON, same origin)

Common rules: owner comes **only** from the server-side session; no endpoint accepts an owner parameter. Other-owner
and nonexistent IDs both return `404 not_found`. Path IDs must match `^[0-9a-f]{32}$`. Every response carries
`Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
`Cross-Origin-Resource-Policy: same-origin`. Errors are `{"error":{"code":"<fixed_code>"}}` only. Lists use opaque
keyset cursors (validated server-side) and `limit` 1-50 (default 25). Mutations require session + CSRF + allowed
Origin. Request bodies: `extra="forbid"`, explicit length bounds.

| Method | Path | Purpose | Validation / notes |
| --- | --- | --- | --- |
| GET | `/health` | Liveness + schema state (`ok`/`migration_required`) | No paths, versions or counts; no session needed |
| GET | `/session` | Session state + CSRF token | 401 if none |
| POST | `/session` | Establish loopback session (mechanism: decision O1) | Rate-limited; fixed failure code |
| DELETE | `/session` | End session | CSRF |
| GET | `/items` | Library list | Filters: `collection`, `workflow`, `intent` (incl. `unset`), `body_state`, `has_conflict`, `topic`, `include_removed`; `sort` = `imported_desc` (`first_seen_at`,id) or `published_desc` (unknown dates last, then id) |
| GET | `/items/{id}` | Detail: current text, author label, published/export/import times as separate fields, links/media as references, quality flags/issue codes, annotation, conflict count, `learning: {"state":"not_enabled"}` | Text returned as plain strings; no HTML |
| GET | `/items/{id}/revisions` | Revision list: id, created_at, schema version, is_current, is_selected_by_user | Owner+item scoped |
| GET | `/items/{id}/revisions/{rid}` | One immutable revision for comparison | 404 if not same owner/item |
| GET | `/items/{id}/provenance` | Observations: run id, ordinal, adapter/normalizer versions, run completion, outcome/effect, issue codes, link capture origins, captured metrics labelled as observations | **Never** returns `raw_json`/envelope |
| PUT | `/items/{id}/annotation` | Upsert triage/note | `If-Match` version → 412 `version_mismatch`; bounds per section 8 |
| POST | `/items/{id}/current-revision` | Resolve conflict | Body `{revision_id, expected_current_revision_id}`; 409 `revision_changed` |
| POST / DELETE | `/items/{id}/removal` | Remove from / restore to collection | CSRF; idempotent |
| GET | `/search` | Literal FTS search with the `/items` filters | `q` required; grammar section 8; 400 `invalid_search_query` |
| POST | `/imports/preview` | Dry-run of uploaded file: aggregate summary + per-ordinal outcome/effect/issue codes + `file_digest` | Body ≤ 10 MiB; read-only DB connection; no persistence |
| POST | `/imports` | Commit uploaded file | `expected_digest` must equal computed digest (409 `upload_changed`); `allow_partial` default false (`refused` summary otherwise); one concurrent import per owner (409 `import_in_progress`) |
| GET | `/imports` | Run history: status, counts, timestamps | Paginated |
| GET | `/imports/{run_id}` | Run summary + paginated record outcomes (ordinal, outcome, effect, issue codes, item id) | No raw content |
| GET | `/erasure` | Aggregate counts that erasure would remove | |
| POST | `/erasure` | Owner-wide library erasure | CSRF + exact typed confirmation phrase; returns aggregate counts |

Fixed codes (non-exhaustive): `unauthenticated` 401, `csrf_failed`/`origin_rejected` 403, `host_rejected` 421,
`not_found` 404, `invalid_request` 400, `version_mismatch` 412, `revision_changed`/`upload_changed`/
`import_in_progress` 409, `payload_too_large` 413, `unsupported_media_type` 415, `rate_limited` 429,
`migration_required`/`database_unavailable` 503, `internal_error` 500, plus existing ingestion `SafeError` codes
(e.g. `invalid_json`, `count_mismatch`, `input_too_large`) as 422. **Assumption to verify against the pinned
version:** FastAPI's default 422 body echoes request input, so the validation handler must be overridden.

Upload design (**Proposal**): the browser sends the file as the raw request body (`application/json`), not multipart,
so no multipart parser or spooled temp file is needed. The server reads at most 10 MiB + 1 byte, parses in memory,
and retains nothing between preview and commit; the browser keeps the `File` object in memory and re-sends it with the
preview digest. Expired staging cleanup stays the existing CLI command (no new endpoint).

## 8. Search and input bounds

- Literal grammar: NFC-normalize, reject control characters, ≤ 256 chars, ≤ 8 whitespace-separated terms; each term
  becomes an FTS5 string literal with `"` doubled; terms joined by implicit AND. No operators, column filters,
  `NEAR`, or prefix syntax from users. `topic` filter is built server-side as a quoted column phrase on `topics`.
- Query: `items_fts MATCH ?` joined to `library_entries` and `items` on owner and **`revision_id = current_revision_id`**
  and to non-removed `collection_items`, so stale, deleted, removed or cross-owner rows cannot surface (P2-02).
- Ranking `bm25()` then `item_id`; keyset cursor over (rank, item_id); cap 500 results. No `highlight()`/`snippet()`
  markup is returned; UI shows escaped plain text. `LIKE` is never presented as FTS.
- Proposed bounds: title ≤ 120, note ≤ 4,000, topics ≤ 10 × ≤ 40 chars (vocabulary itself is decision O7).

## 9. Next.js UI (professional responsive desktop/mobile)

The UI is mobile-first without treating desktop as a stretched phone layout. Use one small token layer (CSS custom
properties consumed by Tailwind) for neutral surfaces, one restrained accent, typography, spacing, radii, borders,
focus and status colors. Use local/system fonts, semantic HTML and reusable primitives owned by the application; no
component framework, remote font, third-party avatar/media or decorative animation dependency. Initial scope is one
well-tested light theme; dark mode is outside Phase 2 unless separately approved.

Responsive shell:

- **360/390 px mobile:** single content column, compact sticky header, four-destination bottom navigation, filter
  sheet/drawer, full-width primary actions and cards. Long content never forces horizontal scrolling.
- **768 px tablet:** persistent header/navigation where space permits, two-column summary/detail regions, and filter
  controls that do not obscure results.
- **1024/1440 px desktop:** 240 px left navigation, optional 280 px library filter rail, bounded readable main
  content, denser result rows and two-column item detail/provenance. Keyboard order follows the visual layout.

Views (Library, Import, compact Learning status, item detail and data controls):

| Route | Content |
| --- | --- |
| `/` Library | Search box, mobile filter sheet/desktop filter rail, count/status summary, and card rows on mobile/dense rows on desktop (author label, date or "unknown date", escaped excerpt, metadata-only/conflict/intent/workflow badges). "Load more" uses keyset paging with a 200-rendered-item cap, then asks the user to refine. |
| `/items/[id]` | Expandable source text (`white-space: pre-wrap`, `dir="auto"`, bidi isolation), links list, media as links only, provenance drawer/panel, revisions/conflict selector, triage + note form, card region showing "Learning not enabled". Desktop uses content + evidence columns; mobile preserves the same reading order in one column. |
| `/import` | File picker (size checked client-side and server-side), preview summary with exclusive outcome buckets and overlapping quality counters, explicit commit with partial-import toggle, run history |
| `/learning` | Static "not enabled" status; no counts implying AI work |
| `/data` (Proposal) | Erasure preview + typed confirmation |

Every view has designed initial loading, incremental loading, empty, no-results, recoverable error, permission error
and unavailable-service states. Status changes use polite live regions; destructive confirmation receives focus and
returns it on cancel. Controls have practical 44 px targets, visible keyboard focus and WCAG 2.2 AA contrast.
Motion is optional, short and disabled for `prefers-reduced-motion`.

Rules (from mvp1-foundation): production client components fetch `/api/v1` with `cache: "no-store"` and
`credentials: "same-origin"`; no private data in SSR, static build, `generateStaticParams`, prefetch
(`prefetch={false}` on private links), browser storage, URL fragments, logs or telemetry; no `NEXT_PUBLIC_*`
secrets (Proposal: no `NEXT_PUBLIC_*` variables at all). React built-in state only; bounded polling only while a run is
`staged`/`committing` (Proposal: ≥ 2 s interval, ≤ 60 polls, paused when tab hidden). Outbound links: http(s) only
(server already filters), `rel="noopener noreferrer nofollow"`, `referrerPolicy="no-referrer"`, visible HTTP
transport indicator, wrapped long URLs. No `dangerouslySetInnerHTML`. No third-party avatars/media/fonts; local
assets only. Mock-mode components use the injected typed client and issue no fetch. Routing: Next.js serves the shell
and rewrites `/api/*` to FastAPI on loopback (exact build routing is decision O3).

## 10. Security controls

| Control | Design | Evidence |
| --- | --- | --- |
| Loopback only | FastAPI and Next bind `127.0.0.1`; app refuses non-loopback bind config | Startup test |
| Host allowlist | Exact `localhost:<port>`/`127.0.0.1:<port>`; forwarded headers trusted only from the configured Next proxy | DNS-rebinding style Host tests, direct and routed |
| Origin / fetch metadata | Mutations require allowed `Origin`; reject `Sec-Fetch-Site: cross-site` | Negative tests per mutating route |
| CORS | No CORS middleware; no `Access-Control-*` headers | Preflight test |
| CSRF | Server-side synchronizer token in `X-CSRF-Token` + Origin check + `SameSite=Strict` | Missing/wrong/cross-session token tests |
| Session cookie | HttpOnly, SameSite=Strict, Path=/api, server-side in-memory store (Proposal), idle + absolute expiry; `Secure`/`__Host-` on loopback HTTP only if target browsers accept it (Assumption; else documented exception) | Cookie attribute tests |
| CSP etc. (Next) | `default-src 'self'`; `script-src 'self'` + nonce or hashes per pinned Next version; `img-src 'self' data:`; `connect-src 'self'`; `object-src 'none'`; `base-uri 'none'`; `frame-ancestors 'none'`; `form-action 'self'`; no-referrer | Header test on built app; violation check in browser flows |
| Rate limits (Proposal) | In-process per session: session bootstrap 5/min, imports 10/h and 1 concurrent, mutations 60/min, reads 300/min | 429 tests |
| Input bounds | Section 8 bounds; 10 MiB verified at every hop (Next rewrite and FastAPI) | Exact and one-over tests through both hops |
| Untrusted content | Plain-text rendering; adversarial invented fixtures with HTML/script, `javascript:` URLs, bidi controls, instruction-like text | Browser + API tests |
| Diagnostics | Fixed codes; access logs disabled or route-template-only (no query strings, IDs, bodies); sentinel scan of captured logs | Log-capture tests |
| Owner isolation | Two-owner fixtures for every endpoint incl. search, provenance, erasure | Negative tests (P2-05) |

## 11. Test plan per layer

| Layer | Tooling | Coverage |
| --- | --- | --- |
| Migration | `unittest`, temp SQLite | Fresh `0001→0002`; populated upgrade with metadata-only, conflict, removed, two-owner rows; injected backfill failure rollback; checksum/ledger preserved; `0001*` blobs unchanged (P2-03) |
| Domain/search | `unittest` | Annotation tri-state, version conflicts, revision selection + observation reselection, FTS sync on finalize/annotation/selection/removal/erasure, rebuild == incremental, grammar fuzz of operator strings, stale/cross-owner exclusion (P2-02 synthetic part, P2-03) |
| API | `unittest` + FastAPI `TestClient` (needs `httpx`; **approval**) under the socket sentinel (Assumption: in-process transport opens no socket) | Every route: auth, CSRF, Host/Origin, owner isolation, bounds, fixed error bodies, cache headers, log redaction (P2-05) |
| Contract/mock | Database-free Python exporter writes `openapi.json`; approved TS generator (e.g. `openapi-typescript`, **approval**) regenerates `schema.gen.ts`; drift = byte difference. Type-check every mock scenario/client method against generated success/error types; mock-mode fetch/socket sentinel must observe zero calls. | P2-06; UI development requires no DB |
| Frontend static | `tsc --noEmit` (strict), `next build`; linter optional (**approval**) with no-danger rule | P2-06; build-output scan for synthetic sentinels and env names (P2-05) |
| Mock browser | Playwright or equivalent + axe (**approval**, includes browser binary availability/download decision) with the in-memory client and invented scenarios | Responsive/state coverage at 360/390/768/1024/1440: no horizontal overflow, 44 px targets, keyboard/focus order, AA contrast, reduced motion, inert hostile text/URLs and deterministic screenshots. Does not count as P2-05 backend security evidence. |
| Integrated browser | Same approved runner against loopback Next/FastAPI and disposable local SQLite | P2-01 flow; P2-04 responsive checks; P2-05 session/CSRF/Host/Origin/cache/link and upload-hop checks. No live DB. |
| Private acceptance | Separate owner approval; aggregate-only, outbound denied, disposable local DB | P2-02: 618 text-bearing items indexable, 2 placeholders visible by metadata |

Full offline Python suite (`C:\task\chitragupta\.venv\Scripts\python.exe -B -m unittest discover -q`, with
`PYTHONPATH=src`) must remain green; record run/pass/fail/skip/error counts each milestone.

## 12. Open decisions requiring owner approval

| ID | Decision | Default / proposal | Needed before |
| --- | --- | --- | --- |
| O1 | Loopback session bootstrap (no auth vendor is approved; docs keep the maintained auth solution open until non-loopback use) | Proposal: one-time random launch token shown in the server terminal, exchanged at `POST /session`; alternative: implicit loopback session (weaker on shared machines) | Before M4 |
| O2 | Python API stack and pins | FastAPI + Starlette + Pydantic + uvicorn (+ httpx for tests); exact versions with full hash-locked transitive closure in a new lockfile, installed only into `.venv` with `--require-hashes --no-deps` | Before M1 |
| O3 | Node/Next.js/TypeScript/Tailwind versions, package manager, build routing | Procedure: Node = current Active LTS supported by chosen Next major; Next = latest stable minor released ≥ 4 weeks earlier with no open advisory; TS/Tailwind within Next's supported range; `save-exact`, single committed lockfile, `npm ci` only, `engines` pinned, install scripts reviewed; routing = Next rewrite (docs default) vs static export served by FastAPI | Before contract/UI scaffold |
| O4 | Test/type tools: TS generator, browser runner/binary, axe, linter | Approve individually with exact pins and any required download/cache procedure | Before generation or browser testing |
| O5 | Erasure granularity | Owner-wide library erasure now; item-level erasure needs the "separately reviewed erasure design" (conflicts with `0001b` seal guards) | Before M2 mock UX and M3 schema |
| O6 | User revision choice vs later automatic promotion | Proposal: a user-selected revision pins selection; later additive observations are retained but flagged, never auto-promoted. Requires change to Phase 1A planning code | Before M2 mock UX and M3 schema |
| O7 | Topic vocabulary / manual-override UX | Docs default: five intents plus unset, small editable topics | Before M2 mock UX and M3 schema |
| O8 | Private local acceptance for P2-02 | Separate approval like P1-01/P1-02 | M6 |
| O9 | `0002`/FTS validation on `chitragupta-dev` | Separate access approval after local pass | Before any remote use |
| O10 | Contract-first typed mock workflow (D-35) | Proposal: database-free OpenAPI export; generated types are authoritative; in-memory mock client only; production build refuses mock mode and contains no fixture sentinels | Before Phase 2 M1 |

## 13. Proposed additions requiring owner approval (not in the docs)

`library_entries` and `revision_selections` tables; annotation `version`; `migrate`/`reindex` CLI subcommands;
bytes-based ingestion entry; raw-body upload contract; in-memory session store; numeric rate limits; rendered-list
cap and polling bounds; database-free OpenAPI export and typed mock client; professional 360–1440 px responsive
shell; performance budgets (none are defined in docs; Proposal: list/search API p95 < 300 ms on a 620-item local
DB, first-load JS budget agreed after O3); WCAG 2.2 AA; an optional mid-phase independent API/security review.

## 14. Milestones (each ends with focused + full tests, self-review labelled as such, doc/handover update)

| M | Slice | Acceptance mapping | Checkpoint |
| --- | --- | --- | --- |
| M0 | E1–E7 all pass; O1–O7/O10 and exact dependency/tool pins approved; installs use only the approved reproducible procedure | Entry E1-E7 | Owner approval; otherwise no Phase 2 work |
| M1 | Database-free FastAPI schemas/routes, OpenAPI snapshot, generated TypeScript, `ApiClient`, deterministic mock scenarios and contract-drift/zero-network tests | P2-06 contract foundation | Self-review; no DB required |
| M2 | Responsive shell and all Library/Search/Detail/Import/Triage/Conflict/Removal/Erasure/Learning-not-enabled states against mocks; 360–1440 px accessibility/browser evidence | P2-04; UI portion of P2-01 | UX self-review; no DB required |
| M3 | `0002`, `library.py`, `search.py`, user revision pin, finalize hook, bytes parser, CLI migrate/reindex; populated local upgrade/rebuild tests | P2-02 synthetic, P2-03 | Self-review |
| M4 | FastAPI settings/security/session/errors and all read/mutation/import/erasure routes; OpenAPI remains byte-stable; direct API security tests | P2-01 API path, P2-05, P2-06 | **Independent API/security review** |
| M5 | Integrate `HttpApiClient` through loopback Next→FastAPI→disposable SQLite; upload-hop bounds, complete browser flow, build/log/privacy/mock-leak scans | P2-01, P2-04, P2-05, P2-06 | Self-review plus M4 finding closure |
| M6 | Private local P2-02 acceptance only if O8 is separately approved; final docs/status and exact evidence | P2-02, P2-06 | **Independent UX/security/data review** (required; ends Phase 2) |

Per CLAUDE.md, a fix failing three times or needing scope beyond approval stops work for a report.

## 15. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| FTS/projection drift from source | Same-transaction sync, rebuild==incremental tests, `reindex --check`, current-revision join in every query |
| Next.js caching/prefetch leaks private data | Client-only private fetches, `no-store`, prefetch off, build-output sentinel scan, no SSR of private data |
| Framework error/log echo of input | Overridden validation handler, disabled access logs, log-capture sentinel tests |
| Upload limit mismatch across hops | Exact/one-over tests through Next rewrite and direct FastAPI |
| Conflict selection breaks Phase 1A invariants | Deferred-FK test, observation reselection test, O6 decision, full Phase 1A regression suite |
| Typed mocks drift from FastAPI or conceal security failures | Generate both clients from one OpenAPI snapshot, fail on drift, keep mocks free of domain/security logic, and require integrated local-SQLite/API/browser acceptance before P2 PASS |
| Mock fixtures leak into production or persist private-like data | Invented deterministic values only, production build refuses mock mode, scan bundles for fixture sentinels, and use no browser storage/service worker |
| Erased data persists in SQLite free pages/WAL or backups | Document; Proposal: local `VACUUM` + WAL checkpoint after erasure (local only, never on Turso); backup expiry stays open (decisions) |
| Weak loopback trust on shared hosts | O1 launch token, Host allowlist, CSRF |
| Supply-chain risk from Node/Python additions | Exact pins, lockfiles with integrity, approval per package, no install scripts without review |
| Turso FTS behaviour differs from local | Phase 2 remains local-only; O9 separate dev rerun |

## 16. What this plan does NOT authorize

Starting Phase 2 or any milestone; installing Python or Node packages or browsers; creating environments; running the
private export; any Turso access including `chitragupta-dev`; any access to `chitragupta-personal`; Phase 3 work,
provider SDKs or paid calls; X API or link fetching; deep research; deployment, hosting, scheduling, CI;
non-loopback exposure; `git add/commit/push/merge/reset/stash`, branch creation on a dirty tree, PRs; editing
accepted `0001*` migrations; creating contracts, mocks, fixtures, UI or dependencies before E1–E7 and explicit Phase
2 approval; weakening any Phase 1A/1B guard or acceptance criterion. This plan's no-live-DB UI approach is a future
development method, not present implementation or permission.
