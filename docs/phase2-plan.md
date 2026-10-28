# Phase 2 implementation plan: private responsive library

**Current status (2026-10-27): CLOSED / PASS by owner decision D-63.** The owner accepts D-62 evidence and the recorded operating limits. Owner-attested real-use acceptance disposes the remaining closure/O8 gate without claiming an agent-run private P2-02 count report or requiring a repeat import. A5's bounded Dev evidence is retained; D-65 governs future task-scoped access. D-64 approves the expanded Phase 3 programme, not its implementation; D-67 refines D-66 to one comprehensive 3A–3D plan, one owner review/approval and continuous autonomous execution through its included milestones. See the [canonical handover](decisions-and-progress.md) and [AGENTS.md](../AGENTS.md).

The original plan, dated status and milestone gates below are preserved as history with amendments. Completed Phase 2 gates are not new approval prompts. No installs, private data, provider calls, Phase 3 coding or Phase 4 operations are authorized by this closure.

### Historical plan status (through D-59)

Status: **APPROVED by the owner on 2026-10-18 (D-48); amended by the owner-approved UI amendment A1 on 2026-10-19
(D-55, [section 17](#17-amendment-a1-d-55-warm-editorial-ui-and-saved-post-images)).** Implementation status as of
2026-10-19: M0–M4 are committed on `phase2/private-library` (`8aca9f9`); the owner reports the independent M4 R1b
acceptance as PASS, so M4 is closed (D-56). M5 integration and the A1 changes are implemented; the owner settled the
M5 checkpoint with amendment A2 (D-57, [section 18](#18-amendment-a2-d-57-m5-checkpoint-decisions)), and the result has
self-review PASS (2026-10-20). A non-author M6 readiness review then found two defects (F1 erasure residue in the FTS5
index, F2 rowid-REPLACE on evidence tables). The owner removed mandatory independent review (amendment A3, D-58,
[section 19](#19-amendment-a3-d-58-self-review-replaces-independent-review-gates)); both repairs have self-review PASS
(D-59). Next: the owner's local check, O8, then the M6 self-review and the owner's Phase 2 closure decision.
See [M5 evidence](phase2-m5-verification.md), [M3/M4 evidence](phase2-m34-verification.md), the
[canonical handover](decisions-and-progress.md) and the [local walkthrough](phase2-m2-manual-verification.md).
Approval covers milestones M1–M6 in the order and with the checkpoints of
section 14 once M0 closes. It does **not** authorize installing packages or downloading browsers before the exact M0
pin approval, O8 private acceptance, O9 remote validation, any live database access, Phase 3, publication or
deployment. Authoritative sources: `AGENTS.md`, `README.md`, `docs/mvp1-foundation.md` (Phase 2 section),
`docs/data-and-ingestion.md`, `docs/decisions-and-progress.md` (D-07, D-35, D-48, D-49), `docs/phase1a.md`,
`docs/phase1b-readiness.md`.

Labels: **Approved** marks a decision recorded in D-48. Other in-scope details still labelled **Proposal** are part of
the approved default design, for example the section 4 layout, the `/data` route, no `NEXT_PUBLIC_*` variables and the
local `VACUUM`/WAL checkpoint after erasure. Agents follow them without asking again; changing one is a plan amendment
that the owner approves. An **Assumption** must be verified against the pinned version before it is relied on.

## 1. Entry criteria (historical Phase 2 entry record)

Reconciled on 2026-10-18 against Git state and recorded evidence. No tests were rerun for this reconciliation.

| # | Criterion | Source | State and evidence |
| --- | --- | --- | --- |
| E1 | Phase 1A final independent closure records every P1 criterion PASS | mvp1-foundation Checkpoint A; phase1a-closure | **PASS:** independent D-33/D-34 review, private P1-01/P1-02 acceptance and owner-executed P1-08 ([closure](phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18)) |
| E2 | P1-08 resolved for the accepted final tree (isolated Windows wheel build/test) or explicitly dispositioned by owner | phase1a-closure, decisions D-26/D-32 | **PASS:** owner-executed P1-08 on reviewed HEAD `92e4f7ff43ce` / manifest `3cdc371a…`; installed suite 133/131/two expected skips |
| E3 | Phase 1B transport plus the accepted repository contract proven offline and independently reviewed | decisions D-24, D-25; phase1b-readiness | **PASS offline:** independent transport/shared-contract review, 24/24 offline checks and Phase 1A closure; D-40 batching independently reviewed (D-42) |
| E4 | Separately approved live D1-01..D1-05 executed on `chitragupta-dev` with synthetic data, including the disposable FTS5 create/query/update/delete/rebuild probe | mvp1-foundation Phase 1B; phase1b-readiness steps 1-6 | **PASS:** owner-executed synthetic run reached `cleaned` with 165/397 requests and all 11 sessions passed (D-46). The `fts5_probe` session created, queried, updated, deleted, rebuilt and integrity-checked a disposable table, then left 0 objects |
| E5 | D1-06 independent compatibility review returns PASS (not "change design"/BLOCKED) | mvp1-foundation: "Phase 2 may not proceed on an assumed compatibility pass" | **PASS:** independent D1-06 review ([D-47](phase1b-readiness.md#independent-d1-06-acceptance-review-2026-10-18-d-47)). Code provenance and token scope are owner-attested. D-45 stays a waiver, not an independent pass |
| E6 | Explicit owner approval of Phase 2 scope (this plan or a revision), plus every section 12 decision needed before M1 | AGENTS rule 3; mvp1-foundation "After its own approval" | **PASS (D-48):** plan, O1–O7, O10 and section 13 approved; D-42 accepted as a bounded limitation. O8/O9 stay separately gated and are not needed before M6 or remote use |
| E7 | Git rule 7 satisfied: use an approved clean branch; otherwise owner decides how existing work is preserved | AGENTS rule 7 | **OPEN:** `main` was clean at `b9c33c0` (PR #5 merged) before this documentation update. These edits leave tracked files modified, so branch creation waits for the owner to decide how they are preserved (section 14, M0) |

D1-06 found FTS5, triggers, deferred FKs and transactions usable for the probed shapes. Phase 2 stays local-only, so
any later difference between local and remote FTS behavior is an O9 matter. Do not substitute another search service
(data-and-ingestion, Turso gate).

**D-42 disposition (Approved, bounded):** the owner accepts that a remote re-import whose incoming items are much
smaller than the stored state fails closed and never finalizes on the Hrana path. It writes nothing partial, and no
Phase 2 path uses the remote adapter. Revisit before any remote real-data import, O9 or Phase 4. The D-47 not-live-tested
paths stay open and are not accepted by this.

The no-live-database UI workflow in sections 5 and 9 applies only **after** M0. It removes live database
dependence from the routine frontend development loop; it does not prove API security, persistence, migration or
erasure behavior.

## 2. Scope and non-scope

**In scope (exactly mvp1-foundation Phase 2):** migration `0002`; database-free FastAPI/Pydantic contract
declarations with OpenAPI-generated TypeScript types; one typed in-memory mock client; one Next.js App Router +
strict TypeScript + Tailwind responsive desktop/mobile UI; import review (browser upload → preview → commit);
literal FTS search; source/card-ready item detail; manual triage and notes; conflict (revision) selection; erasure;
upload cleanup and owner scoping before browser uploads; learning shown only as "not enabled" with no outputs.

**Out of scope:** Phase 3 tables/jobs/categories/cards/batch runner (`0003`); any AI provider SDK or paid call;
official X API, scraping, link/avatar fetching and any server-side media fetching, proxying or storage (A1 only lets
the browser display allowlisted post images directly, section 17); deep research; scheduling, cron, service workers, deployment,
hosting manifests, CI; non-loopback access; remote real-data writes (dev gate and UI approval do not authorize them);
any access to `chitragupta-personal`; Redux, tRPC, BFF, Next.js route handlers or Server Actions carrying domain
logic, a second ORM or migration history, a design-system framework, analytics or telemetry.

## 3. Existing system facts at plan entry (historical, verified by reading)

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
  src/mocks/{synthetic620.gen.json, scenarios.ts}  # generated invented dataset (section 9.2) + typed responses
  openapi.json        # committed snapshot exported from create_app()
tests/                # unittest: test_library.py, test_search.py, test_migration_0002.py, test_api_*.py
  synthetic620.py     # stdlib seeded generator: XUtil export + mock dataset; drift-checked
web/tests/            # Playwright flows, axe checks and screenshot baselines (section 9.1; pinned at M0)
```

Python API dependencies become a new optional extra (e.g. `api`) with a hash-locked lockfile; core ingestion stays
dependency-free. `.gitignore` already covers `node_modules/`, `.next/`, `coverage/`.

### Contract-first typed mock boundary (Approved: O10)

After M0 (E7 plus exact dependency/tool pins), Phase 2 begins with request/response/error models and route declarations
that can export OpenAPI without opening a database, migrating, binding a socket or reading credentials. FastAPI
remains the authoritative HTTP contract. The OpenAPI snapshot generates `schema.gen.ts`; generation drift is a
failure. Components depend on one narrow typed `ApiClient` interface:

- `HttpApiClient` performs same-origin `/api/v1` requests with the approved no-store/session/CSRF rules.
- `MockApiClient` returns the same generated success/error types from deterministic in-memory scenarios. It contains
  no SQL, migration, ingestion, authorization or revision-selection implementation and makes no network call.
- Mock state is bounded to the running browser/test process, resets on reload and never uses local/session storage,
  IndexedDB, a service worker, telemetry or real file content. Production builds refuse mock mode; build-output
  scans prove fixture sentinels and mock selectors are absent from the production client bundle.

The invented scenario catalog is built on the `synthetic-620` dataset (section 9.2) and covers: empty library; ordinary paginated results; metadata-only items; long Unicode,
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
   Tokenizer (**reconciled**): the live probe created `fts5(body)`, which uses FTS5's default `unicode61` tokenizer
   and default diacritic folding. `0002` uses that same default, so local and probed behavior match. `remove_diacritics 2`
   would need an O9 re-check before any remote use. The probe did not cover UNINDEXED columns, several indexed
   columns or `bm25()`; local M3 tests cover them, and remote coverage is O9. Generated card prose and private notes
   are not indexed.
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
component framework, remote font, third-party avatar or decorative animation dependency (post images: section 17).
Initial scope is one well-tested light theme, the A1 warm editorial theme; dark mode is outside Phase 2 unless
separately approved.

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
| `/items/[id]` | Expandable source text (`white-space: pre-wrap`, `dir="auto"`, bidi isolation), links list, eligible post images inline per A1 and all other media as links, provenance drawer/panel, revisions/conflict selector, triage + note form, card region showing "Learning not enabled". Desktop uses content + evidence columns; mobile preserves the same reading order in one column. |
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
transport indicator, wrapped long URLs. No `dangerouslySetInnerHTML`. No third-party avatars or fonts; local
assets only, except post images that the browser loads directly under A1 (section 17). Mock-mode components use the injected typed client and issue no fetch. Routing: Next.js serves the shell
and forwards `/api/*` to FastAPI on loopback (O3 approved the rewrite default; A2, section 18, replaced it with a fixed-target transport proxy).

### 9.1 UI quality bar and measurable visual acceptance (Approved)

The quality target is a calm, premium personal tool: clear hierarchy, generous but purposeful spacing, one restrained
accent, consistent components and designed states, with nothing that looks like default browser styling. This section
makes that target testable. It adds no route, feature, theme or dependency; it only defines how P2-04 and the UI part of
P2-01 are judged.

Test matrix: every route in section 9 × each required state (loading, incremental loading, empty, no-results,
populated, recoverable error, permission error, unavailable service, plus route-specific states such as import
preview, conflict selection and erasure confirmation) × five viewports **360×800, 390×844, 768×1024, 1024×768,
1440×900**. A sixth **320×640** viewport is used only for the reflow check in V2.

| ID | Criterion | Measure | Pass threshold |
| --- | --- | --- | --- |
| V1 | Matrix coverage | Playwright enumerates the matrix from one declared list | Every cell rendered and asserted; none skipped. Screenshots only for the A4 representative set (section 20) |
| V2 | No horizontal overflow or clipping | `scrollWidth <= innerWidth` on the document and every element box inside the viewport; checked at 320 px for WCAG 1.4.10 reflow | 0 violations |
| V3 | Automated accessibility | axe-core with WCAG 2.0/2.1/2.2 A and AA rules on every matrix cell | 0 violations; any exception needs a recorded owner waiver |
| V4 | Target size | Bounding box of every interactive element (inline links in running text excepted per WCAG 2.5.8) | ≥ 44×44 CSS px, ≥ 8 px apart |
| V5 | Contrast | Unit test over every token foreground/background pair actually used, plus axe | Text ≥ 4.5:1 (large text ≥ 3:1); UI components and focus indicator ≥ 3:1 |
| V6 | Keyboard and focus | Tab through each route; scripted keyboard-only P2-01 flow at 390 and 1440 px | Visible focus (≥ 2 px, not obscured) on 100% of tab stops; order follows visual order; sheets/dialogs hold focus, close on Escape and return focus |
| V7 | Typography | Computed styles on body text, headings and long-text containers | Body ≥ 16 px at all widths; body line-height 1.4–1.7; long text measure 60–75 `ch` on desktop; ≤ 6 font sizes and ≤ 3 weights, all from tokens |
| V8 | Token discipline | Static scan of `web/src` | 0 raw hex/rgb/hsl colors or arbitrary Tailwind values outside the token file; spacing tokens on a 4 px grid; one accent hue plus status colors; ≤ 3 elevation levels |
| V9 | Layout stability | Chromium `layout-shift` entries during initial load and "Load more" on Library and Detail | Cumulative layout shift ≤ 0.05 |
| V10 | Motion | Run once with `prefers-reduced-motion: reduce` and once without | Reduced: every computed animation/transition duration is 0. Default: transitions ≤ 200 ms and only on opacity/transform |
| V11 | Content resilience | Fixture stress records (section 9.2) at every viewport | 10,000+ character multiline bodies, 2,000-character unbroken URLs/tokens, RTL and mixed bidi, emoji/astral and combining characters wrap without overlap; metadata-only items show the designed placeholder; null metrics show "unknown", never 0 |
| V12 | Visual regression | Playwright `toHaveScreenshot` for the 31 A4 cell × viewport pairs (section 20); animations off, caret hidden, locale `en-US`, timezone `UTC`, frozen clock, local/system fonts only | Diff ≤ 0.2% of pixels at Playwright's default per-pixel threshold, against baselines from one pinned Chromium on Windows |
| V13 | Runtime hygiene | Console, CSP, network and storage listeners during every browser test | 0 console errors or warnings, 0 CSP violations, 0 requests leaving the page origin except A1 image GETs to allowlisted hosts with no Referer (tests answer the reserved e2e host locally) (mock mode: 0 requests to `/api`), 0 browser-storage writes except the A1 image opt-out key |
| V14 | Performance (recorded budgets) | Local measurements, reported each milestone | List/search API p95 < 300 ms on the 620-item local database (M5 gate); first-load JS at most 180 KiB compressed transfer on the production build (A2, section 18), gated at M5 |
| V15 | Premium visual review (owner judgment) | Owner reviews the M2 screenshot gallery (all routes and states at 390, 768 and 1440 px) against this rubric: one clear primary action per view, consistent grid alignment, appropriate density per breakpoint, consistent component states, polished empty/error/loading states, no default-styled controls | Owner accepts, or lists specific changes; only those listed items are reworked. Required before M5 closes; does not pause M3/M4 |

Screenshot baselines contain only `synthetic-620` content. Baselines change only through an explicit update command;
each milestone report lists updated baselines and why. Rendering differences on other platforms are not failures.
Mock-mode V1–V13 evidence is UI evidence only and never counts as P2-02 or P2-05 backend evidence.

### 9.2 Realistic invented 620-record fixture (`synthetic-620`, Approved)

Realistic UI and integration testing uses one deterministic invented dataset. It never reads, copies or derives
values from the private export.

- **Single source:** one stdlib-only Python generator with a fixed seed, no network and no file input. It writes
  (a) an XUtil-format export that the unchanged `read_export` validator accepts, for M3/M5 import and integrated
  browser flows into disposable SQLite, and (b) the typed mock dataset that the M1/M2 mock client loads. Regenerating
  with the same seed must give byte-identical output; any drift is a test failure, as with `schema.gen.ts`.
- **Shape, not content:** it reproduces only the aggregate shapes already published in
  [export-review.md](export-review.md). That means 620 records: 618 text-bearing plus 2 metadata-only, the five key
  profiles at their documented counts, nullable metrics, possible truncation, multiline and non-ASCII text, one
  HTML-like body, one duplicate body under distinct IDs, array lengths up to the documented maxima, media without
  types, HTTP and HTTPS links, inline URLs without structured links, a realistic body-length spread and 19-digit
  string IDs.
- **Invented values:** handles use the existing `synth_` convention; post URLs use the format the validator
  requires; every other link and media URL uses reserved domains only (`example.com/org/net`, `.test`, `.invalid`).
  Text comes from a neutral generated vocabulary on plausible technical topics, with no real people, products or posts.
  It includes stress records for V11 and the adversarial cases in section 10: markup, `javascript:` URLs, bidi
  controls and instruction-like text.
- **Variety for UI review:** dates span several years plus unknown dates; there is a mix of intents, workflow states,
  conflicts with 2–3 revisions, removed items, and a second owner for isolation tests. Search terms with known expected
  results are defined alongside the data for P2-02's synthetic part.
- **Leak control:** the dataset carries a sentinel token that the production build-output scan must not find
  (P2-05/P2-06). It is never written to browser storage, logs or telemetry.

## 10. Security controls

| Control | Design | Evidence |
| --- | --- | --- |
| Loopback only | FastAPI and Next bind `127.0.0.1`; app refuses non-loopback bind config | Startup test |
| Host allowlist | Exact `localhost:<port>`/`127.0.0.1:<port>`; forwarded headers trusted only from the configured Next proxy | DNS-rebinding style Host tests, direct and routed |
| Origin / fetch metadata | Mutations require allowed `Origin`; reject `Sec-Fetch-Site: cross-site` | Negative tests per mutating route |
| CORS | No CORS middleware; no `Access-Control-*` headers | Preflight test |
| CSRF | Server-side synchronizer token in `X-CSRF-Token` + Origin check + `SameSite=Strict` | Missing/wrong/cross-session token tests |
| Session cookie | HttpOnly, SameSite=Strict, Path=/api, server-side in-memory store (Proposal), idle + absolute expiry; `Secure`/`__Host-` on loopback HTTP only if target browsers accept it (Assumption; else documented exception) | Cookie attribute tests |
| CSP etc. (Next) | `default-src 'self'`; `script-src 'self'` + nonce or hashes per pinned Next version; `img-src 'self'` plus the A1 allowlisted HTTPS image hosts (no `data:`, which nothing uses); `connect-src 'self'`; `object-src 'none'`; `base-uri 'none'`; `frame-ancestors 'none'`; `form-action 'self'`; no-referrer | Header test on built app; violation check in browser flows |
| Rate limits (Proposal) | In-process per session: session bootstrap 5/min, imports 10/h and 1 concurrent, mutations 60/min, reads 300/min | 429 tests |
| Input bounds | Section 8 bounds; 10 MiB verified at every hop (Next transport proxy and FastAPI) | Exact and one-over tests through both hops |
| Untrusted content | Plain-text rendering; adversarial invented fixtures with HTML/script, `javascript:` URLs, bidi controls, instruction-like text | Browser + API tests |
| Diagnostics | Fixed codes; access logs disabled or route-template-only (no query strings, IDs, bodies); sentinel scan of captured logs | Log-capture tests |
| Owner isolation | Two-owner fixtures for every endpoint incl. search, provenance, erasure | Negative tests (P2-05) |

## 11. Test plan per layer

| Layer | Tooling | Coverage |
| --- | --- | --- |
| Migration | `unittest`, temp SQLite | Fresh `0001→0002`; populated upgrade with metadata-only, conflict, removed, two-owner rows; injected backfill failure rollback; checksum/ledger preserved; `0001*` blobs unchanged (P2-03) |
| Domain/search | `unittest` | Annotation tri-state, version conflicts, revision selection + observation reselection, FTS sync on finalize/annotation/selection/removal/erasure, rebuild == incremental, grammar fuzz of operator strings, stale/cross-owner exclusion (P2-02 synthetic part, P2-03) |
| API | `unittest` + FastAPI `TestClient` (needs `httpx`; **approval**) under the socket sentinel (Assumption: in-process transport opens no socket) | Every route: auth, CSRF, Host/Origin, owner isolation, bounds, fixed error bodies, cache headers, log redaction (P2-05) |
| Fixture | `unittest` over the `synthetic-620` generator | Same seed gives byte-identical output; `read_export` accepts it; aggregate shape matches section 9.2; reserved domains only; sentinel present |
| Contract/mock | Database-free Python exporter writes `openapi.json`; the O4-pinned TS generator (`openapi-typescript` unless M0 pins another) regenerates `schema.gen.ts`; drift = byte difference. Type-check every mock scenario/client method against generated success/error types; mock-mode fetch/socket sentinel must observe zero calls. | P2-06; UI development requires no DB |
| Frontend static | `tsc --noEmit` (strict), `next build`; optional O4-pinned linter with a no-danger rule; V8 token scan | P2-06; build-output scan for synthetic sentinels and env names (P2-05) |
| Mock browser | Playwright with `@axe-core/playwright` and one pinned Chromium (O4; exact pins and browser download approved at M0), using the in-memory client and `synthetic-620` | Full section 9.1 matrix: V1–V13 assertions and screenshot baselines; interaction flows for search, filters and the mobile filter sheet, load-more to the 200-item cap, detail expand/collapse, triage/note save and 412 conflict, revision selection and 409, removal/restore, import preview/commit/polling stop, and erasure confirm/cancel focus. Does not count as P2-05 backend security evidence. |
| Integrated browser | Same pinned Playwright against loopback Next/FastAPI and disposable local SQLite loaded by importing the `synthetic-620` export | P2-01 end to end (upload→preview→commit→search→detail→triage), including a keyboard-only run; V2–V6, V9, V11 and V13 re-run on the integrated app; V14 measured; P2-05 session/CSRF/Host/Origin/cache/link and upload-hop checks. No live DB. |
| Private acceptance | Separate owner approval; aggregate-only, outbound denied, disposable local DB | P2-02: 618 text-bearing items indexable, 2 placeholders visible by metadata |

Full offline Python suite (`C:\task\chitragupta\.venv\Scripts\python.exe -B -m unittest discover -q`, with
`PYTHONPATH=src`) must remain green; record run/pass/fail/skip/error counts each milestone.

## 12. Owner decisions (recorded 2026-10-18, D-48)

| ID | Decision | Status and recorded choice | Needed before |
| --- | --- | --- | --- |
| O1 | Loopback session bootstrap (no auth vendor is approved; docs keep the maintained auth solution open until non-loopback use) | **Approved:** one-time random launch token shown in the server terminal, exchanged at `POST /session`. No implicit loopback session | M4 |
| O2 | Python API stack and pins | **Approved stack and procedure:** FastAPI + Starlette + Pydantic + uvicorn (+ httpx for tests); exact versions with full hash-locked transitive closure in a new lockfile, installed only into `.venv` with `--require-hashes --no-deps`. **Open at M0:** the exact version/hash list and the install itself (AGENTS rule 9) | M1 |
| O3 | Node/Next.js/TypeScript/Tailwind versions, package manager, build routing | **Approved procedure:** Node = current Active LTS supported by the chosen Next major; Next = latest stable minor released ≥ 4 weeks earlier with no open advisory; TS/Tailwind within Next's supported range; `save-exact`, one committed lockfile, `npm ci` only, `engines` pinned, install scripts reviewed; routing = Next rewrite (docs default). **Open at M0:** exact versions, first-load JS budget, Node availability check and install approval | M1 contract/UI scaffold |
| O4 | Test/type tools: TS generator, browser runner/binary, axe, linter | **Approved selection rule and tools:** `openapi-typescript`, Playwright, `@axe-core/playwright`, one Chromium build; optional linter. **Open at M0:** each exact pin and the browser binary download/cache procedure | Generation or browser testing |
| O5 | Erasure granularity | **Approved:** owner-wide library erasure only. Item-level erasure needs a separately reviewed erasure design | M2 mock UX, M3 schema |
| O6 | User revision choice vs later automatic promotion | **Approved:** a user-selected revision pins selection; later additive observations are retained and flagged, never auto-promoted. Includes the required change to Phase 1A planning code, with the full Phase 1A suite kept green | M2 mock UX, M3 schema |
| O7 | Topic vocabulary / manual-override UX | **Approved:** five intents plus unset; small editable topics (≤ 10 × ≤ 40 chars) | M2 mock UX, M3 schema |
| O8 | Private local acceptance for P2-02 | **Separately gated, not approved:** needs its own owner approval like P1-01/P1-02 | M6 |
| O9 | `0002`/FTS validation on `chitragupta-dev` | **Separately gated, not approved:** separate access approval after the local pass | Any remote use |
| O10 | Contract-first typed mock workflow (D-35) | **Approved:** database-free OpenAPI export; generated types are authoritative; in-memory mock client only; production build refuses mock mode and contains no fixture sentinels | M1 |

## 13. Additions beyond the foundation docs (Approved, D-48)

All approved as listed: `library_entries` and `revision_selections` tables; annotation `version`;
`migrate`/`reindex` CLI subcommands; bytes-based ingestion entry; raw-body upload contract; in-memory session store;
numeric rate limits; rendered-list cap and polling bounds; database-free OpenAPI export and typed mock client;
professional 360–1440 px responsive shell with the section 9.1 quality bar and the section 9.2 fixture; performance
budgets (list/search API p95 < 300 ms on a 620-item local DB, first-load JS budget fixed with the O3 pins at M0);
WCAG 2.2 AA; and the mid-phase independent API/security review at M4.

## 14. Milestones and checkpoints

Historical M0–M6 sequence. D-63 closes Phase 2 using D-62 evidence and accepted limits; the Stop gates below are retained for provenance, not reopened.

Every milestone ends with focused and then full offline tests, self-review labelled as such, the shared milestone
report (`AGENTS.md`, "Shared agent workflow"), and an update to the tracked handover. Self-review milestones continue
directly into the next milestone in the same development session. Work stops only at the boundaries marked **Stop**.

| M | Slice | Acceptance mapping | Checkpoint |
| --- | --- | --- | --- |
| M0 | E7 (owner decides how the planning edits are preserved, then branch from clean local `main`); exact O2/O3/O4 pins with hashes and the first-load JS budget proposed and approved; installs and the browser download run only by the approved procedure | Entry E1–E7 | **Stop:** owner approves the pin list and installs. No Phase 2 code before this |
| M1 | `synthetic-620` generator; database-free FastAPI schemas/routes, OpenAPI snapshot, generated TypeScript, `ApiClient`, deterministic mock scenarios, contract-drift and zero-network tests | P2-06 contract foundation | Self-review; continue |
| M2 | Token layer, responsive shell and all Library/Search/Detail/Import/Triage/Conflict/Removal/Erasure/Learning-not-enabled states against mocks; section 9.1 V1–V13 evidence and screenshot gallery | P2-04; UI portion of P2-01 | UX self-review; gallery sent for owner V15 review; continue to M3 without waiting |
| M3 | `0002`, `library.py`, `search.py`, user revision pin, finalize hook, bytes parser, CLI migrate/reindex; populated local upgrade/rebuild tests | P2-02 synthetic, P2-03 | Self-review; continue |
| M4 | FastAPI settings/security/session/errors and all read/mutation/import/erasure routes; OpenAPI remains byte-stable; direct API security tests | P2-01 API path, P2-05, P2-06 | **Stop: independent API/security review** (the Phase 2 reviewer session) |
| M5 | Integrate `HttpApiClient` through loopback Next→FastAPI→disposable SQLite loaded with `synthetic-620`; upload-hop bounds, complete browser flow, V14, build/log/privacy/mock-leak scans; V15 changes, if any | P2-01, P2-04, P2-05, P2-06 | Self-review plus M4 finding closure (re-verified by the same reviewer) and owner V15 acceptance |
| M6 | Final docs/status and exact evidence; private local P2-02 acceptance only if O8 is separately approved | P2-02, P2-06 | **Stop: O8 approval**, then evidence-based **UX/security/data self-review** (A3, D-58) and **Stop: the owner's Phase 2 closure decision** |

The M4 and M6 independent-review gates above are superseded by amendment A3 (D-58, section 19); the M4 independent
review that took place remains recorded history.

**Reviewer continuity status (2026-10-19, D-56; superseded by A3/D-58, kept as history).** The conversation that
independently accepted R1b later became the M5/A1 developer, so under AGENTS rule 8 it can no longer review M5 or M6.
The M5 "M4 finding closure" re-verification is already satisfied by the owner-reported R1b PASS (D-56). Proposed: the M6
independent UX/security/data review uses the original Phase 2 reviewer session (`01a1545e…`) if it authored nothing
since, otherwise a fresh non-author session. Until the owner approves this, the "same reviewer" wording above stands
only where it does not conflict with rule 8.

Per `AGENTS.md`, a fix that fails three times, or needs scope beyond this approval, stops work for a report. An agent
does not re-plan an approved milestone. A needed change to scope, a decision or a gate is reported as a proposed plan
amendment for the owner.

## 15. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| FTS/projection drift from source | Same-transaction sync, rebuild==incremental tests, `reindex --check`, current-revision join in every query |
| Next.js caching/prefetch leaks private data | Client-only private fetches, `no-store`, prefetch off, build-output sentinel scan, no SSR of private data |
| Framework error/log echo of input | Overridden validation handler, disabled access logs, log-capture sentinel tests |
| Upload limit mismatch across hops | Exact/one-over tests through the Next transport proxy and direct FastAPI |
| Conflict selection breaks Phase 1A invariants | Deferred-FK test, observation reselection test, O6 decision, full Phase 1A regression suite |
| Typed mocks drift from FastAPI or conceal security failures | Generate both clients from one OpenAPI snapshot, fail on drift, keep mocks free of domain/security logic, and require integrated local-SQLite/API/browser acceptance before P2 PASS |
| Mock fixtures leak into production or persist private-like data | Invented deterministic values only, production build refuses mock mode, scan bundles for fixture sentinels, and use no browser storage/service worker |
| Erased data persists in SQLite free pages/WAL or backups | Document; Proposal: local `VACUUM` + WAL checkpoint after erasure (local only, never on Turso); backup expiry stays open (decisions) |
| Weak loopback trust on shared hosts | O1 launch token, Host allowlist, CSRF |
| Supply-chain risk from Node/Python additions | Exact pins, lockfiles with integrity, approval per package, no install scripts without review |
| Turso FTS behaviour differs from local | Phase 2 remains local-only; O9 separate dev rerun |

## 16. What this approval does NOT authorize

Starting M1 or later before M0 closes; installing Python or Node packages or browsers, or creating environments,
outside the M0-approved pin list and procedure; running the private export (O8); any Turso access, including
`chitragupta-dev` (O9); any access to `chitragupta-personal`; Phase 3 work, provider SDKs or paid calls; X API or link
fetching; deep research; deployment, hosting, scheduling, CI; non-loopback exposure; `git add/commit/push/merge/reset/
stash`, branch creation on a dirty tree, PRs; editing accepted `0001*` migrations; weakening any Phase 1A/1B guard or
acceptance criterion; skipping the evidence-based self-review that A3 (D-58) requires at each gate.

## 17. Amendment A1 (D-55): warm editorial UI and saved-post images

**Approved by the owner on 2026-10-19** as the V15 rework direction for M5. It changes only the items below; every
other approved rule, gate and quality criterion is unchanged. Sections 2, 9, 9.1 (V13) and 10 point here where A1
changes them.

| Area | Approved change |
| --- | --- |
| Theme | One warm editorial light theme: ivory canvas and surfaces, charcoal ink, one deep teal accent; a local/system serif for reading text and headings, the existing system sans for controls. Tokens only; V5/V8 apply unchanged |
| Library | Organized: an always-visible workflow view (All, Inbox, In progress, Archived), removable active-filter chips, the existing filter rail/sheet. Balanced original-text cards: equal-height rows, a two-column grid from 768 px, the original text in the reading serif clamped to six lines, a monogram (avatars stay unloaded), badges aligned along the bottom |
| Detail | Reading-first: the source text leads in a serif reading measure, then images, links/media, captured details and provenance; triage, revisions, removal and learning status form a side column from 1280 px and follow the evidence on narrower screens |
| Mobile navigation | The four-tab bottom navigation (Library, Import, Learning, Data) stays fixed on every route below 768 px, clear of the device safe area |
| Saved-post images | Eligible images display automatically. The browser loads them directly with `loading="lazy"`, `decoding="async"` and `referrerpolicy="no-referrer"`. Eligible means: an `https:` URL whose host is exactly on the allowlist (`pbs.twimg.com`), with no credentials or port. Up to four per item; video/GIF entries show their image preview with a label. Every other media reference stays a link. A failed load shows a designed "Image unavailable" placeholder in a fixed-ratio box (no layout shift) |
| Opt-out | A visible "Show saved-post images" switch in Data controls, on by default; the detail page states where images come from and links to the setting. The choice is stored as the single non-private browser-storage key `chitragupta.post-images`; private data never reaches browser storage |
| Server and contract | No image proxy, scraping, server download, cache or storage of media. `ItemSummary` gains `media` (the first four `{url, kind}` references, unfetched); OpenAPI, generated types and the mock dataset are regenerated together under their drift tests |
| CSP and V13 | `img-src 'self'` plus `https://pbs.twimg.com`. Automated runs add the reserved host `media.example.net`, answered locally by the test harness, never present in a normal build. V13 allows only allowlisted image GETs without a Referer and only the opt-out storage key |

Accepted privacy trade-off: with images on, the image host learns the viewer's network address, browser and the time
an image scrolls into view, and the browser applies its own cookie policy to that host. No page address is sent. The
opt-out removes this. Avatars, link previews and any other third-party content stay excluded.

## 18. Amendment A2 (D-57): M5 checkpoint decisions

**Approved by the owner on 2026-10-20** at the M5 checkpoint. It changes only the items below; sections 9, 9.1 (V14),
10, 12 (O3) and 13 point here where A2 changes them.

| Area | Approved change |
| --- | --- |
| API transport (SEC-1) | The O3 `next.config` rewrite is replaced by a minimal fixed-target, loopback-only transport proxy (`web/src/app/api/[...path]/route.ts`). It forwards `/api/*` to the validated `http://127.0.0.1:<port>` origin with an allowlist of request headers, the browser's Host as `X-Forwarded-Host` and the exact body (11 MiB transport bound), and returns FastAPI's response unchanged. FastAPI keeps every authentication, CSRF, Origin, Host and size decision. The proxy never logs; an unreachable API returns `503 {"error":{"code":"database_unavailable"}}`. Reason: the rewrite logged `Failed to proxy <full URL>`, including private search text, whenever the API was down |
| First-load JS budget (V14) | At most **180 KiB compressed transfer** for the library route's first load, measured on the production build by the integrated suite |
| Browser storage | The single key `chitragupta.post-images` may hold only the image opt-out flag (`off`; removed when images are on). While opted out the browser makes no external image request |
| V15 | Approved by the owner for the reworked gallery; the owner will also check the experience locally and may request fixes |
| Revision history | The FK-off rowid-REPLACE bypass on accepted `item_revisions` is closed by an additive forward migration `0002a_revision_rowid_guard`; accepted `0001*`/`0002` files and ledger rows stay unchanged |

## 19. Amendment A3 (D-58): self-review replaces independent review gates

**Decided by the owner on 2026-10-20**, for Codex and Claude Code alike. It changes only the review gates; scope, owner
approval boundaries and acceptance criteria are unchanged. Sections 13, 14 and 16 point here.

| Area | Change |
| --- | --- |
| Gates | Mandatory independent review is removed: the M4 and M6 independent reviews, FAIL closure by an independent reviewer and reviewer-session continuity (D-41) no longer apply |
| Replacement | Evidence-based self-review by the implementing session (AGENTS rule 8, review skill): failing-first reproduction of each defect, a focused regression, rerun of the original reproduction plus focused and full offline suites (and the integrated suite when the browser path is affected), a diff read against the affected invariants, evidence newer than the files it covers, exact commands and counts. Labelled self-review |
| Optional | An independent review runs only when the owner explicitly asks for one |
| Unchanged | O8, O9, installs, private data, live access, destructive steps, publication, deployment and Phase 3 still need explicit owner approval; self-review never grants them. Recorded independent verdicts stay history |
| M6 | O8 approval, then the M6 self-review, then the owner's Phase 2 closure decision |

## 20. Amendment A4 (D-60): representative screenshot baselines

**Approved by the owner on 2026-10-20 and implemented.** It narrows only the screenshot (pixel-diff) part of V1 and
V12. Every other check stays exactly as it is.

| Area | Current (approved) | Proposed |
| --- | --- | --- |
| V1 | Every matrix cell rendered, asserted **and screenshotted** at all five viewports (33 cells × 5 = 165) | Every cell still rendered and asserted at all five viewports. Only the representative set below is screenshotted |
| V12 | `toHaveScreenshot` per matrix cell: 165 baselines, 18.4 MiB | 31 baselines, 5.1 MiB (134 files and 13.3 MiB fewer). Threshold, pinned Chromium, locale, clock, fonts and the explicit update rule unchanged |
| V2–V4, V7 | Overflow, axe, target size and typography on all 165 cells | Unchanged |
| V5, V6, V8–V11, V13, V14 | Static, keyboard, token, layout-shift, motion, content, hygiene and performance checks | Unchanged, including the integrated suite (105 tests) and its inert-markup, `javascript:` and bidi assertions |
| V15 | Owner review of the M2/M5 gallery | Unchanged and already given (D-57). The full 165-image gallery stays in Git history at `8de764d` |

**Retained baselines (31).** At **mobile-390** and **desktop-1440** (the two V15 primary widths), 14 cells each:

| Cell | Visual coverage it represents |
| --- | --- |
| `library-ready` | Library grid, workflow view, chips, navigation (mobile tab bar / desktop rail) |
| `library-loading` | Skeleton loading state |
| `library-empty` | Designed empty state |
| `library-filters` | Mobile filter sheet (dialog) / desktop filter rail |
| `library-unavailable` | Shared error-state component (also used by session-ended and rate-limited) |
| `item-typical` | Reading-first detail layout and side column |
| `item-conflict` | Revisions and conflict selection panel |
| `item-metadata-only` | Metadata-only placeholder |
| `item-images` | A1 post images, video label and unavailable-image fallback |
| `item-unbroken` | Long-token wrapping stress (V11 representative) |
| `import-preview` | Import preview summary and outcome buckets |
| `import-completed` | Completed import, progress and run history |
| `data-confirm` | Destructive erase confirmation dialog |
| `unlock-rejected` | Unlock form with its fixed error message |

At **tablet-768**, 3 cells for the two-column breakpoint: `library-ready`, `item-typical`, `import-preview`.

**No longer screenshotted (still rendered and asserted at all five viewports):** `library-no-results`,
`library-session-ended`, `library-rate-limited`, `item-loading`, `item-unavailable`, `item-long`, `item-rtl`,
`item-astral`, `item-bidi`, `item-markup`, `item-instruction`, `item-javascript-url`, `item-not-found`, `unlock`,
`import-ready`, `import-too-large`, `learning`, `data-ready`, `data-unavailable`. All mobile-360 and desktop-1024
screenshots go, as do the remaining tablet-768 ones.

**Accepted trade-off.** A purely visual regression with no overflow, accessibility, target, typography or
layout-shift symptom, on a dropped cell or viewport, would no longer fail automatically. It would surface only in a
retained cell that shares the component, or in owner review.

**Implementation.** One declared list (`SNAPSHOTS`) in `web/tests/ui/matrix.spec.ts` decides which cell × viewport
pairs call `toHaveScreenshot`, and the spec refuses to load if the list names an unknown cell. The other 134 baseline
files and the then-empty `mobile-360`/`desktop-1024` baseline folders were deleted. Results are in the D-60 entry of
[decisions and progress](decisions-and-progress.md).


## 21. Amendment A5 (D-61): approved Dev DB integration (2026-10-21)

Owner authorization in this session supersedes O9/local-only wording only for this task:
explicit local/Turso backend modes using the existing bounded Hrana transport; offline
implementation and tests first; then one Dev verification with a cumulative 100 HTTP
request cap, read-only target/schema preflight, compatible safe forward migrations and
minimal isolated synthetic application writes. Only ignored `.env.chitragupta-dev` may
supply credentials. No personal DB, private export, installs, destructive resets,
publication, deployment, Phase 3 or implicit API-startup migrations.

Invariants: unchanged authentication/CSRF/loopback boundaries, owner-scoped reads/writes,
immutable evidence and checksummed forward migrations, literal search, versioned private
notes, no credential diagnostics, exact Dev host validation, no retry after uncertainty.
Remote erasure remains disabled: the local connection-local authorization function and
physical cleanup cannot safely be reproduced remotely under this approval.

Plan/acceptance: (1) shared scoped permissions; (2) settings, repository/backend factory
and explicit CLI; (3) offline loopback library/API, migration compatibility, budget and
transaction-failure regressions plus full offline suite; (4) D-58 diff self-review before
one capped live verification; (5) exact usage/evidence and owner startup instructions.
Preflight refuses unknown schema objects/checksums or incompatible populated upgrades;
no destructive reconciliation. Stop on unexpected mutation, exhausted budget or uncertain
transaction. Synthetic verification rows remain isolated under a unique owner (no cleanup
deletes authorized). O8 and overall Phase 2 closure remain owner gates.


**A5 disposition (2026-10-21): self-review PASS.** The integration is implemented;
final offline suite 224 run / 223 pass / one expected skip, browser integration
105/105, permission hooks 34/34. The single live Dev verification passed using
75/100 HTTP requests including close: accepted eight-migration empty data state
upgraded safely through `0002b`, one isolated synthetic item/note retained, all
minimal read/search/provenance/integrity checks passed. No further remote request
is authorized by the unused budget. [Exact evidence and startup](dev-db-integration.md).
Owner UI import/acceptance and Phase 2 closure remain the next gates; no real
export was accessed, remote erasure remains disabled, and live bulk-import timing
is not established by this minimal verification.

## 22. Closure and programme-policy alignment (2026-10-27, D-63–D-66)

The owner closes Phase 2 on D-62 evidence and accepts single-process loopback operation, finite per-operation bounds, remote erasure refusal, no uncertain-write replay without authorized reconciliation, and local erasure's post-commit maintenance and backup/media limitations. Earlier D-48/D-60 accepted risks remain scoped as recorded. O8 is dispositioned through the recorded owner testimony; no new private count audit is asserted. A5's 75/100-request run remains a completed historical authorization, never a reusable budget.

Future Dev tasks follow AGENTS.md's bounded exact-target policy (D-65): isolated synthetic writes and, only when the task explicitly includes them, bounded read-only use of existing imported Dev X posts. The 3A–3D programme is approved (D-64), but implementation still requires one owner approval of a comprehensive 3A–3D plan (D-67). After that approval, agents complete all included milestones autonomously (D-66/D-67), preserving self-review and genuine owner boundaries. P3-01–P3-06 and Phase 4 are unchanged.
