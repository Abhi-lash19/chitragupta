# Phase 1A: offline ingestion usage and evidence

Published baseline evidence: 2026-10-15. Current staged-capture repair: 2026-10-16 (Asia/Calcutta). Implementation and review initially required working-tree-only changes. Following the same-workspace review PASS, the user explicitly authorized commit/push of all reviewed changes; no later-phase or live access is included. Scope is local ingestion only: no Turso client, live database operation, paid API, UI, search, learning queue, merge, or deployment.

**Current closure status (2026-10-18): PASS.** Independent D-33/D-34 review and private P1-01/P1-02 PASS are reconciled with owner-executed P1-08: eight migrations, 133/131/two expected skips, synthetic CLI/integrity and validated cleanup PASS. P1-07 risks remain accepted for local closure only. See [owner-executed P1-08 and final disposition](phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18). Historical results below retain their original checkpoint scope; no test rerun occurred in this reconciliation.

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

An initial `uv` isolated-build resolution failed although official release metadata was reachable; pip installed the same pinned dependency successfully. The supported recipe is therefore standard `venv`/pip with the hashed build lock, not a verification bypass or an additional package manager. Editable installation was tested; a built wheel was also installed into a separate fresh environment and all 92 tests passed there for the current sealing repair. All three packaged migrations were present and the wheel contained only application code/migration and distribution metadata.

## CLI: preview before writing

Choose the actual private local export path without copying it into the repository. These commands use `$EXPORT_FILE` as a local shell variable containing that path; never place its value, original filename, or real output records in documentation, test fixtures, screenshots, or logs.

```bash
.venv/bin/chitragupta import "$EXPORT_FILE"
.venv/bin/chitragupta import "$EXPORT_FILE" --database private/local-test.sqlite3
.venv/bin/chitragupta import "$EXPORT_FILE" --database private/local-test.sqlite3 --commit
.venv/bin/chitragupta import "$EXPORT_FILE" --database private/local-test.sqlite3 --commit
```

Use a newly chosen local test database, never an existing unrelated database. Commit requires `--database`; dry-run is the default. A nonexistent preview target remains nonexistent; preview of an existing application DB opens read-only and verifies the schema without migration. Commit explicitly applies/verifies local migrations, stages observations, then atomically finalizes visible items. No environment-supplied database URL or credential is read, and URI/remote database targets are refused. Existing DB files must already be private. POSIX uses mode `0600` plus `O_NOFOLLOW`; Windows requires a protected private parent/database DACL and creates them atomically when absent. Broad/inherited database ACLs, symlink/reparse targets, and nonregular DB paths are refused. There is no server or authentication layer in this phase: the CLI is for a trusted local operator and private local filesystem.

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

## Published baseline acceptance evidence P1-01 through P1-08

All automated fixtures are invented. Every test case denies `socket.socket`, `socket.create_connection`, and `socket.getaddrinfo`; CLI tests exercise the real entry logic under that sentinel. Private acceptance used the unchanged supplied file directly, outside the checkout, into a new ignored private DB, with the same outbound denial. Reports contain aggregates only.

| Criterion | Actual result |
| --- | --- |
| P1-01 | Full-file dry-run: 620 positions and unique identities, 618 text-bearing items, 2 metadata-only, 220 enriched/400 base, 0 quarantined. No DB created. |
| P1-02 | Commit: 620 items, revisions, memberships, source observations and current-observation selections, plus one completed run. Exact replay changed none of those counts. Existing-DB preview left DB bytes unchanged. All 620 raw records and envelope metadata matched the input. |
| P1-03 | Synthetic tests cover the five key profiles, strict types, missing/null/empty/zero/false, long Unicode/markup/instruction text, string IDs, arrays/link provenance, media alignment, and relationship context, including 38 missing-quote-context and 3 missing-reply-context warnings in repeated private acceptance (41 generic relationship warnings). |
| P1-04 | Safe rejection/quarantine of malformed/oversized/deep JSON, duplicate keys, non-finite values, count mismatch, wrong fields/elements, numeric IDs, URL-ID conflicts, invalid limits, and mixed batches; exact/one-over resource tests. |
| P1-05 | Tests prove replay safety, independent IDs despite equal text, duplicate/conflicting observations, metrics-only stability, additive promotion, sparse preservation, absent-row/removal safety, and capture-origin neutrality. |
| P1-06 | Tests prove repeat/checksum/future-schema handling, new/upgrade migration rollback, immutable revisions, composite ownership/item constraints, stage/finalize recovery, and interleaved finalization. Private SQLite integrity was `ok`, with zero FK violations. |
| P1-07 | Automated and private acceptance deny outbound calls; CLI tests verify redaction even on unexpected errors; new DB permissions `0600`; private file unchanged; source/credential/privacy scans passed across the focused repair diff before publication, with no private value/excerpt or credential matches. The original implementation scan covered 21 files. |
| P1-08 | Commands above exercised. Editable suite: 87 passed, none skipped; isolated wheel suite: 87 passed, none skipped. Wheel import/resource check passed, including both migrations. All seven project Markdown documents and their local references/anchors checked without errors. CLI preview/commit/replay/cleanup preview and installed help verified. |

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

These were baseline self-review results, not independent sign-off. Subsequent independent findings against `cc6d1dd` required the focused repair below; neither set of local checks establishes live integration success.

## Independent findings: focused repair

Validated against implementation commit `cc6d1ddfe2e81331cfd82dd6391795959ed6ed18`: fetched remote `main`, confirmed the initial checkout matched it, and inspected its actual source rather than the earlier documentation-only revision. The user authorized these Phase 1A fixes and push to `main`; no next-phase or live access is included.

Requirement-driven regressions in [test_review_fixes.py](../tests/test_review_fixes.py) were run before fixes and failed for each reported defect:

| Finding / requirement | Resolution and evidence |
| --- | --- |
| P1-05/P1-06: improved observations must refresh current quality/provenance without rewriting evidence | Select an immutable observation independently of the evidence revision. Clearing a derived-URL warning or improving structured-link provenance refreshes current reads; metrics can refresh without a new evidence revision. Original raw/normalized observations and revision snapshots remain unchanged. Poorer/conflicting input does not replace richer selected evidence/coverage. A failing adversarial case also proved that equal field-state counts can hide loss of a structured link; selection now preserves each link's capture strength. |
| P1-03: a valid quote/reply pointer is not target-body evidence | Emit `missing_relationship_context` plus `missing_quote_context`/`missing_reply_context` whenever a flag or pointer indicates the relationship. Tests include false/absent flags, valid pointers, target also present in the export, staging and replay. No target is fetched or inferred as read. |
| P1-06: captured input must be immutable, while finalization and explicit cleanup remain possible | SQL guards reject capture-field updates from staging onward and all completed result/run updates. Staged linkage remains writable for transactional finalization; explicit DELETE and expired-staging cleanup remain possible. Tests cover raw/normalized record data, envelope/digest, completed summary/status, recovery and rollback. |

The adversarial self-review additionally reproduced two integrity bypasses with failing regressions: SQLite `INSERT OR REPLACE` could rewrite a source revision, and extra raw rows could be appended to a completed file capture. The repair blocks both, also rejecting REPLACE of captures through either primary IDs or unique provenance keys. These guards preserve append-only evidence while leaving deliberate deletion possible; they do not introduce a full item-erasure feature.

### Migration and replay implications

- Additive `0001a_observation_integrity` adds owner/item/current-revision-bound observation selection, indexes and guards. **Original `0001_import_foundation.sql` and its checksum are unchanged.** Backfill selects compatible completed history without rewriting existing rows. Migration, backfill and ledger changes are one transaction; injected failure leaves the old schema/data intact.
- Evidence schema stays **1**; normalizer version becomes **2** for corrected context warnings. Reimporting a version-1 file appends one version-2 run/observation set, preserving old captures/summaries, without duplicating identical evidence revisions. Repeating version 2 replays. Old warning snapshots remain historical; reimport provides corrected observations. Migration alone does not reinterpret raw input.
- Back up an existing local DB before explicit upgrade. Read-only preview of an old DB returns `migration_required` without writes; an explicit local commit applies the additive migration. An older binary refuses the new unknown migration; recovery uses the retained backup, not a down migration or edited checksum.
- Recovery preserves captured adapter/normalizer versions. Same-version staging resumes atomically. A CLI reimport after the normalizer bump uses a new replay key; any old-version unfinished staging remains untouched and eligible for the existing explicit expiry cleanup. It is never silently relabeled or discarded.

### Repair verification and remaining review gaps

Complete offline suite: **87 passed**, none skipped, both editable and fresh isolated-wheel installations; the installed wheel imports independently and contains both migrations. Twenty-five new regressions supplement the 62 baseline tests. Existing migration tests now compare full preserved ledgers; cleanup fixtures capture old timestamps at creation instead of mutating captured history, retaining expired-completed-run coverage. Original ordinal and paired-nullability CHECK tests use staged rows so new completed-capture guards cannot mask their assertions. No acceptance requirement or validator was weakened.

A separate temporary synthetic harness loaded the actual `cc6d1dd` package from Git, reproduced stale provenance and missing valid-pointer warnings, and created a populated original-schema DB. After retaining a backup, the current code upgraded it with byte-equivalent historical row values, refreshed selected provenance, appended/replayed version-2 normalizations without duplicate evidence, and had zero FK violations. Committed synthetic upgrade tests also cover richer-history selection, failed backfill rollback, read-only refusal and old-version staged recovery.

Repeated private acceptance, with outbound sockets denied: **620** retained source records/items/revisions/memberships/selections, **618** text-bearing and **2** metadata-only, **220** enriched/**400** base, **0** quarantined, **38** quote and **3** reply context warnings. Exact replay changes no counts; preview changes no DB bytes; every raw record and envelope matches the unchanged input; integrity is `ok`, FK violations are zero and the DB is mode `0600`. Only aggregates leave the private test run.

At publication of `394701b`, no further implementation defect was known; the staged-capture finding below supersedes that assessment. That repair received an adversarial **self-review**, not independent re-review. Before Phase 1B, a reviewer other than the implementer must assess the selection policy, integrity guards (including REPLACE), migration/backfill rollback, versioned replay/recovery, and explicit deletion/cleanup boundaries. The supplied findings identify the reviewed baseline; reviewer identity/sign-off and independent assessment of this patch remain unrecorded. Guards cannot prove historical captures were not altered before upgrade or resist a privileged local operator disabling schema protections. Turso/client compatibility, including deferred FKs and triggers, is untested and remains Phase 1B work.

## Staged-capture integrity repair

Updated: 2026-10-16 (Asia/Calcutta). The initial repair/review was working-tree-only; the subsequent explicit user request authorizes commit/push. No PR, merge, deployment, live database access, or Phase 1B is authorized. Baseline: `394701b`. The new confirmed finding supersedes the earlier statement that no defect was known: staged captures still permit row insertion/deletion and operational-field changes, and recovery does not check completeness against the original input.

### Critical invariants and realistic failure scenarios

Defined before implementation:

| Invariant | Failure scenario / required behavior |
| --- | --- |
| Capture is sealed atomically as a complete set | A future code path or another SQLite connection appends/deletes a staged row or changes captured data/results after staging. Reject set/data changes after sealing; only finalization may write operational results. All positions count, including quarantined rows; zero-record imports are valid. |
| Finalize/recovery validates exactly the captured input | A legacy staged capture has missing/extra records, the right count with an ordinal gap, an inconsistent envelope, or substituted raw/normalized data. Compare declared/sealed/actual/input counts, contiguous ordinals and envelope/source observations; refuse without publishing any items or rewriting evidence. Never silently repair or truncate capture. |
| Recovery and cleanup have explicit, safe boundaries | A crash interrupts finalization, or owner-scoped expiry cleanup removes a staged run before finalization reloads it. Roll back visible work, return a fixed safe error for a vanished capture, and permit a fresh retry. Whole-run cleanup/explicit erasure may cascade-delete capture; ordinary record deletion may not. |
| Upgrade preserves evidence and existing gates | Existing valid completed/staged runs upgrade additively; previous migrations/checksums and source snapshots stay unchanged. Inconsistent legacy sets fail closed with transactional rollback; no live compatibility claim or independent approval follows from local tests. |

Planned verification: focused synthetic red/green regressions for those scenarios, the relevant existing migration/recovery/cleanup tests, then the complete offline suite. Tests should distinguish blocked mutation from safe refusal of already damaged legacy captures. No new service, dependency, or later-phase feature is needed. Pre-fix result: five focused tests ran; the valid-legacy control passed, while mismatch/mutation scenarios produced 14 assertion failures and the cleanup race produced one error. The published 87-test suite passed, demonstrating its coverage gap. Design milestone: use an additive per-run seal, validate incoming and staged observations, and keep operational result updates separate from capture. Implementation milestone: additive `0001b_capture_sealing` plus shared capture validation passes the focused tests and full offline suite. Verified results and limitations follow.

### Verified resolution and review status

- `0001b_capture_sealing` adds an immutable owner/run seal with the record count. Creation and sealing are one transaction. SQL guards prevent appending, deleting or unsealing captured records and reject staged result changes; previous guards still prevent capture-field changes even during finalization. Only `committing` may update operational links/results. Explicit parent-run deletion cascades remain the cleanup/erasure boundary; no full item eraser is introduced.
- Before sealing and before finalization under the write lock, validate strict declared count, actual count, contiguous ordinals, seal count (when sealed), and the supplied envelope's metadata, versions, file digest, raw/normalized observations and initial source issues. Refuse with `staged_capture_mismatch`; a run removed by concurrent explicit cleanup returns `staged_capture_missing`. Failed validation publishes no items and does not repair or overwrite evidence. Same-version recovery and replay remain idempotent.
- Both published migrations/checksums are unchanged; normalizer remains 2 and evidence schema remains 1. Migration backfills seals only after count/ordinal checks. Valid old completed and staged data remain readable/recoverable without source rewrites; bad legacy structure aborts the whole upgrade with its prior ledger intact. Repeated and failed migration, old-normalizer recovery, interleaved finalization, rollback and owner/expiry cleanup regressions all pass.

Verified commands: `.venv/bin/python -m unittest tests.test_staged_integrity tests.test_storage tests.test_review_fixes -q` (**64 passed**) and `.venv/bin/python -m unittest discover -q` (**92 passed**, none skipped). An independently installed wheel also passes all **92** tests, imports outside the editable source tree, and includes all three migrations. The five new functional tests cover the matrix above, plus empty captures, metadata-only/quarantined positions, unchanged history, rollback on invalid upgrade and safe cleanup retry. Existing CHECK assertions now use the unsealed capture window so sealing does not mask them; the namespace fixture declares its actual two-record input. No validator or acceptance criterion was loosened.

The supplied private export was **not rerun** for this change; the earlier 620-record evidence is historical. This pass uses invented fixtures with outbound sockets denied. Validation checked all seven Markdown documents and 36 local references/anchors, plus private-value/excerpt/credential scans of all ten changed files, with no findings; no raw export, DB, credential, build output or new service is part of it.

Adversarial **self-review** checked deletion/REPLACE/unsealing bypasses, staged versus operational writes, zero/partial records, exact decimal preservation, both legacy migrations, interleaving and cleanup races. No failing check or verified unresolved defect remains. No independent reviewer assessed this patch: independent re-review of sealing, legacy refusal/recovery and cleanup/erasure boundaries is required before accepting the repair or advancing to Phase 1B. Passing tests do not grant publication or live access.

Subsequent focused read-only same-workspace review: **PASS**, no confirmed blocking defects. It reran all 92 tests and separately blocked 110 SQL mutation attempts across staged/failed/committing/completed states with recursive triggers on/off. Six databases created by the published implementation upgraded and recovered/replayed correctly; three corrupted legacy shapes and three corrupted observations were refused. A KeyboardInterrupt during finalization rolled back and then resumed safely. All 26 project-file hashes, the index, HEAD and status remained unchanged by that review. This was a same-workspace review, not fully independent external sign-off. The user then explicitly authorized commit/push of all these changes; publication does not advance the external-review or Phase 1B gates.

Remaining limitations: sealing is a SQLite/application integrity boundary, not protection against a privileged operator dropping guards. Backfill cannot authenticate pre-upgrade history; same-version recovery additionally checks the supplied source. A structurally inconsistent legacy run intentionally blocks upgrade without deleting anything: retain a backup and the original export, restore trusted state or deliberately clean up a confirmed abandoned expired stage with the pre-upgrade version before retrying. Do not edit checksums, loosen validation, or silently discard evidence. Full item-level erasure, old-normalizer CLI dispatch and Turso/client behavior remain outside this fix; older binaries refuse the new migration, so rollback uses a trusted backup.

## Phase 1B approval requirements

### Native-Windows portability repair (2026-10-16)

Pre-fix Windows 11/Python 3.12.0 evidence: **14 passed, 76 errors, 2 failures** across 92 discovered tests. Two application defects caused the storage cascade: `os.O_NOFOLLOW` does not exist on Windows, and Windows `st_mode`/`chmod` do not represent DACL privacy. Two fixture defects were also confirmed: `Path.write_text()` used CP-1252 by default and the FIFO regression called unavailable `os.mkfifo`; the apparent byte-limit defect was the encoding mismatch, not importer logic.

The repair preserves the security intent instead of deleting checks. POSIX still uses exclusive `O_NOFOLLOW` creation, mode `0600`, and public-mode refusal. A small Windows-only standard-library security module uses the native security APIs to atomically create the database and newly needed parent directory with a protected DACL; it rejects final-path reparse points and any database DACL with trustees outside the current user, SYSTEM, Administrators, the exact AppContainer when present, and SQLite's exact current logon session. Tests also inspect the transient rollback journal. Synthetic JSON is always written as UTF-8, so exact/one-over byte bounds are platform-independent. POSIX retains the FIFO case; Windows uses a directory to prove nonregular input is refused before opening.

Post-fix evidence with SQLite 3.42.0: `py -3.12 -m unittest discover -q` **92 passed, none skipped**; the focused staged-integrity/storage/review command **64 passed**. The migrations and their checksums are unchanged. No authorized export path or ignored repository export location was available, so the private 620-record acceptance was not rerun. The pinned build dependency and wheel package were unavailable offline, so an isolated Windows wheel remains unverified. Independent review of this final portability plus sealing diff is still required. Detailed Phase 1B preparation remains in [Phase 1B readiness](phase1b-readiness.md); no Phase 1B work began.

### Reparse-test repair and fresh review disposition (2026-10-16)

The confirmed test defect was reproduced before repair: creating the database symlink failed with Windows error 1314, while the old regression caught the `OSError` and reported `OK`. The test is now split so an unavailable real symlink fixture is an explicit skip, never a pass. A deterministic Windows regression still exercises the `FILE_ATTRIBUTE_REPARSE_POINT` refusal before any open. Durable native tests additionally construct a protected DACL containing an Everyone allow ACE and prove both ACL validation and `Repository` reject it; the ordinary non-AppContainer descriptor path is checked to contain exactly the current user, SYSTEM and Administrators, with no package or low-integrity entry. The AppContainer creation path, inherited-file refusal, private parent/database creation and live rollback-journal ACL remain exercised.

Fresh Windows 11 / CPython 3.12.0 / SQLite 3.42.0 evidence: focused staged-integrity/storage/review suite **67 run, 66 passed, 1 explicitly skipped**; complete source-tree suite **95 run, 94 passed, 1 explicitly skipped**. The only skip is real filesystem symlink construction, unavailable with error 1314. Thus the reparse decision logic is tested, but rejection of an actual reparse object remains genuinely unexercised on this host. Static comparison confirms the POSIX `O_NOFOLLOW`, exclusive creation and `0600` path is unchanged; no current POSIX execution was available. No migration changed.

At that review checkpoint, final independent sign-off remained blocked for evidence rather than a reproduced application defect. `master_handover.md`, requested as earlier review input, was absent from the working tree and Git history. The private-export path had not yet been configured for the later authorized acceptance, and an offline Windows wheel build environment was absent: installed setuptools 70.1.1 did not satisfy the 80.9.0 build pin while cached artifacts were absent. An actual reparse fixture should be run on a Windows host where Developer Mode is already enabled or the ordinary user already has the required permission; this review does not justify elevation or a system-setting change. The complete changes still require a reviewer other than the implementer.

Do not start Phase 1B under Phase 1A approval. First obtain an independent re-review of the repaired implementation/results and resolve any findings. Then request explicit permission for the exact `chitragupta-dev` endpoint/engine, scoped credentials supplied securely, permitted synthetic-only reads/writes, isolated scratch namespace/migration/FTS probes, runtime/cost bounds, recovery needs, and cleanup. Validate D1-01 through D1-06 and report unrun/blocked checks honestly.

Current direct-client candidates and package/platform availability are documented in [Phase 1B readiness](phase1b-readiness.md), but the actual dev engine, repository transaction/FTS compatibility, and target access remain unverified. No remote bookmarks or real library data are authorized. `chitragupta-personal`, paid AI/X calls, later UI/search/learning features, schedules, merge, and deployment remain excluded without their separately required approvals.

### Final evidence-closure plan (2026-10-16)

An evidence-led final review of the actual working tree found no confirmed application defect and assigned PASS to P1-03 through P1-06. During closure preparation the complete Windows source-tree suite again ran **95 tests: 94 passed and one real-symlink fixture explicitly skipped with error 1314**; the four-test ACL/reparse focus ran three passes and that same skip. A newly authorized aggregate-only private acceptance closes **P1-01 and P1-02**: dry-run and fresh commit each account for 620 unique identities, 618 text-bearing and 2 metadata-only records, 220 enriched and 400 base records, with zero quarantine. Commit retained 620 items, revisions, memberships, source observations and current selections plus one completed run and a 620-record seal. Replay changed no counts; preview changed no DB bytes; all 620 raw/normalized observations and envelope metadata matched locally; integrity was `ok`, foreign-key and duplicate-group counts were zero, seven mutation guards held, and no socket call occurred. The export remained unchanged and the disposable DB was removed. P1-07 remains BLOCKED because this host cannot construct a real reparse object and no current POSIX runtime was available; P1-08 remains BLOCKED because the exact pinned setuptools 80.9.0 artifact is unavailable offline. `master_handover.md` is a ChatGPT Project Source and is not a repository prerequisite or blocker.

The final P1-07 probe used only the current unelevated token in a verified UUID-named system-temporary directory. Developer Mode was not configured/readable, the token did not list `SeCreateSymbolicLinkPrivilege`, file and directory symlinks failed with Windows error 1314, and a junction failed with error 5. Cleanup succeeded. The focused ACL/reparse run remained **3 passed, 1 explicit skip**, confirming the deterministic and native ACL paths but not an actual reparse object. For P1-08, pip 25.0.1 is a sufficient frontend for the selected `pip wheel` path, but installed setuptools is 70.1.1 and no repository, pip, uv, or ensurepip artifact supplies pinned 80.9.0; no wrong-version build was attempted. Exact safe cache-fill and offline-build steps are recorded in the closure checklist.

The owner subsequently accepted the missing real-Windows-reparse execution and fresh-POSIX-runtime verification **for local Phase 1A closure only**. Those checks remain skipped/unrun and are not claimed as passes. The accepted risk is bounded by the existing deterministic reparse regression, native Windows ACL/journal evidence, static preservation of the POSIX security path and historical POSIX results; it does not authorize security weakening, deployment, live access or Phase 1B. P1-07 is therefore locally closed under an explicit accepted-risk disposition. P1-08 remains blocked: a repeated local-only inventory found no pinned setuptools 80.9.0 artifact, so no Windows wheel was built or tested.

The finite operations, prerequisites, aggregate evidence, safe cleanup, and closure rules for these four gates are now in the [Phase 1A evidence-closure checklist](phase1a-closure.md). The repository-local [`chitragupta-review`](../.agents/skills/chitragupta-review/SKILL.md) skill defines how future reviews separate confirmed defects, missing verification, and explicitly accepted risk. None of this authorizes Phase 1B.
