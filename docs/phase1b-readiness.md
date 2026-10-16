# Phase 1B local readiness and dev-only execution plan

Status: local preparation only; **blocked from live execution**. Updated: 2026-10-16 (Asia/Calcutta). No Turso database was contacted, no client was installed, and no remote object or credential was created or inspected.

## Readiness result

The Phase 1A sealing implementation is present at `4a877ef`: `0001b_capture_sealing.sql`, shared capture validation in `storage.py`, and `tests/test_staged_integrity.py` cover sealed-set immutability, legacy mismatch refusal, recovery, empty/partial captures, and cleanup races. `0001_import_foundation.sql` and `0001a_observation_integrity.sql` have no diff from the `394701b` baseline.

The initial native-Windows run discovered all 92 tests but finished with 14 passed, 76 errors, and 2 failures. Root causes were separated rather than treated as one application failure: unconditional `os.O_NOFOLLOW` and POSIX mode enforcement were application portability defects; unconditional `os.mkfifo` and locale-default fixture writes were test defects; the byte-limit failure was a consequence of CP-1252 fixture bytes being read by the correctly UTF-8-only importer.

The repair keeps POSIX `O_NOFOLLOW` and `0600` checks unchanged. Windows now atomically creates the database and a newly needed private parent with a protected DACL, rejects broad/inherited database ACLs and final-path reparse points, and accounts only for the current user, SYSTEM, Administrators, the exact AppContainer (when present), and exact logon session used by SQLite's journal. Regressions verify private database/directory creation, refusal of an inherited public file, symlink/reparse refusal where constructible, and rollback-journal ACLs. Fixtures write UTF-8 explicitly; Windows uses a directory as its constructible nonregular input while POSIX retains the FIFO case.

Verified on Windows 11 with Python 3.12.0 and SQLite 3.42.0 after the reparse-test repair: full source-tree suite **95 run, 94 passed, 1 explicitly skipped**; focused sealing/storage/review suite **67 run, 66 passed, 1 explicitly skipped**. The skip records unavailable real symlink construction (Windows error 1314); deterministic reparse-attribute refusal, protected-but-broad DACL refusal, non-AppContainer descriptor construction and rollback-journal privacy all pass. A final unelevated disposable probe confirmed that Developer Mode is not configured/readable, the token has no listed symlink privilege, both symlink variants fail with error 1314, and a junction fails with error 5; cleanup succeeded. All three migrations are unchanged. A subsequent authorized aggregate-only private acceptance closes P1-01/P1-02 with 620 unique identities, 618 text-bearing and 2 metadata-only records, 220 enriched/400 base, zero quarantine, exact replay, unchanged preview DB bytes, complete provenance matches, no duplicate groups or FK violations, integrity `ok`, no socket calls, an unchanged export and completed disposable cleanup. Pip 25.0.1 can provide the selected wheel-build frontend, but the exact pinned setuptools 80.9.0 artifact is unavailable in the repository and inspected offline caches, so an isolated Windows wheel was not built or tested with the wrong version.

The independent-review gate is not satisfied. The false-pass defect is fixed: symlink setup failure is now an explicit skip, while deterministic reparse refusal and durable broad-DACL/non-AppContainer cases pass. A fresh evidence-led review also verified live rollback-journal privacy, rolled back an invalid combined legacy upgrade, and blocked seven additional seal/REPLACE mutations. It found no confirmed application defect. The owner explicitly accepted the still-unrun real-Windows-reparse and fresh-POSIX-runtime checks for local Phase 1A closure only; P1-07 therefore closes under that recorded risk without claiming either check passed. Final disposition remains **BLOCKED** on P1-08 because the exact pinned setuptools 80.9.0 artifact is unavailable locally and no isolated Windows wheel was built; reviewer-separation evidence also remains open. `master_handover.md` is a ChatGPT Project Source and is not a repository prerequisite. Phase 1B live execution must not begin before sign-off.

## Current Python client decision

The exact engine behind `chitragupta-dev` must be confirmed from trusted Turso configuration before selecting a client:

| Confirmed engine | Direct remote client candidate | Local compatibility finding |
| --- | --- | --- |
| Classic libSQL | Pin `libsql==0.1.11` | Official Turso Python guidance uses `libsql` for remote libSQL. PyPI publishes a CPython 3.12 Windows x86-64 wheel. Repository transaction, trigger, deferred-FK, FTS5, timeout, and unknown-commit behavior remain untested. |
| Turso Database (`--tursodb`) | Pin `turso-serverless==0.1.0` | Official guidance uses this pure-Python DB-API/HTTP client for direct remote Turso Database access. It is beta and supports Python 3.10+. Repository behavior and required SQL features remain untested. |

`pyturso==0.8.3` is the current stable local/embedded or sync client, not the default direct-remote choice for this gate. Its current PyPI release has no Windows wheel, so adopting it in this workspace would add a source-build/toolchain risk. The old `libsql-client==0.3.1` package is not selected: it was last released in 2024 and current official documentation directs new work to engine-specific clients.

These checks establish only current package/API/platform availability. They do not establish compatibility with Chitragupta's repository contract or with the actual dev engine. Do not add a runtime dependency or lockfile entry until the engine is confirmed and dependency installation is separately approved.

Sources checked on 2026-10-16: [official Turso Python quickstart](https://github.com/tursodatabase/turso-docs/blob/main/sdk/python/quickstart.mdx), [turso-serverless package source](https://github.com/tursodatabase/turso/blob/main/serverless/python/pyproject.toml), [turso-serverless 0.1.0 metadata](https://pypi.org/project/turso-serverless/0.1.0/), [libsql 0.1.11 files](https://pypi.org/project/libsql/0.1.11/), and [pyturso 0.8.3 files](https://pypi.org/project/pyturso/0.8.3/).

## Exact dev-only configuration contract

All values are server-side process settings. `.env*` is ignored, but a secret file is not required and must not be committed. The harness must validate every non-secret selector before constructing a client, and must never print the URL, hostname, or token.

| Setting | Required value / rule |
| --- | --- |
| `CHITRAGUPTA_DB_ENV` | Literal `dev` |
| `CHITRAGUPTA_TURSO_DATABASE_NAME` | Literal `chitragupta-dev` |
| `CHITRAGUPTA_TURSO_ENGINE` | Exact trusted value `libsql` or `turso`; determines the pinned client |
| `CHITRAGUPTA_TURSO_DATABASE_URL` | Exact endpoint supplied through the secret channel; scheme and normalized host must match the confirmed engine and allowlist |
| `CHITRAGUPTA_TURSO_EXPECTED_HOST` | Exact approved hostname obtained independently from trusted Turso configuration; no wildcard, substring, redirect, DNS discovery, or fallback |
| `CHITRAGUPTA_TURSO_AUTH_TOKEN` | Short-lived, revocable token scoped only to the existing `chitragupta-dev` database and the approved SQL operations |
| `CHITRAGUPTA_PHASE1B_ALLOW_REMOTE` | Literal `YES_PHASE1B_DEV_ONLY`; absent by default and checked before client creation |
| `CHITRAGUPTA_PHASE1B_RUN_ID` | Fresh UUID recorded in the local run manifest; used in every synthetic owner, collection, row, and scratch-object name |
| `CHITRAGUPTA_PHASE1B_MAX_SECONDS` | Approved positive bound; proposed maximum 900 seconds |
| `CHITRAGUPTA_PHASE1B_MAX_REQUESTS` | Approved positive bound; proposed maximum 200 HTTP/database requests |

The token must not grant organization/platform administration, database creation/deletion, access to any other database, or a route to `chitragupta-personal`. If Turso cannot issue that scope, stop and request a narrower disposable target; do not accept a broader token silently. A target URL containing `personal`, a database-name mismatch, a redirect, missing settings, an unrecognized engine, or a host mismatch must fail before network activity. Offline fakes prove these refusal paths; they must never probe forbidden resources.

## Critical invariants and realistic failure scenarios

| Invariant | Failure scenario and required response |
| --- | --- |
| Exact dev target only | A copied token points to another database or the URL redirects. Validate environment, name, engine, scheme, and exact host before client creation; disable redirects where the client permits; stop without fallback or discovery. |
| Synthetic isolation | Existing dev rows or objects could be overwritten by fixed Phase 1A table names. Apply actual migrations only to a verified empty `chitragupta-dev` or an explicitly approved disposable database-level branch; otherwise stop. Use a unique run ID for every row and prefixed FTS probe. |
| Same repository semantics | A driver autocommits DDL, omits deferred FK checks, handles `INSERT OR REPLACE`/triggers differently, or loses a transaction on timeout. Compare local and remote outcomes; any divergence in required integrity behavior blocks the architecture. |
| No ambiguous retry | The connection drops after a commit request and the client cannot say whether it committed. Stop writes, reconcile by deterministic run ID in a read-only operation, and retry only after the state is known. Never create a second run speculatively. |
| Migration history is exact | A pre-existing or partial ledger, checksum drift, unsupported trigger, or bad backfill appears. Roll back if the engine can prove rollback; otherwise stop and preserve evidence. Never edit a checksum or skip a migration. |
| Cleanup is ownership-scoped | A cleanup query could match pre-existing rows or tables. Delete only exact run-ID rows and drop only scratch objects listed in the pre-write manifest; abort on unexpected ownership/counts. Never delete the database. |
| Bounds are enforced | Request count, runtime, response size, timeout, rate limit, or cost risk exceeds approval. Stop immediately, record the last unambiguous operation, and perform only approved reconciliation/cleanup. |
| Secrets and evidence stay private | An exception or driver log could expose URL/token/data. Redact diagnostics, log only aggregate outcomes and hashed target identity, and never persist credentials in repository files or test output. |

## Synthetic test scope

After both the independent Phase 1A sign-off and explicit live approval, run D1-01 through D1-06 in this order:

1. Offline configuration tests: missing/wrong/personal target, redirect, malformed URL, unknown engine, and absent opt-in all refuse before a mocked network call.
2. A single read-only identity/capability preflight against the exact endpoint: record only engine/server/client versions, hashed target identity, existing object names/counts needed to prove emptiness/isolation, TLS result, and supported limits. Stop if the target is not empty enough for fixed-name migrations and no disposable branch was approved.
3. Apply the unmodified `0001`, `0001a`, and `0001b` scripts through the same ordered/checksummed migration runner. Exercise fresh migration, repeat/no-op, checksum refusal, populated `0001`→`0001a`→`0001b` upgrade, failed backfill rollback, deferred composite FKs, triggers with recursive triggers on/off, REPLACE prevention, seal mutation prevention, and staged recovery/refusal.
4. Run the repository contract with invented Unicode, large decimal-string IDs, metadata-only and quarantined positions, two owners, replay, rollback, timeout/error injection, and deterministic unknown-commit reconciliation. No real export values may be used.
5. Create one disposable FTS5 table/index set prefixed `cg_p1b_<run_id>_`; test create, parameterized insert, literal query, update, delete, rebuild, and drop. Do not implement Phase 2 search.
6. Record aggregate pass/fail/blocked results, client/engine versions, request/runtime bounds, residue check, and cleanup result. A reviewer other than the implementer decides pass, design change, or blocked.

Read-only credentials are insufficient for steps 3–5 and must be reported as blocked, not passed. Unsupported transactions, constraints/triggers, or FTS5 block the current Turso design; they do not authorize a substitute service.

## Safe cleanup procedure

Before the first write, save an ignored local manifest containing the run ID, hashed target identity, the pre-existing object inventory, every planned scratch object, and zero secret values. Use the synthetic owner `phase1b:<run_id>` and collection/run identifiers containing that same UUID.

On a normal or failed run:

1. Stop new writes and resolve every unknown commit outcome by exact run ID.
2. In one transaction where supported, delete only rows owned by `phase1b:<run_id>` through the application parent/owner boundaries; verify cascades, zero matching rows, and foreign-key integrity.
3. Drop only `cg_p1b_<run_id>_*` FTS objects that are listed in the manifest and whose definitions match the test harness. Abort rather than broaden a pattern.
4. Leave the three application migrations and empty application tables in place on the named dev database. Dropping them requires an additional explicit destructive-cleanup approval and proof that the database was empty before this run. Never delete the database itself under Phase 1B.
5. Re-inventory objects and exact run-ID rows, record aggregate zero-residue evidence, revoke the short-lived token, and remove the ignored local manifest/credential material through a recoverable local process.

If isolation, ownership, or commit state cannot be proven, do not issue cleanup SQL. Preserve the manifest, revoke the token, and request manual review.

## Approvals and credentials still required

Before any connection, the owner must provide or explicitly approve all of the following:

- independent Phase 1A reviewer identity, findings, and resolved disposition for the sealing and Windows portability changes;
- confirmation whether `chitragupta-dev` is classic libSQL or Turso Database, its exact endpoint/hostname, and whether it is empty/disposable or has an approved database-level scratch branch;
- permission to install and pin the matching client, build the local adapter/harness, and run its offline tests;
- a short-lived least-privilege database token supplied outside Git/chat/logs, with synthetic SELECT/INSERT/UPDATE/DELETE and the exact CREATE/DROP/trigger/FTS/migration operations approved;
- explicit permission for the live D1-01–D1-05 sequence, the 900-second/200-request (or replacement) bounds, and the cleanup rules above;
- separate destructive approval if application migration tables must be removed rather than retained empty;
- an independent D1-06 compatibility review after execution.

No approval in this list permits real bookmark import, access to `chitragupta-personal`, database creation/deletion, paid AI/X calls, Phase 2 work, deployment, scheduling, staging, commit, or push.
