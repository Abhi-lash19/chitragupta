# Phase 2 M3/M4 implementation evidence

2026-10-19; implementer self-review using the repository review skill. Branch
`phase2/private-library`, base `32f5bd26187ab5b04e546ac011fd067a0a8d3bb3`.
All changes remain unstaged and uncommitted; the existing D-51 M2 repair is
preserved. This is the independent M4 review handoff, not independent acceptance.

**Current disposition:** the independent review returned **FAIL** on three
defects. The owner authorized the repairs below. A later independent re-review
(D-54) closed R2, R3 and the migration checks, but found R1b, a REPLACE bypass of
the R1 invariant. Its owner-authorized repair has self-review only, and the
re-review session implemented it, so a different non-author reviewer must
verify R1b. No M5 work.

Changed in this cycle: `src/chitragupta/{cli,ingestion,planning,storage}.py`,
`src/chitragupta/api/{__init__,app,routes,schemas}.py`, `README.md`,
`docs/{data-and-ingestion,decisions-and-progress,phase2-plan}.md`.
Added: `src/chitragupta/{library,search}.py`,
`src/chitragupta/api/{settings,security,service}.py`,
`src/chitragupta/migrations/0002_library_search.sql`,
`tests/{test_library,test_api_security}.py` and this evidence document.
Pre-existing D-51 changes preserved: `web/{next.config,playwright.config}.ts`,
`web/tsconfig.json`, `docs/phase2-m2-manual-verification.md`, and earlier edits
to README, the plan and the handover. No test baseline or dependency file changed.

## Independent findings and approved repairs (D-53, 2026-10-19)

Review source: the non-author chat **Review Phase 2 M3–M4 implementation**,
thread `01a1545e-4b04-7620-9780-48ee49fd23ec`. Its final report was read directly;
it changed no files. The earlier tracked handover still said review was pending;
this section and the current handover reconcile that stale status. Reviewer
evidence was 34/34 focused, 201 run/200 passed/one expected skip, plus seven
stdin probes (two passing erasure-maintenance probes, five failures reproducing
three defects and two API confirmations). Those are historical reviewer results,
not this repair run's results.

Before changing implementation, three new regression tests were saved and ran
against the reviewed code: **3 run, 3 failures, zero errors/skips**, 0.571 s.
`m34-repair-red.log` preserves the output. No assertion was weakened to obtain
the subsequent **3/3 PASS** (0.472 s, `m34-repair-green.log`). Both logs are in
the ignored local `web/.cache/m2-debug/` directory; the tests remain unstaged.

| Finding | Repair and required behavior |
| --- | --- |
| R1 / high: standalone selection DELETE removes pin history and permits later promotion | Added a DELETE trigger to the still-unaccepted `0002`. Its connection-local authorization function returns true only for the owner currently being erased by the explicit repository operation. SQL cannot arm that capability; ordinary SQLite connections without the function fail closed. The capability is cleared in `finally`, including failures, and cannot authorize another owner's deletion. UPDATE/REPLACE guards remain intact. Tests cover both FK modes, separate raw-SQL connections, multiple history events, a nested cross-owner deletion attempt, late erasure rollback, subsequent guard refusal and successful owner erasure preserving the other pin. |
| R2 / medium: all noncurrent revisions counted as conflicts | Detail and projection now share evidence comparison using the existing `evidence_content`/`contains` rules. Equal/poorer compatible history contributes zero; genuinely incompatible revisions count. O6 still flags a strictly richer alternative blocked by a user pin. Import reports and immutable history are untouched. Tests cover promotion, sparse/duplicate imports, real conflicts, selection, owner isolation, populated upgrade, incremental/rebuilt FTS, filtered API lists and search. |
| R3 / medium: removal response disagrees with detail/list when another membership remains active | Default detail/list/search and removal/restore now use the server's configured collection (default `x-bookmarks`). An explicit list collection filter uses that collection's removal flag and first-seen timestamp. Repository connections receive the configured key; cursors bind to it. Missing/foreign memberships cannot be substituted. Tests cover two collections/two owners, nondefault server configuration, replay, restore, membership timestamp and transactional rollback when indexing fails. No HTTP contract change was needed. |

Only this cycle's under-review `0002` was amended. Accepted `0001`–`0001g`
remain byte-for-byte unchanged. A scratch database made with the previous
unaccepted `0002` checksum will correctly fail verification; no existing ledger
was edited, and no database was silently rebuilt or upgraded around that check.
Future use of such a database needs an explicit preservation/upgrade decision.
The authorization function is local SQLite behavior; O9 remote support remains
unapproved and untested. This guard does not protect against a privileged
operator replacing functions/schema, consistent with the D-33 trust boundary.

Repair files: `src/chitragupta/migrations/0002_library_search.sql`,
`src/chitragupta/{library,search}.py`, `src/chitragupta/api/service.py`,
`tests/{test_library,test_api_security}.py`, this report and the tracked
status/handover documents. All earlier unstaged work is preserved.

The expanded focused run initially had **41 run / 40 passed / one cleanup error**
(32.235 s): the new alternate `sqlite3.connect` test used a transaction context
that does not close the connection, leaving Windows unable to remove its fixture.
The test now uses `contextlib.closing`; all guard assertions had passed. Its one
remaining synthetic fixture was removed with verified exact path/content checks
in the original host temp directory. Final focused run: **41/41 PASS**, zero
failures/errors/skips, 32.457 s (`m34-repair-focused-final.log`).

Exact focused and full test arguments, using the verified project environment
listed below, are unchanged from the initial evidence. Host invocations use
`subprocess.run(..., timeout=240)` for focused tests and `timeout=360` for full
regressions. The reproduction command was:

```powershell
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_library.LibraryTests.test_review_selection_delete_cannot_remove_pin tests.test_library.LibraryTests.test_review_compatible_history_is_not_a_conflict tests.test_api_security.ApiSecurityTests.test_review_removal_uses_configured_and_filtered_collection_scope -v
```

Final full regression: **208 run / 207 passed / zero failures or errors / one
expected Windows symlink privilege skip (1314)**, 99.576 s. Log:
`web/.cache/m2-debug/m34-repair-regression.log`. `git diff --check` passes;
accepted `0001*`, OpenAPI and generated types have no diff. No frontend source
changed; browser/typecheck results below remain historical.

| Repair checkpoint | Disposition |
| --- | --- |
| R1 selection DELETE guard and erasure preservation | **PASS — developer regression and self-review** |
| R2 evidence-based conflict classification | **PASS — developer regression and self-review** |
| R3 consistent collection removal scope | **PASS — developer regression and self-review** |
| Focused/full offline regression | **PASS — 41/41 focused; 208 run/207 passed/one expected skip full** |
| Independent M4 verdict | **Superseded by the D-54 re-review below** |
| Advance to M5 | **BLOCKED pending independent R1b review** |

## Independent re-review and R1b repair (D-54, 2026-10-19)

**Re-review.** A non-author Claude Code session (not thread `01a1545e…`) re-reviewed
the full unstaged tree against `32f5bd2` and returned **FAIL**. It closed R2, R3
and the amended-`0002` checks with independent probes: populated two-owner
upgrade, unchanged `0001*` ledger rows and evidence tables, an old-checksum
database failing closed, API/detail/list/search collection scope, and cursor
binding. It reproduced 3/3 original tests, 41/41 focused and 208 run / 207
passed / one symlink skip. It also found **R1b (high)**: `selection_insert_guard`
checked only `id`. An `INSERT OR REPLACE` that reuses an existing pin's `rowid`
with a valid row for another item removed the pin silently. SQLite fires no
DELETE trigger for REPLACE deletions while `recursive_triggers` is off.
Foreign keys do not help, because nothing references `revision_selections`.
A later additive import then promoted over the user's pin, violating O6. Every
other R1 property held (raw DELETE with FK on/off, erasure rollback, cleared
authority, cross-owner refusal, the other owner's pin preserved).

**Repair (owner-authorized; self-review only).** The reviewing session
implemented it, so it cannot review it (rule 8, D-41). A new regression,
`test_review_rowid_replace_cannot_remove_pin`, used a plain `sqlite3`
connection with `recursive_triggers=0` and FK off and on. Before the change it
**failed (1 run, 1 failure; `IntegrityError not raised`)** (`m34-r1b-red.log`).
The only source change is in still-unaccepted `0002`: the guard now refuses an
existing `rowid` as well as an existing `id`
(`WHERE id=NEW.id OR rowid=NEW.rowid`). In a BEFORE INSERT trigger without an
explicit rowid, the automatic rowid never matches an existing row, so normal
selections still append. The unchanged test then **passed (1/1)**
(`m34-r1b-green.log`). The test also asserts that the selection rows
(including rowid) are byte-identical after the refused attempts, that a second
normal selection appends, and that a later additive import keeps the pinned
revision.

| Check | Result (project `.venv`, Python 3.12.0, SQLite 3.42.0) |
| --- | --- |
| Focused `tests.test_library tests.test_api_security tests.test_api_contract` | **42/42 PASS**, 11.311 s (`m34-r1b-focused.log`) |
| Full `unittest discover -v` | **209 run / 208 passed / zero failures or errors / one expected Windows symlink skip (1314)**, 68.587 s (`m34-r1b-regression.log`) |
| Reviewer R1 probes rerun (separate-connection DELETE FK on/off, rowid REPLACE with `recursive_triggers` 0/1, erasure rollback and cleared authority, TEMP-trigger cross-owner refusal, owner-wide erasure keeping the other owner's pin, later imports) | **16/16 PASS** |
| `0002` checksum | previous `599b8bf5424e42f30b767248e57e28b6d121b04d3c6118380bb5021525fe051f`; **new `1c11572261e290bbda91a2a42aaa4d5aaaa9eefe5e230ad855ceb72ec79bab6c`**; ledger stores the sha256 of the current file text |
| Database migrated with the exact previous text (sha verified as `599b8bf5…`) | `verify` and `migrate` refuse with `migration_checksum_mismatch`; its ledger is unchanged; nothing is silently upgraded |
| Diff hygiene | `git diff --check` clean; no diff in `0001*`, `web/openapi.json`, generated types or `web/src`; no trailing whitespace in the untracked edits |

Logs are in ignored `web/.cache/m2-debug/`. Changed in this repair:
`src/chitragupta/migrations/0002_library_search.sql`, `tests/test_library.py`,
this report and the tracked status/handover. The reviewer probe scripts
stayed in the session scratch directory.

**Residual (outside this repair; owner decision):** the reviewer showed that the
same explicit-rowid REPLACE removes an accepted `item_revisions` row when
foreign keys are **off**. With FK on, the foreign-key check refuses it. The
`0001f` header says its guards hold without foreign keys. Accepted
`0001*` files cannot be amended. Closing this would need a separately approved
forward migration. Other `0001*` tables were not tested. Privileged
trigger/function replacement remains outside the D-33 trust boundary.

| R1b checkpoint | Disposition |
| --- | --- |
| R2, R3, amended `0002` upgrade/checksum behavior | **PASS — independent re-review (D-54)** |
| R1b explicit-rowid REPLACE guard | **PASS — developer regression and self-review only** |
| Independent M4 verdict | **FAIL until a non-author reviewer verifies R1b** |
| Advance to M5 | **BLOCKED** |

## Initial implementation flow (D-52; repaired as above)

`FastAPI → Host/Origin/session/CSRF and request bounds → validated route →
request-bound LocalService → LibraryRepository → local SQLite transaction + FTS`.
The owner comes only from server configuration and its in-memory session.
Each database connection belongs to the worker handling that operation; reads
use readonly snapshots, writes serialize and use the existing `BEGIN IMMEDIATE`
transaction boundary. The two-stage importer preserves durable sealed staging
and atomic finalization/recovery. No request body is written to an upload file.

- `0002_library_search` adds versioned annotations, revision-selection history,
  a derived library projection and FTS5 using the default tokenizer. The Python
  migration hook backfills in the migration transaction. Previous migrations
  and checksums remain unchanged.
- `LibraryRepository` explicitly enables the ninth migration in the existing
  ledger. The Phase 1 `Repository` and Hrana compatibility path remain on eight
  migrations and reject a library ledger. This keeps unapproved remote `0002`
  use out of the compatibility path. CLI library operations use the new class.
- Title, intent/topic override flags, workflow and private notes persist without
  rewriting source evidence. `If-Match` prevents lost annotation updates.
  Private notes are excluded from FTS. User revision choice pins selection;
  later additive evidence remains recorded without replacing that choice.
- Literal FTS search, owner/current-revision joins, filters, stable keyset
  pagination and the 500-result cap are implemented. Removal/restore affects
  collection membership; replay does not restore removed items. Reindex can
  rebuild atomically or report aggregate mismatches without writing.
- Bytes parsing reuses all file-parser rules. Preview is readonly; commit checks
  the preview digest, supports explicit partial acceptance, and exposes bounded
  run history without raw records or envelopes.
- Owner-wide erasure validates the exact phrase, deletes in guard-compatible
  order and checks owner residue/FKs before commit, followed by local WAL
  checkpoint and VACUUM. Other owners remain intact.
- Explicit `serve` verifies an already migrated database, binds only to
  `127.0.0.1`, prints a one-time random launch token, uses one worker, disables
  access logging and ignores forwarded proxy headers (M5 later made `X-Forwarded-Host` an extra
  restriction for the Next hop; see [M5 evidence](phase2-m5-verification.md)). The token is exchanged at `POST /session`;
  logout/expiry invalidates the session. Restart creates a new launch token.
  Default session limits are 30-minute idle and eight-hour absolute expiry.
- Exact Host and mutation Origin checks, cross-site fetch rejection, CSRF,
  no CORS, security/cache headers on errors and successes, strict JSON bodies,
  query allowlists, fixed diagnostics and rate limits protect the configured API.
  Uploads are capped at 10 MiB; other JSON bodies at 64 KiB. Imports are limited
  to one concurrent commit and 10 attempts/hour; reads 300/min, mutations 60/min,
  bootstrap attempts 5/min. An upload received before erasure cannot finalize
  after that erasure, even if its body arrives late.

## Initial implementation evidence (D-52; historical)

Environment: project `.venv`, Python 3.12.0, SQLite 3.42.0; FastAPI 0.141.1,
Starlette 1.6.0, Pydantic 2.13.5, uvicorn 0.53.0, httpx 0.28.1, libsql 0.1.11.
No dependencies were installed. New tests use invented data and disposable local
databases. API tests use in-process TestClient with DNS/create-connection
sentinels; the broader existing transport tests use local loopback fixtures.
Log labels mentioning `phase1b-live` belong to offline harness tests, not live
database access.

Commands from `C:\task\chitragupta` (executed with bounded subprocess wrappers,
240/360 seconds respectively, through the normal host approval gate):

```powershell
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_library tests.test_api_security tests.test_api_contract -v
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest discover -s tests -v
npm.cmd --prefix web run typecheck
git diff --check
git diff --name-only -- src/chitragupta/migrations/0001*.sql web/openapi.json web/src/lib/api/schema.gen.ts
```

Typecheck was executed as `npm.cmd run typecheck` with working directory `web`.

| Criterion | Disposition and current evidence |
| --- | --- |
| M3 migration/domain/FTS self-review | **PASS**: 15 library tests. Fresh/populated two-owner upgrade, metadata-only/conflict/removed rows, unchanged captured evidence and ledger, rollback of failed backfill/finalization/annotation/selection/erasure, recovery/replay, pins, index rebuild equality, stale-row exclusion, ordering/caps and real synthetic-620 import. |
| M4 direct API/security self-review | **PASS**: 14 API security tests. Real preview→commit→search→detail→triage, owner-negative paths, session expiry/logout, Host/Origin/CSRF, bounds, fixed errors/redaction, concurrent version updates/imports, erasure/upload race, failed import recovery, no startup migration, CLI serve configuration. |
| M1/M2 contract compatibility | **PASS**: five contract tests, including byte-identical OpenAPI; real domain outputs validate against M1 response models; unchanged generated TypeScript and passing typecheck. |
| Combined focused execution | **PASS**: 34 run / 34 passed / zero failures, errors or skips; 11.740 s. Local ignored log: `web/.cache/m2-debug/m34-focused.log`. |
| Full offline regression | **PASS**: 201 run / 200 passed / zero failures or errors / one expected Windows symlink privilege skip; 75.158 s. Local ignored log: `web/.cache/m2-debug/m34-regression.log`. |
| Diff hygiene / accepted migrations | **PASS**: `git diff --check`; no diff in accepted `0001*`, OpenAPI or generated types. Git prints existing LF→CRLF normalization warnings, not whitespace errors. |
| Mandatory independent M4 review | **BLOCKED pending reviewer**: this session authored the implementation and cannot accept its own gate. |
| Whole Phase 2 acceptance | **BLOCKED**: M4 independent review, M5 integration and M6 acceptance remain outstanding; O8/O9 require separate authorization. |

At that self-review checkpoint no confirmed failure was known; the subsequent
independent review found R1–R3 above, superseding that conclusion. During development,
tests exposed a missing `possible_truncation` list-response field, which was fixed.
Test setup errors (generator name and existing duplicate-key code) were corrected.
The first 34-test run had one incorrect timestamp expectation: the existing
normalizer emits six fractional-second digits. Correcting that exact expectation
produced the final 34/34 result; timestamp ordering assertions were retained.
One test launch was not executed because automatic approval review hit a usage
limit. After the owner's “continue” instruction, the same gate accepted the retry;
no guard, environment or permission setting was changed.

## Limits and next gate

- Stop here for independent review of the R1b repair (D-54). Use a reviewer that
  authored none of it: the original thread `01a1545e…` or a fresh non-author
  session, not the D-54 session. Review the whole working tree, including
  untracked source/tests. Preserve D-51's existing changes. No M5 integration has
  been performed in this cycle.
- The UI still runs against M2 mocks. Direct API success is not browser/proxy,
  Next rewrite upload-limit, CSP, V14 performance or integrated security evidence.
  Those checks belong to M5. D-51 browser results are historical and were not
  rerun for this backend-only change. V15 owner visual review remains pending.
- HTTP loopback cookie exception: `HttpOnly; SameSite=Strict; Path=/api`, without
  `Secure` or a `__Host-` prefix. A `__Host-` cookie requires Path=/, conflicting
  with the approved /api scope; secure transport is not configured. This is the
  plan §10 documented local exception, not authority for non-loopback service.
  Browser acceptance must be checked during M5.
- Sessions, import locks, rate counters and the erasure epoch are process-local.
  Run one API process per database; do not run CLI import/migration/reindex writers
  alongside it. Multiple independent API processes are not coordinated.
- Erasure's logical deletion is atomic. Checkpoint/VACUUM happen after commit:
  if either fails, the API reports a fixed error but deletion may already have
  committed. Re-read aggregate state before retrying maintenance; an error is
  not proof that data remains. Backup expiry and filesystem/media sanitization
  are outside this operation. No real-data erasure was executed.
- Windows symlink creation remains skipped (privilege error 1314). Node is still
  the recorded 22.14.0; owner installation of 24.21.0 is required before M5/M6
  acceptance. Existing npm audit and Starlette/httpx deprecation caveats remain.
- No private export, credential, Turso connection, installation, Phase 3 work,
  staging, commit, push or deployment occurred. No new installed-wheel claim is
  made; historical P1-08 evidence describes its original artifact.
