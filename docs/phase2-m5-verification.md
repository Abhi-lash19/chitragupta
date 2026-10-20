# Phase 2 M5 integration and amendment A1: evidence

2026-10-19/20; implementer self-review only (this is **not** independent review). Branch `phase2/private-library`,
base `8aca9f9` (M0–M4 committed by the owner). All changes are uncommitted and unstaged. Synthetic data only;
loopback only; no installs, no Turso, no private export, no Phase 3, no deployment.

**Disposition:** self-review PASS on the final tree (see [Results](#results-2026-10-20-final-tree)); not independent review.

## Scope

- **M4 closure (D-56):** recorded from the owner's report of the independent R1b PASS; not rerun in the
  development role. The conversation that produced that review became this M5 developer, so it cannot review M5/M6.
- **A1 (D-55, [plan section 17](phase2-plan.md#17-amendment-a1-d-55-warm-editorial-ui-and-saved-post-images)):**
  warm editorial theme, organized library, balanced original-text cards, reading-first detail, persistent four-tab
  mobile navigation, browser-only allowlisted post images with opt-out and fallbacks.
- **M5:** `HttpApiClient` through a loopback Next transport proxy (A2/D-57; a rewrite until SEC-1) to `chitragupta serve` over disposable SQLite loaded with
  `synthetic-620`; O1 unlock page; per-request CSP nonce; routed Host-rebinding refusal; upload-hop bounds;
  integrated browser, responsive, accessibility, security, persistence, performance, privacy, build and log scans.

## Changes

| Area | Change |
| --- | --- |
| Contract | `ItemSummary.media` (first ≤ 4 `{url, kind}` references, unfetched); OpenAPI, `schema.gen.ts` and `synthetic620.gen.json` regenerated together (additive diff only) |
| API security | `X-Forwarded-Host` must also be an allowed host (it can only narrow access; closes DNS rebinding through the Next hop). An early rejection drains unread body bytes (bounded at 11 MiB) so the connection stays reusable, or else carries `Connection: close` |
| Schema (D-57) | Additive forward migration `0002a_revision_rowid_guard` (trigger `no_replace_revision_rowid`) closes the FK-off rowid-REPLACE bypass on `item_revisions`; accepted `0001*`/`0002` files and ledger rows unchanged |
| API transport (D-57) | `web/src/app/api/[...path]/route.ts` replaces the `next.config` rewrite: fixed `http://127.0.0.1:<port>` target, request-header allowlist, browser Host sent as `X-Forwarded-Host`, exact buffered body (11 MiB transport bound), response returned unchanged, no logging, fixed `503 database_unavailable` when the API is unreachable |
| CLI | `serve` additionally prints where to paste the token (`/unlock`); the token line is unchanged |
| Web routing and headers | `next.config.ts`: validated `http://127.0.0.1:<port>` API origin (the rewrite is gone, see D-57); Referrer-Policy, nosniff, COOP, CORP and Permissions-Policy on every page; image allowlist inlined at build; e2e-only output directories |
| CSP | `src/proxy.ts`: per-request nonce on the forwarded request and the response; production `script-src 'self' 'nonce-…'`, `style-src 'self'`, `img-src 'self' https://pbs.twimg.com`, `connect-src 'self'`, `object-src`/`frame-src`/`worker-src`/`media-src 'none'`, `base-uri 'none'`, `frame-ancestors 'none'`, `form-action 'self'`; `/api` excluded; root layout renders per request |
| Session UI (O1) | `/unlock` page (password field, fixed messages, rate-limit message); `createSession`/`deleteSession` on `ApiClient`; CSRF cache cleared on 401/403; "End session" in Data controls; session-ended state links to Unlock |
| A1 UI | Token layer (ivory/charcoal/deep teal, serif reading face); workflow view, removable filter chips, equal-height card grid, monogram, six-line serif excerpt; reading-first detail; fixed safe-area mobile tab bar; post images (lazy, async, no referrer, fixed-ratio boxes, fallback, labelled video/GIF previews); visible opt-out |
| Test harness | Mock suite: image interception for the reserved host, storage-key and CSP assertions; integrated suite `npm run test:integrated` (`playwright.integrated.config.ts`, `tests/integrated/*`, `tests/integrated_server.py`) |

## Defects found and fixed in this cycle

Each was reproduced first. "Red" means the test or run failed before the fix.

| # | Found by | Defect | Fix | Regression |
| --- | --- | --- | --- | --- |
| 1 | M5 review of §10 | Through the Next rewrite, FastAPI saw the API origin as Host, so a rebinding hostname was accepted | `X-Forwarded-Host` allowlist check | `test_host_origin_fetch_metadata_forwarded_headers_and_nonloopback_client` red→green; integrated routed/direct rebinding test |
| 2 | Integrated run 1 | Import history stayed "No imports yet" after a commit the API finished within the request | Reload history when the returned run is final | Integrated flow |
| 3 | Mock run | `/unlock` reported ready before the API client existed; an early submit did nothing | `loading` state and disabled submit until ready | Mock matrix `unlock-rejected` |
| 4 | Integrated keyboard | Focus fell to `<body>` when the Import button disappeared with the preview | Focus the new "Import progress" heading | Integrated keyboard run |
| 5 | Integrated keyboard | After a route change focus stayed in the bottom tab bar, the last element on phones | Focus `main` on pathname change | Integrated keyboard run |
| 6 | Integrated keyboard | Tab left modal dialogs (filter sheet, erase confirmation) for the browser UI | Tab/Shift+Tab wrap inside the dialog | Mock `open dialogs hold focus` red (2 failed) → green |
| 7 | Integrated keyboard | Pinning a revision disabled the focused button and reloaded the list; focus fell to `<body>` | Focus the panel heading | Mock revision test red (2 failed) → green |
| 8 | Self-review (preventive) | `disabled` while busy drops focus (Save triage, Load more, Unlock) | `busy` state with `aria-disabled` | Mock keyboard assertions (added after the fix; not shown red) |
| 9 | Self-review SEC-2 | An untrusted media kind such as `constructor` resolved through `Object.prototype` and crashed detail rendering | Own-key `Map` lookup | Static `untrusted media kinds` test |
| 10 | Self-review A11Y-1 | Selected workflow segment differed only by a 1.19:1 fill | Accent fill with offset focus ring; V5 pairs added | Static V5 |
| 11 | Self-review A11Y-2 | Removing a filter chip dropped focus | Focus the next chip, else the search box | Mock keyboard chip test |
| 12 | Self-review A11Y-3 | Image switch rendered and announced "off" before hydration | Render after mount | Mock matrix |
| 13 | Integrated runs 11–12 | After an over-limit upload through Next (body cut at Next's 10 MiB default, original Content-Length kept) the API answered 413 without reading the body; Next reused the poisoned keep-alive socket and the next request failed (ECONNRESET). A plain `Connection: close` then made Next report 500 instead of 413 | FastAPI drains unread body bytes up to 11 MiB before an early error, else closes; Next no longer cuts the body (now the D-57 transport proxy buffers the exact body) | `test_early_rejection_drains_the_body_or_closes_the_connection`; integrated exact/one-over upload test on both hops, followed by V14 |
| 14 | Self-review harness | Occupied-port reuse, stale normal build in the bundle scan, token written to a log, no cleanup on setup failure | Port guard, fresh normal build, token redaction, shared cleanup | Integrated log scan asserts redaction |
| 15 | Self-review SEC-1 (owner decision D-57) | With the API down, the Next rewrite logged `Failed to proxy http://127.0.0.1:8100/api/v1/search?q=<private text>&limit=25` (reproduced with an invented marker) | Fixed-target transport proxy that never logs and returns `503 database_unavailable` | Integrated `SEC-1: with the API down…` (second production server against a dead loopback port; output scanned for the marker, `Failed to proxy`, `/api/v1/` and the port) |
| 16 | Owner decision D-57 | `item_revisions` FK-off rowid-REPLACE silently deleted a revision (`no_replace_source_revision` checked id and content identity, not rowid) | Additive migration `0002a_revision_rowid_guard` | `test_rowid_replace_cannot_remove_revision_history` red (`IntegrityError not raised`) → green; forward upgrade from an accepted `0002` database keeps its ledger rows |
| 18 | D-57 self-review workflow | The origin check `^http://127\.0\.0\.1:\d{4,5}$` accepted ports above 65535 (for example `:81000`): build and start succeeded, then each request's URL construction threw a URL error that Next logs with the request path and query (static reading; not executed, Node is hook-blocked). A leading-zero port failed closed silently | Shared `isLoopbackOrigin` (canonical `http://127.0.0.1:<1–65535>` only) in `next.config.ts` and the proxy; target construction inside `try` returning the fixed 503 | Static `D-57: the API transport accepts only a canonical loopback origin` (6/6 static pass; red not executed). `npm run build` with `:81000` now exits 1 with the origin error |
| 17 | Mock run after #5 | The route-change focus move took focus from a page that had already placed it (the `/unlock` token field) | Move focus to `main` only when focus is not already inside the new page | Mock `unlock …` interaction red (2 failed: mobile-360, desktop-1024) → green |

## Results (2026-10-20, final tree)

Environment: Windows 11, project `.venv` Python 3.12.0 (`sys.executable` verified), SQLite 3.42.0, Node 24.21.0,
Next 16.4.2, Playwright 1.63.0. Logs are in ignored `web/.cache/m5-debug/` and `web/.cache/integrated/`.

| Check | Command (from `web/` unless noted) | Result |
| --- | --- | --- |
| D-57 regression red | repo: `python -B -m unittest tests.test_library.LibraryTests.test_rowid_replace_cannot_remove_revision_history` before `0002a` | **1 run, 1 failure** (`IntegrityError not raised`, foreign keys off) |
| Focused backend | repo: `python -B -m unittest tests.test_library tests.test_api_security tests.test_api_contract tests.test_staged_integrity -v` | **62/62 PASS**, 12.611 s |
| Full offline Python | repo: `python -B -m unittest discover -v` (machine otherwise idle) | **212 run / 211 passed / one expected Windows symlink skip (1314) / zero failures or errors**, 66.164 s. The earlier load-sensitive `test_hrana_batch` error did not recur |
| Types, lint, contract drift | `npm run typecheck`; `npm run lint`; `npm run check:types-drift` | PASS; PASS; PASS (generated types match `openapi.json`) |
| Mock browser suite (V12 baselines) | `npm run test:e2e -- --reporter=line` (no snapshot update) | **221 passed / 59 skipped (by viewport design) / 0 failed**, 6.0 min. The A1 redesign regenerated 142 baselines and added 15 (`item-images`, `unlock`, `unlock-rejected` × 5 viewports): 165 total |
| Integrated real app (runs 14 and 15) | `npm run test:integrated -- --reporter=line` | **105/105 PASS** both times (3.4 and 3.2 min); run 15 is on the final tree after defect #18; ports free and disposable database removed afterwards |
| V14 performance | integrated V14 test, 40 requests each through Next, 620-item database | run 15: list p50 47 / **p95 87** / max 101 ms; search p50 34 / **p95 61** / max 74 ms (run 14: p95 76 / 67 ms; budget < 300 ms) |
| V14 first-load JS (D-57 budget) | same test, production build | 7 files, **145.7 KiB compressed transfer** (budget ≤ 180 KiB), 485.7 KiB decoded |
| Diff hygiene | repo: `git diff --check`; `git diff --quiet -- src/chitragupta/migrations/` | clean; accepted migrations unchanged. Ledger checksums: `0002` `1c11572261e2…` (unchanged), new `0002a` `fff0be795682b038d93db4cfbaa95713f3cf3573d9a051dd0bc3d32e501a67f4` |

The integrated run covers, against `chitragupta serve` and a fresh `synthetic-620` database: O1 unlock (wrong token,
single use, cookie `HttpOnly`/`SameSite=Strict`/`Path=/api`), import preview/commit and history, list/paging/search
(FTS counts, literal operators), filters and chips, detail, triage persistence, two-tab `412`, removal/restore,
conflicting re-import and revision pinning by keyboard only at 390 px, the 40-cell matrix at five viewports (axe,
overflow, targets, typography, CLS), CSP nonce and headers, API headers and CORS, CSRF/Origin/Sec-Fetch refusals,
routed and direct Host rebinding (`421`), exact and one-over 10 MiB uploads on both hops, the API-down transport,
bundle scans of both builds and the server-log privacy scan, then erasure and session end.

## Observations (not defects in scope)

- **Same rowid-REPLACE pattern on other accepted tables (resolved by `0002b`, D-59; see
  [M6 repairs](#m6-review-findings-and-repairs-d-58d-59-2026-10-20)).** D-57 approved the
  `item_revisions` fix only. Scratch probes (`recursive_triggers` off, the SQLite default) found:
  - `import_records` (**high**, self-review workflow, verified twice): with foreign keys **on** (the app default), a new
    staged run plus `INSERT OR REPLACE INTO import_records(rowid, …)` reusing a sealed record's rowid removes that
    sealed source record without firing `no_delete_sealed_record`. Afterwards the completed run keeps 1 of 2 records
    while its seal says 2, `foreign_key_check` is empty, `verify()` passes and `list_items` raises `not_found`.
  - `import_capture_seals` (self-review workflow): the same rowid REPLACE removes a completed run's seal, after which
    `no_delete_sealed_record` no longer protects that run's records.
  - `items` (this session's probe, foreign keys off): removes the item row and orphans its revision.
  - `import_runs`: not probed.

  The likely fix has the same shape as `0002a`: one rowid guard per table, in a further additive migration. All of
  these need direct write access to the database file; the API never writes explicit rowids.
- The real FTS count for `sqlite` is 89 where the mock oracle says 87 (mock tokenization differs); no gate uses it.

## Open items and gates

- **Stop: M5 checkpoint closed by the owner's D-57 decisions** (SEC-1, JS budget, storage key, V15, `item_revisions`).
  The owner will also check the experience locally (walkthrough section 7) and may request fixes.
- **O8 (private P2-02 acceptance)** remains separately gated; nothing here used private data.
- **M6 independent review:** superseded by D-58 (plan section 19). A non-author readiness review did run; its two
  findings are repaired below. M6 now needs the evidence-based self-review and the owner's closure decision.
- Defect #8 (busy-state focus) was fixed preventively and its tests were not shown red first.
- Bounded known limitations carried from M4: single-process scope, post-commit erasure maintenance, local-only erasure
  authorization.

**Disposition:** M5 + A1 + D-57 **self-review PASS** (implementer evidence, not independent). Next gate: the owner's
local check, then O8 and the M6 independent review (superseded: see below).

## M6 review findings and repairs (D-58/D-59, 2026-10-20)

**Readiness review (non-author session, read-only).** Verdict FAIL with two confirmed defects; everything else in its
scope held: an in-process API workflow probe on `synthetic-620` plus a populated second owner (44 of 45 checks; the
45th was a wrong assertion in the probe, the index check reported 0 mismatches), integrated run 15 newer than every
source file, transport proxy, CSP, cache and storage rules. It also found that the full Python run recorded above
(13:37) predates the final `security.py`/`test_api_security.py` edits (13:49); its rerun on that tree gave
212 run / 211 passed / one expected skip.

**Owner decision D-58.** Mandatory independent review is removed for Codex and Claude Code; evidence-based
self-review with focused regressions replaces it ([plan section 19](phase2-plan.md#19-amendment-a3-d-58-self-review-replaces-independent-review-gates)).
The same session then repaired both findings (D-59). Everything below is **self-review**.

| # | Defect | Reproduction (red) | Repair | Regression |
| --- | --- | --- | --- | --- |
| F1 (high) | Owner-wide erasure reported success, ran a WAL checkpoint and `VACUUM`, yet erased body words and user titles stayed readable in the database file: FTS5 deletes only add tombstones, and the old terms and positions stay in live index segments (`items_fts_data`) that `VACUUM` keeps. Private notes (not indexed) were gone | Scratch probe on `synthetic-620`, one and two owners: invented markers present after erasure. New test red: all 3 markers found in the file bytes | `erase_library` runs FTS5 `'optimize'` inside the erasure transaction, after the deletes and before the residue/FK checks, so every segment is merged and tombstoned terms are dropped before the post-commit checkpoint and `VACUUM` | `test_erasure_leaves_no_erased_text_in_database_files`: the full markers and their 8-character suffixes (FTS5 prefix-compresses terms) are absent from every database file; the other owner stays searchable; index check 0 mismatches |
| F2 (high at the SQL-guard level; no API/CLI path writes explicit rowids) | The `0001a`/`0001b`/`0001f` REPLACE guards check ids and natural keys, not rowids. An explicit-rowid `INSERT OR REPLACE` removed a sealed `import_records` row or a seal **with foreign keys on**, silently (seal count stayed 620 with 619 records, FK check empty, `verify()` passed), and an item or completed run with them off | New test red: 7 of 8 table × FK cases accepted (only `items` with FKs on was refused, by the FK constraint) | Additive library-only migration `0002b_evidence_rowid_guards` (checksum `63b1ff37f68f857a61f231d320fee96e6180fcf26a243d221fb77699aafeda8d`): one `0002a`-shaped BEFORE INSERT rowid guard each on `import_records`, `import_capture_seals`, `items`, `import_runs`. Accepted `0001*`, `0002` (`1c115722…`) and `0002a` (`fff0be79…`) files and checksums unchanged | `test_rowid_replace_cannot_remove_sealed_capture_or_identity`: all 8 cases refused, every evidence table byte-identical, a later normal import still appends its run, seal and item, FK check empty. The `0002a` upgrade test now also expects `0002b` in the forward ledger |

**Results (final tree, 2026-10-20).** Environment: project `.venv` Python 3.12.0 (`sys.executable` verified), SQLite
3.42.0, Node 24.21.0, Next 16.4.2, Playwright 1.63.0.

| Check | Command | Result |
| --- | --- | --- |
| Red before the fix | repo: `python -B -m unittest tests.test_library.LibraryTests.test_rowid_replace_cannot_remove_sealed_capture_or_identity tests.test_library.LibraryTests.test_erasure_leaves_no_erased_text_in_database_files` | **2 run, 8 failures** (7 REPLACE subtests, 1 erasure) |
| Focused security/erasure/integrity/migration | repo: `python -B -m unittest tests.test_library tests.test_api_security tests.test_api_contract tests.test_staged_integrity tests.test_review_fixes` | **89/89 PASS**, 19.4 s |
| Full offline Python | repo: `python -B -m unittest discover -q` | **214 run / 213 passed / one expected Windows symlink skip / zero failures or errors**, 68.6 s |
| Scale probes (scratch, `synthetic-620`, disposable) | rowid REPLACE on 7 tables × FK on/off; erasure residue with one and two owners | 14/14 REPLACE attempts refused; zero residue in both erasure scenarios |
| Integrated real app (run 16) | `web/`: `npm run test:integrated -- --reporter=line` | First attempt: 95 passed, 1 environment error (`browser.newContext: Target page, context or browser has been closed` in the tablet-768 data-controls cell; no assertion ran), 9 not run (serial chain). Unchanged rerun: **105/105 PASS**, 3.7 min; log `web/.cache/m5-debug/integrated-run16-m6.log` |
| V14 (run 16) | same | list p95 86 ms, search p95 68 ms; first-load JS 145.7 KiB |
| Diff hygiene | repo: `git diff --check`; `git diff --quiet -- src/chitragupta/migrations/` | clean; tracked migrations unchanged |

Not rerun: the mock browser suite and contract drift (no frontend, schema or OpenAPI change in this repair).

**Remaining limitations.**

- A database already migrated through `0002a` reports `migration_required` until `chitragupta migrate --database <path>`
  applies `0002b`. API startup never migrates.
- The Phase 1B compatibility `Repository` and Hrana path stay pinned to the eight `0001*` migrations, so a database
  used only through them keeps the F2 gap. No Phase 2 path uses them.
- Like `0002a` and the R1b guard, the new guards rely on SQLite giving an auto-assigned `NEW.rowid` of -1 in a BEFORE
  INSERT trigger. A raw SQL writer that first inserts a row with explicit rowid -1 makes later normal inserts fail
  closed (no evidence is lost). Any actor with raw write access can also drop triggers. The guards protect against
  application or tool mistakes, not a hostile local writer.
- F1 removes erased text from the live database file only. Copies, backups and filesystem or media remnants stay
  outside erasure (unchanged, D-19/section 15). Older user titles replaced by later edits can stay in FTS segments until
  a merge or erasure; they never leave the owner's own data.
- Unchanged carried limitations need the owner's acceptance at M6: single-process scope, post-commit erasure
  maintenance, local-only erasure authorization.

**Disposition:** F1 and F2 repairs **self-review PASS** (D-58 evidence standard). Next: the owner's local check (an
existing local database must be migrated first), O8 approval, the M6 self-review and the owner's Phase 2 closure decision.
