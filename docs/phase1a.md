# Phase 1A: offline ingestion usage and evidence

Date: 2026-10-15. Phase 1A implementation and its private local acceptance run were explicitly approved. The user also authorized commit/push after review. Scope is local ingestion only: no Turso client, live database operation, paid API, UI, search, learning queue, merge, or deployment.

## Implemented behavior

The `chitragupta` package has no third-party runtime dependencies. Bounded regular-file XUtil parsing feeds versioned source-independent dataclasses, conservative revision planning, and a local SQLite repository. `0001_import_foundation` creates the migration ledger, collections, import runs/records, canonical items, immutable revisions, and memberships. It enforces checksums, owner/item composite references, non-null identities, and matched item/revision references.

Source IDs remain strings. Every source record and the envelope metadata are retained privately, including unknown fields and exact decimal-number values; JSON formatting/whitespace is not retained as a second file. The original input file is never changed. Original text/Unicode are preserved. Missing/null/empty/false/zero states remain distinguishable. Metadata-only records remain valid; known incompatible field types and identity conflicts are quarantined. No source link or relationship target is retrieved.

A content fingerprint excludes observation metrics, import times, and link-capture origin; capture provenance remains in private observations. An additive richer observation can become current; a sparse one cannot erase it, and changed nonempty content is retained as a reviewable conflict. Import absence never removes membership, and explicit user-removal markers are preserved. Source revisions cannot be updated in place.

## Reproduce the environment and tests

From the existing checkout root, with Python 3.12 (tested on 3.12.14 with SQLite 3.53.1):

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --cache-dir /tmp/chitragupta-pip-cache --index-url https://pypi.org/simple --require-hashes --no-deps -r requirements-build.lock
.venv/bin/python -m pip install --no-index --no-deps --no-build-isolation -e .
.venv/bin/python -m unittest discover -v
.venv/bin/chitragupta --help
```

`requirements-build.lock` pins the sole build dependency, setuptools 80.9.0, with both official PyPI release artifact SHA-256 hashes. Runtime and tests use the standard library; no pytest, web framework, or database SDK is required. TLS/hash verification stays enabled. Dependencies are fetched only during environment setup, never by import/test/application operations. The local project is installed without dependency resolution or an isolated unpinned build.

An initial `uv` isolated-build resolution failed although official release metadata was reachable; pip installed the same pinned dependency successfully. The supported recipe is therefore standard `venv`/pip with the hashed build lock, not a verification bypass or an additional package manager. Editable installation was tested; a built wheel was also installed into a separate fresh environment and all 62 tests passed there. The packaged migration was present and the wheel contained only application code/migration and distribution metadata.

## CLI: preview before writing

Choose the actual private local export path without copying it into the repository. These commands use `$EXPORT_FILE` as a local shell variable containing that path; never place its value, original filename, or real output records in documentation, test fixtures, screenshots, or logs.

```bash
.venv/bin/chitragupta import "$EXPORT_FILE"
.venv/bin/chitragupta import "$EXPORT_FILE" --database private/local-test.sqlite3
.venv/bin/chitragupta import "$EXPORT_FILE" --database private/local-test.sqlite3 --commit
.venv/bin/chitragupta import "$EXPORT_FILE" --database private/local-test.sqlite3 --commit
```

Use a newly chosen local test database, never an existing unrelated database. Commit requires `--database`; dry-run is the default. A nonexistent preview target remains nonexistent; preview of an existing application DB opens read-only and verifies the schema without migration. Commit explicitly applies/verifies local migrations, stages observations, then atomically finalizes visible items. No environment-supplied database URL or credential is read, and URI/remote database targets are refused. Existing DB files must already be private (no group/other permissions); new DBs use mode `0600`. Symlink/nonregular DB paths are refused. There is no server or authentication layer in this phase: the CLI is for a trusted local operator and private local filesystem.

Output is one aggregate JSON object: status, total, exclusive outcome counts, effect counts, quality counts, and fixed issue-code counts. No source body, IDs, author, URLs, file path, export owner, arbitrary field names, raw exception, or credentials are printed. Errors are fixed codes on stderr with exit status 2. Success/dry-run/replay return 0; a refused mixed-validity batch returns its aggregate summary and status 2.

A `replayed` result returns the original completed run's summary, including its historical insertion counts; it makes no new writes. Use a read-only preview to see present-state effects. Quality counters can overlap, but outcome and effect buckets each reconcile to the number of input positions. Unique identities are separate from repeated input rows.

For quarantined records, the default commit refuses the entire batch before creating a DB or changing an existing one. To intentionally retain all raw observations while committing only valid items:

```bash
.venv/bin/chitragupta import "$EXPORT_FILE" --database private/local-test.sqlite3 --commit --allow-partial
```

An operator may set `--owner` and `--collection` for local isolation; neither is inferred from imported metadata. These are trusted local arguments, not a replacement for later API authentication. Canonical identity spans an owner's collections, while replay keys and memberships are collection-specific.

## Recovery and cleanup

If interrupted after staging or during finalization, rerun the same file/owner/collection commit command. Staged input is durable, visible item changes roll back on finalize failure, and the same replay key resumes without duplicate observations. Finalization replans under the current write transaction, so an interleaved import cannot be silently overwritten using an old preview. Completed runs are reused.

The application does not automatically delete staging or run a schedule. Preview or explicitly remove only this owner's unfinished runs older than 24 hours:

```bash
.venv/bin/chitragupta cleanup-staging --database private/local-test.sqlite3
.venv/bin/chitragupta cleanup-staging --database private/local-test.sqlite3 --commit
```

The command never creates a missing DB, deletes completed provenance, touches another owner, or removes application items. Only expired staged/failed runs and their staged observations are eligible. A fresh run can be imported again from the unchanged input file after cleanup. For disposable acceptance databases, remove only the specific DB/directory you created after closing all connections; do not run broad cleanup over private data or delete the input export. `.venv/`, build outputs, and `private/` are ignored; none belongs in Git.

## Acceptance evidence P1-01 through P1-08

All automated fixtures are invented. Every test case denies `socket.socket`, `socket.create_connection`, and `socket.getaddrinfo`; CLI tests exercise the real entry logic under that sentinel. Private acceptance used the unchanged supplied file directly, outside the checkout, into a new ignored private DB, with the same outbound denial. Reports contain aggregates only.

| Criterion | Actual result |
| --- | --- |
| P1-01 | Full-file dry-run: 620 positions and unique identities, 618 text-bearing items, 2 metadata-only, 220 enriched/400 base, 0 quarantined. No DB created. |
| P1-02 | Commit: 620 items, revisions, memberships, and source observations, plus one completed run. Exact replay changed none of those counts. Existing-DB preview left DB bytes unchanged. All 620 raw records and envelope metadata matched the input. |
| P1-03 | Synthetic tests cover the five key profiles, strict types, missing/null/empty/zero/false, long Unicode/markup/instruction text, string IDs, arrays/link provenance, media alignment, and relationship context. |
| P1-04 | Safe rejection/quarantine of malformed/oversized/deep JSON, duplicate keys, non-finite values, count mismatch, wrong fields/elements, numeric IDs, URL-ID conflicts, invalid limits, and mixed batches; exact/one-over resource tests. |
| P1-05 | Tests prove replay safety, independent IDs despite equal text, duplicate/conflicting observations, metrics-only stability, additive promotion, sparse preservation, absent-row/removal safety, and capture-origin neutrality. |
| P1-06 | Tests prove repeat/checksum/future-schema handling, new/upgrade migration rollback, immutable revisions, composite ownership/item constraints, stage/finalize recovery, and interleaved finalization. Private SQLite integrity was `ok`, with zero FK violations. |
| P1-07 | Automated and private acceptance deny outbound calls; CLI tests verify redaction even on unexpected errors; new DB permissions `0600`; private file unchanged; source/credential/privacy scans passed across all 21 changed files before publication (no exported value/excerpt matches; only an explicitly invented unsafe-URL fixture resembles userinfo). |
| P1-08 | Commands above exercised. Editable suite: 62 passed, none skipped; isolated wheel suite: 62 passed, none skipped. Wheel resource/content check passed; seven Markdown files and 31 local references checked without errors. CLI preview/commit/replay/cleanup preview and installed help verified. |

## Review findings and resolution

A separate adversarial **self-review**, followed by failing regression cases and fixes, found:

1. Nullable composite FK components could allow an observation to reference a revision without its item. Added paired-nullability checks; mismatched/cross-owner references now fail.
2. SQLite rowid-table text primary keys permitted null IDs. Made internal IDs explicitly `NOT NULL`.
3. A link changing from text-extracted to structured capture could cause a false source conflict. Excluded capture origin from evidence comparison/fingerprints while preserving observation provenance.
4. Default binary-float JSON parsing rounded unknown decimal values. Added exact Decimal parsing/canonical number persistence, including staged recovery and envelope metadata.
5. An unexpected runtime exception could escape CLI redaction. Added a fixed fallback error response and regression test.
6. Cleanup of a missing target could create an empty DB, and invalid programmatic limits could undermine bounds. Both now fail safely before unintended writes/reads.
7. Nonregular inputs such as FIFOs could block before validation; they are now rejected before opening, with a regression test.
8. Planning initially keyed identity by external ID alone. It now includes the source namespace in lookup, duplicate detection, and unique-identity counts, with a source-independent contract regression test; no additional source adapter was implemented.

No failing test or known unresolved Phase 1A implementation defect remains from these checks. This is not an independent reviewer sign-off: no second reviewer assessed the implementation in this turn. Independent review remains a prerequisite to advancing the documented Phase 1B gate. Review the [source](../src/chitragupta/storage.py), [tests](../tests/test_storage.py), and changes before approval; there is no claimed live integration success.

## Phase 1B approval requirements

Do not start Phase 1B under Phase 1A approval. First obtain an independent review of the implementation/results and resolve any findings. Then request explicit permission for the exact `chitragupta-dev` endpoint/engine, scoped credentials supplied securely, permitted synthetic-only reads/writes, isolated scratch namespace/migration/FTS probes, runtime/cost bounds, recovery needs, and cleanup. Validate D1-01 through D1-06 and report unrun/blocked checks honestly.

Turso client/version, transaction/FTS compatibility, and target access remain unverified. No remote bookmarks or real library data are authorized. `chitragupta-personal`, paid AI/X calls, later UI/search/learning features, schedules, merge, and deployment remain excluded without their separately required approvals.
