# Phase 1A evidence-closure checklist

Status: the [independent review of `0001d`–`0001f`](#independent-review-of-0001d0001f-2026-10-18) (2026-10-18, first review by a session that implemented none of them) **FAILED**. Two high defects remain. (A) An empty `staged` run can still be moved to `committing` and then `completed`, so the D-30 forged-replay end state is reachable without a completed INSERT. (B) Deleting the observation and setting the current revision to NULL makes the next conflicting import select its body. Both work with the FK pragma on. P1-08 stays **BLOCKED**. Earlier: the [final offline closure review](#final-offline-closure-review-2026-10-18) (2026-10-18) **FAILED**. It found two new confirmed high defects: completion forged by inserting a `completed` run, and item identity rebound through `INSERT OR REPLACE`. Both, plus the matching DELETE paths, are now [repaired by additive `0001f`](#insertreplacedelete-guard-repair-2026-10-18). Review by a session that implemented none of `0001d`–`0001f` is pending, and P1-08 is still **BLOCKED**. Its review of `0001d`/`0001e` is same-session self-review. P1-08 is **BLOCKED** because the guard-exception edit was denied. Earlier: the independent closure review **FAILED** on two confirmed defects: a high-severity sealing bypass (P1-06) and a low-severity Windows owner check (P1-07). Both were [repaired with regressions](#repairs-after-independent-review-2026-10-18). The [independent re-review](#independent-re-review-of-the-repairs-2026-10-18) **FAILED**: the P1-07 repair passes, but a four-statement forged completion remains for P1-06 (high). That residual is now [repaired by additive `0001d`](#p1-06-residual-repair-2026-10-18). A later investigation confirmed a high current-selection binding defect that applies when a writer leaves foreign keys off; it is [repaired by additive `0001e`](#current-selection-binding-repair-2026-10-18). **Independent review of both is pending.** The P1-08 rerun is **BLOCKED** by the local guard hook. The earlier wheel evidence (`d77beb04…`/`31831bb9…`) no longer matches the tree. P1-07 carries two explicitly accepted verification risks. **Phase 1A is not closed.** Prepared 2026-10-16; updated 2026-10-18 (Asia/Calcutta). This checklist closes only P1-01, P1-02, P1-07, and P1-08 for the current Phase 1A tree. It does not authorize Turso, Phase 1B, real remote data, dependency downloads, publication, security weakening, or deployment.

Use the repository-local [`chitragupta-review`](../.agents/skills/chitragupta-review/SKILL.md) skill for the closure review. Identify the reviewed source exactly by commit plus working-tree status or by a local SHA-256 manifest that includes untracked implementation files. If implementation changes after a result, rerun every affected item.

## Checks completed while preparing this checklist

- `quick_validate.py` reports the repository-local skill valid.
- The current Windows source-tree suite runs 95 tests: 94 pass and the real-symlink fixture is explicitly skipped with error 1314. The focused Windows ACL/reparse set runs four tests: three pass and the same fixture skips.
- Static package discovery finds `chitragupta`, `windows_security.py`, the `migrations/*.sql` package-data declaration, and all three migrations.
- Ten repository instruction/document files contain 55 local Markdown paths; all resolve. This path check does not claim semantic or rendered-document validation.
- No approved export environment variable or repository `private/` directory is present. The host is Windows, so POSIX execution is unavailable.
- Installed setuptools is 70.1.1 rather than the pinned 80.9.0; `build`, `wheel`, the pinned cached artifact, and a repository `dist/` directory are absent. Pip 25.0.1 supplies the selected build frontend, but the exact pinned setuptools artifact is still required. No dependency download or wheel build was attempted.
- Current private acceptance closes P1-01 and P1-02: dry-run and commit each account for 620 unique identities, 618 text-bearing and 2 metadata-only records, 220 enriched and 400 base records, and zero quarantines. Fresh commit created 620 items, revisions, memberships, source observations and current selections plus one completed run and one 620-record seal. Exact replay changed no counts; preview changed no database bytes; all 620 raw/normalized observations and envelope metadata matched locally; duplicate groups and foreign-key violations were zero; integrity was `ok`; seven capture/evidence mutation attempts were blocked; no socket call occurred; the export remained unchanged; and the disposable database was removed.

These results preserve the current PASS evidence for P1-03 through P1-06 and supporting P1-07/P1-08 evidence. They do not close the unchecked boxes below.

## Shared rules

- Run offline. Deny outbound socket creation during import acceptance, as in the existing test harness.
- Keep the private export outside the repository. Never record its path, filename, digest, records, identifiers, or excerpts; retain only aggregate results.
- Use a new, explicitly named disposable directory for each acceptance run. Verify its resolved absolute path before cleanup. Never delete the export or use broad/glob cleanup.
- A skipped required check remains **BLOCKED** unless the authorized owner explicitly accepts the precisely recorded verification risk for a bounded closure scope. A reproducible invariant violation is **FAIL**. Do not weaken validation or add speculative tests.
- Record OS, Python, SQLite, package/build-tool versions, exact command shape with private paths redacted, aggregate output, and cleanup disposition.

## P1-01 — private 620-record dry-run

Prerequisites: the authorized unchanged export is locally available through a path supplied outside Git/logs, and the operator authorizes a local read-only acceptance run.

- [x] Run the real CLI dry-run without `--database` under the outbound sentinel.
- [x] Confirm 620 positions and unique identities, 618 text-bearing and 2 metadata-only items, 220 enriched and 400 base records, and zero unexpected quarantine.
- [x] Confirm no database or other persistent output was created and the export was not changed.
- [x] Record aggregates only. A format/count mismatch is investigated as a possible defect; it is never forced through by relaxing validation.

Closure: all four checks pass against the identified current tree. **P1-01 PASS.**

## P1-02 — private commit, replay, provenance, and integrity

Prerequisites: P1-01 passes; local write approval for the same private export; a new private disposable database path; enough space for a backup if the run must be retained for review.

- [x] Commit once with the real CLI and verify 620 items, revisions, memberships, import records, and current-observation selections plus one completed run.
- [x] Repeat the identical command and verify replay creates no new run, item, revision, membership, or observation.
- [x] Run preview against the existing database and verify its bytes and logical counts do not change.
- [x] Locally compare every stored raw observation and envelope field with the input without emitting values; confirm SQLite `integrity_check` is `ok` and `foreign_key_check` returns no rows.
- [x] Confirm the capture seal count is 620 and the completed capture rejects set/data/`REPLACE` mutation through the current guards.
- [x] Close all connections. After evidence is accepted, remove only the verified disposable database and its sidecars; retain the export untouched. If target identity is uncertain, do not delete anything.

Closure: all checks pass on the same current tree and input as P1-01. **P1-02 PASS.**

## P1-07 — platform security and privacy

Windows prerequisite: a host allowed to create a real file symlink or another representative final-path reparse object inside a disposable private directory.

Current-host evidence (2026-10-16): a read-only query could not find/read
`AllowDevelopmentWithoutDevLicense`, and the current token does not list
`SeCreateSymbolicLinkPrivilege`. In a UUID-named directory directly below the
system temporary directory, file- and directory-symlink creation both failed
with Windows error 1314 (`ERROR_PRIVILEGE_NOT_HELD`), and junction creation
failed with Windows error 5 (`ERROR_ACCESS_DENIED`). No system setting or
privilege was changed or requested. No reparse object was created, and the
verified disposable directory was removed. The focused four-test source-tree
run then produced three passes and one explicit error-1314 skip: protected
private creation, live rollback-journal privacy, inherited-public and
protected-but-broad ACL rejection, deterministic reparse-attribute refusal,
and the non-AppContainer descriptor path passed; only the real symlink remained
unexercised. An initial invocation without `PYTHONPATH=src` failed to import the
package; the corrected source-tree invocation is the test result, while that
first failure is an environment/setup failure.

- [ ] Run `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_storage.StorageTests.test_database_symlink_is_rejected_or_explicitly_unexercised -v` (with `PYTHONPATH=src`); closure requires `ok`, not `skipped`.
- [ ] Confirm the real object is rejected as `unsafe_database_path` before SQLite opens it. Retain the deterministic attribute regression as supporting, not substitute, evidence.
- [ ] Rerun native protected/private, protected-but-broad, inherited-public, AppContainer/non-AppContainer, and live rollback-journal ACL checks.

POSIX prerequisite: a supported POSIX host with Python 3.12 and SQLite, using the identified current tree.

- [ ] Run the full offline suite and confirm the symlink and FIFO checks execute rather than skip.
- [ ] Confirm new database mode `0600`, public-mode refusal, exclusive `O_NOFOLLOW` behavior, and private rollback-journal mode while a write transaction is active.
- [ ] Confirm no private values or credentials appear in the diff, test output, logs, or build context.

Original evidence condition: close without risk acceptance only if the Windows
real-reparse and current POSIX security checks pass. That condition was not met;
the explicit accepted-risk disposition below is the sole basis for local P1-07
closure. Static proof that the POSIX branch is unchanged is preservation
evidence, not a substitute passing runtime result.

Accepted-risk disposition (2026-10-16): the owner explicitly accepts, **for
local Phase 1A closure only**, the missing execution of (1) rejection against a
real Windows reparse object and (2) a fresh POSIX runtime verification. The
unchecked checks above remain unrun/skipped and are not reported as passing.
Supporting evidence is limited to the current Windows deterministic reparse
attribute regression, native DACL and rollback-journal checks, the 94/95 current
Windows suite, static preservation of the POSIX `O_NOFOLLOW`/`0600` path, and
historical POSIX suite/wheel evidence. This does not prove behavior against a
real reparse object on the current host or execute the current tree on POSIX.
It does not authorize weakening or removing any security check, deployment,
live access, or Phase 1B. **P1-07 PASS for local Phase 1A closure under this
explicit accepted-risk scope.** A future deployment or cross-platform release
must obtain fresh platform evidence or make a separate explicit risk decision.

## P1-08 — Windows wheel and reproducible commands

Prerequisites: an offline cache containing the hash-pinned `setuptools==80.9.0` artifacts and the packaging frontend needed by the chosen documented build command. Do not download dependencies without separate approval.

Current-host evidence (2026-10-16): `pyproject.toml` and
`requirements-build.lock` both require exactly `setuptools==80.9.0`, and the
lock contains the two approved SHA-256 hashes. Python 3.12 has pip 25.0.1 and
its `wheel` command supports `--no-build-isolation`, `--no-deps`, `--no-index`,
and `--find-links`, so a separate `build` or `wheel` package is not required for
the selected build path. However, installed setuptools is 70.1.1; `build` and
`wheel` are absent; no wheel or source archive exists in the repository; pip
reports no cached setuptools artifact; the inspected pip/uv cache locations
contain no matching artifact; and ensurepip contains only its bundled pip
wheel. The required 80.9.0 artifact is therefore the precise missing offline
prerequisite. No build was attempted with the wrong version.

A repeated local-only inventory after the P1-07 risk decision found the same
state: no repository artifact, pip/uv cache entry, or ensurepip bundle provides
`setuptools==80.9.0`; installed setuptools remains 70.1.1 and pip remains
25.0.1. Therefore P1-08 is still **BLOCKED**, not failed, and no wheel build or
test was attempted.

Historical only; not needed after the 2026-10-17 cache finding below. Do not
run this without separate download approval. If such approval is ever given,
use the project interpreter instead of `py`:

```powershell
$cache = 'C:\path\to\private-offline-build-cache'
New-Item -ItemType Directory -Path $cache
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -m pip download --only-binary=:all: --no-deps --require-hashes `
  -r C:\task\chitragupta\requirements-build.lock --dest $cache
Get-FileHash -Algorithm SHA256 (Join-Path $cache 'setuptools-80.9.0-py3-none-any.whl')
```

For the pinned wheel, the reported SHA-256 must be
`062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922`,
which is already present in the lock (the other locked digest, `f36b4740…`,
is the source archive; earlier text here wrongly assigned it to the wheel).
A missing or different digest stops the build; do not substitute another
setuptools version or disable hash checking.

2026-10-17 read-only inventory: pip's HTTP cache under the current user
profile already holds a 1,201,486-byte `setuptools-80.9.0-py3-none-any.whl`
body (`WHEEL` generator setuptools 80.9.0, tag `py3-none-any`) whose SHA-256
is the locked wheel digest above. The cache-fill download is therefore not
needed: copying that body to a private find-links directory as
`setuptools-80.9.0-py3-none-any.whl` and re-checking its digest supplies the
offline artifact. The remaining P1-08 prerequisite is explicit approval to
create the disposable build/install environments, run the offline hashed
install and `pip wheel`, and install the built wheel; project rules and the
local command guard forbid those steps without it. No environment, wheel or
copy was created.

After comparing that digest with `requirements-build.lock`, the closure run may
create disposable build/install virtual environments, install the lock with
`--no-index --no-deps --require-hashes --find-links $cache`, assert setuptools
80.9.0, and invoke `pip wheel --no-index --no-deps
--no-build-isolation`. Network-deny the build and installed-wheel checks. Keep
all environments and wheel output under one validated disposable directory and
remove only that directory after review.

- [x] Create disposable build and install environments outside the repository; install build requirements from the offline cache with hash checking and no dependency resolution.
- [x] Build one wheel from the identified current tree without network access. Keep build outputs outside the repository.
- [x] Inspect the wheel inventory: application modules include `windows_security.py`; package data includes `0001`, `0001a`, and `0001b`; no tests, private data, credentials, databases, caches, or unrelated files are present.
- [x] Install only that wheel into a fresh offline environment and run the full current suite (originally 95 tests, now 118) against the installed package, including the platform checks applicable to that host.
- [x] From outside the source tree, verify import, `chitragupta --help`, preview, commit, replay, cleanup preview, and migration-resource loading with invented fixtures.
- [x] Record wheel SHA-256, interpreter/build-tool versions, aggregate tests, and inventory result. Delete only the verified disposable environments/artifacts after review, or retain the wheel at an explicitly approved local path.

P1-08 run (2026-10-18, owner-authorized one-time disposable environments,
no downloads):

- **Source identity:** working tree on `phase1b/libsql-compatibility` at HEAD
  `6a7af3d`, including uncommitted and untracked files.
- **Source manifest:** SHA-256 of each build input, from `git ls-files
  --cached --others --exclude-standard` filtered to `pyproject.toml`,
  `README.md`, `requirements-build.lock`, `src/` and `tests/` (27 files).
  Each line is `<sha256>  <path>`, sorted by path and joined with newlines. The
  digest of the joined lines is
  `d77beb04c6ddaafe2b61c94d9c036b47f57edeccab7cbcd9686908329b1ac6b1`. The
  tree was copied outside the repository, so no build artifact touched the
  working tree.
- **Build dependency:** the cached `setuptools-80.9.0-py3-none-any.whl`, SHA-256
  `062d3422…f306922`, matches the lock. It was installed with `--no-index
  --no-deps --require-hashes --no-cache-dir --find-links <cache>`.
- **Environments:** both created from the project interpreter (base CPython
  3.12.0, SQLite 3.42.0), with ensurepip's bundled pip 23.2.1.
- **Network:** disabled by configuration, not by an OS firewall: `--no-index`,
  `PIP_CONFIG_FILE=NUL`, and `HTTP(S)_PROXY` pointing at a dead loopback port.
  The test suite applies its own socket sentinels.
- **Build:** `pip wheel --no-index --no-deps --no-build-isolation` produced
  `chitragupta-0.1.0-py3-none-any.whl`, 33,155 bytes, SHA-256
  `31831bb9c26ff28a09338ad9c8cc5fc19ca4896d751ffa52d848dd81ecccf039`.
- **Inventory:** 10 modules (`windows_security.py`, `hrana_http.py` and
  `libsql_compat.py` included), the three migrations, and 5 dist-info files.
  There are no tests, keys, databases, caches or JSON. Every packaged file is
  byte-identical to the working tree.
- **Installed-wheel suite:** run from a copy of `tests/` outside the source
  tree, with no `PYTHONPATH`; `chitragupta` imports from the environment's
  `site-packages`. **118 run, 116 pass, 2 skipped**: the accepted real-symlink
  fixture (Windows error 1314, P1-07), and the native `libsql` comparison,
  because the optional `phase1b` extra is intentionally not installed.
- **CLI (installed `chitragupta.exe`, invented 3-record export):** `--help`
  works. Preview gives `dry_run` with no database. Commit gives `completed`,
  replay gives `replayed`, and cleanup preview gives `dry_run` with 0 expired.
  All exit codes are 0, and all three migrations load from package data.
- **Cleanup:** the environments, copies and invented database were removed
  after resolved-path checks. The built wheel, the cached setuptools wheel and
  the manifest are kept only in the session scratchpad, which is not an
  approved durable location.
- **Guard hook:** the local command guard was relaxed temporarily, with owner
  approval, for this directory only. It was restored byte-for-byte (SHA-256
  `e00f3ffb…4d8b`) and re-verified to block.

Closure: the isolated installed-wheel checks pass with all three migrations
and the Windows module present. **P1-08 PASS**, as implementer evidence
pending the final independent review below.

## Final review closure

- [ ] A reviewer other than the implementer inspects the identified final diff and the new P1-01/P1-02/P1-07/P1-08 evidence using `chitragupta-review`.
- [ ] Every P1 criterion is PASS; no confirmed defect, mandatory skip, or unverified artifact remains.
- [ ] Accepted risks, if any, have explicit owner approval in `docs/decisions-and-progress.md`.
- [ ] Progress documents report exact evidence and do not imply Phase 1B or publication approval.

Only then may Phase 1A be recorded PASS. Phase 1B still requires its own explicit approval.

### Independent closure review (2026-10-18)

**Result: FAIL.** The boxes above stay unchecked.

**Reviewer.** Claude Code (`claude-opus-5-5`), in a separate session that
authored none of the reviewed changes. It is the same AI tool as the
implementer, so the owner decides whether this satisfies the
reviewer-separation gate. One finding set came from a read-only subagent of
this session. Each finding was reproduced again by the reviewer before it was
recorded.

**Scope.** No implementation change, installation, environment creation, real
data or Turso access occurred. Phase 1A modules and all three migrations equal
`main`.

- **Reviewed tree:** HEAD `6a7af3d` plus the working tree.
- **Environment:** project `.venv`, Python 3.12.0, SQLite 3.42.0.

**Tests.**

- **Focused:** `tests.test_storage tests.test_staged_integrity
  tests.test_review_fixes tests.test_ingestion` gives **95 run, 94 pass,
  1 skip**. The skip is the symlink fixture, error 1314, already covered by
  the P1-07 accepted risk.
- **Full suite:** **118 run, 117 pass, 1 skip**.

**P1-08 artifact, verified.**

- **Source manifest:** recomputed by the documented method, it reproduces
  `d77beb04…` over 27 files.
- **Wheel:** the retained wheel's SHA-256 is `31831bb9…`.
- **Build dependency:** the cached setuptools wheel `062d3422…` appears in
  `requirements-build.lock`.
- **Inventory:** 18 entries: 10 modules, 3 migrations and 5 dist-info files.
  There are no tests, keys, databases or JSON. Every module is byte-identical
  to the tree, and the console script is `chitragupta.cli:main`.
- **Extracted-wheel test run:** the wheel was extracted, not installed, and
  run with the project interpreter from a copy of `tests/`. It gives
  **118 run, 117 pass, 1 skip**, and `-m chitragupta --help` works.
- **Not re-executed:** the fresh-environment install and the entry-point CLI
  run. They remain implementer evidence, because environment creation is not
  approved for this review.

**P1-01 and P1-02.** Only the recorded aggregates were inspected. They were
not rerun, because real data is excluded from this review.

**Confirmed defect: high (P1-06, sealing invariant and recovery bypass).** A
second ordinary SQLite connection can run one `UPDATE import_runs SET
status='completed', summary_json=…` on a sealed staged run, skipping
`committing` and finalization.

- **Effect:** every later `commit_export` of that source reports the forged
  summary as `replayed`, with 0 items. Finalization then refuses, and cleanup
  never selects the run. Only an explicit run deletion recovers it.
- **Violated invariant:** [phase1a.md](phase1a.md): "only finalization may
  write operational results." This is not the documented
  privileged-operator limitation, because no guard is dropped.
- **Related weakness:** the record-result guard keys on the mutable run
  status. Flipping `staged`→`committing`→`staged` lets a record's outcome be
  edited. Finalization overwrites those columns, so no lasting corruption was
  shown.
- **Reproduction:** invented data in a scratch directory outside the
  repository; output `b0 … ALLOWED`, `b1 … replayed | items: 0`.
- **Narrowest correction (needs approval):** add an additive `0001c` trigger
  that refuses `completed` unless the previous status is `committing`,
  `summary_json` is set and no record of the run has a NULL `effect`, plus
  one regression. A scratch check shows normal finalization leaves no NULL
  effects. Existing checksummed migrations stay unchanged.

**Confirmed defect: low (P1-07, owner check).**
`windows_security.private_path_permissions` accepts any owner whose SID text
*starts with* the current SID, for example `…-1001` and `…-10011`.

- **Reproduction:** invented SIDs with a patched descriptor. The
  prefix-extended owner is accepted; an unrelated owner is refused.
- **Impact:** a database or parent directory pre-created by such an account
  passes the privacy check, and its owner keeps implicit `WRITE_DAC`. This
  requires a prefix-colliding account with write access to the target
  location before first creation.
- **Correction:** match the owner token exactly (for example `O:<sid>D:`),
  plus one regression.

**Verified without findings.**

- Atomic staging and sealing, with contiguous ordinals enforced.
- Blocking of append, delete, unseal and `REPLACE` on a sealed capture.
- Recovery re-verification against the source.
- Owner-scoped replay and cleanup.
- `BEGIN IMMEDIATE` serialization and the cleanup-race retry.
- The unchanged POSIX `O_NOFOLLOW`/`0600` path.
- Protected DACL creation, refusal of broad or inherited ACLs, and live
  rollback-journal privacy.

**Unverified risk.** After the parent ACL check, a different local account
with write access to the grandparent could swap the private parent directory
before SQLite opens the file. Reproducing this needs a second local account,
which is unavailable.

**Remaining gates.**

1. Approved repairs for both defects, with the original reproductions
   passing.
2. Re-review of those repairs by a non-implementer.
3. The owner's decision on reviewer separation.

The P1-07 accepted risks are unchanged.

### Repairs after independent review (2026-10-18)

The owner approved repairing exactly the confirmed defects. These are
implementer evidence; independent re-review is pending.

**P1-06 (high): migration `0001c_run_status_transitions`.** It is additive,
and `0001`/`0001a`/`0001b` are byte-identical to `main`.

- **Reviewer's proposal, evaluated:** refusing `completed` unless the prior
  status is `committing`, the summary is set and no effect is NULL is
  necessary but not sufficient. A second connection could still go
  `staged`→`committing`, hand-set every record's effect (allowed while
  committing), then set `completed`. Such a connection usually runs without
  `PRAGMA foreign_keys`, so it could also write dangling item ids.
- **Adopted trigger:** status may change only `staged`→`committing`,
  `staged`/`committing`→`failed`, or `committing`→`completed`. Completion
  also requires `summary_json` and `completed_at`, an effect on every record,
  and, for every record carrying a normalized item, an existing
  `item_revisions` row for its item and revision.
- **Also closed:** the review's related weakness (`committing`→`staged`, then
  editing record results).
- **Still allowed:** legitimate finalization, recovery of a staged run, replay
  and cleanup. No code sets `failed` today; it remains an allowed abandonment
  state that cleanup handles.
- **Regression:** `test_run_status_cannot_skip_or_forge_finalization`.

**P1-07 (low): exact owner match.** `private_path_permissions` now requires
the descriptor to start with `O:<current SID>`, followed by the next SDDL
section (`G:`, `D:`, `S:`) or the end.

- **Regression:** `test_windows_owner_must_be_exactly_the_current_user`, with
  invented SIDs on a patched descriptor.

**Evidence.**

| Check | Result |
| --- | --- |
| Before the fixes | The new subtests failed: all three forgeries were allowed, and the `…-10011` owner was accepted. |
| After the fixes | They pass. |
| Reviewer's original probes, run unchanged | `owner_prefix.py`: prefix and unrelated owners are refused. `forged_completion.py`: a0 is still blocked, and the a1 `committing`→`staged` flip is now refused (`invalid_run_transition`), which ends that script before b0. b0 (`staged`→`completed`) is covered by the regression's "skip finalization" case. `effect_check.py`: normal finalization completes with 0 NULL effects. |
| Populated upgrade | A database migrated to `0001b` with a completed run upgrades to `0001c`, verifies, replays, and has no FK violations. |
| Focused (`test_storage`, `test_staged_integrity`, `test_review_fixes`, `test_ingestion`) | **97 run, 96 pass, 1 skip** (symlink, error 1314). |
| Full suite | **121 run, 120 pass, 1 skip**. |

**Remaining.**

- Non-implementer re-review of both repairs.
- Rerun P1-08 on the new tree. Environment creation needs fresh owner
  approval; the 2026-10-18 authorization was one-time.
- The owner's decision on reviewer separation.
- The parent-directory swap risk stays unverified.

### Independent re-review of the repairs (2026-10-18)

**Phase 1A closure: FAIL. P1-08: BLOCKED.** The boxes in "Final review
closure" stay unchecked.

**Reviewer and conduct.**

- Same separate Claude Code (`claude-opus-5-5`) review session as above. It
  authored none of the repairs.
- No source, test or configuration change; no download, credential, Turso
  access or real data.

**Tests and reproductions.**

- **Environment:** project `.venv`, Python 3.12.0, SQLite 3.42.0.
- **Suite:** focused selection (all six test modules) and full suite each
  give **121 run, 120 pass, 1 skip** (symlink, error 1314).
- **Original reproductions, rerun:**
  - `owner_prefix.py`: prefix and unrelated owners are refused.
  - `forged_completion.py`: the a1 status flip raises
    `invalid_run_transition`.
  - b0 alone (`staged`→`completed` in one statement) is blocked, and a later
    legitimate commit completes with 2 items.

**Verified invariants.**

- **P1-07 owner match:** the exact match is correct. It accepts only
  `O:<sid>` followed by `G:`/`D:`/`S:` or the end.
- **Legitimate finalization:** `staged`→`committing`→`completed` in one
  transaction is allowed by the trigger.
- **Populated upgrade:** a `0001b` database (scratch probe, invented data)
  with one completed run and one interrupted staged run upgrades to `0001c`
  and verifies. Recovery of the staged run completes, replay and a fresh
  commit/replay work, 3 of 3 runs complete, FK violations are 0 and
  integrity is `ok`.
- **Earlier migrations:** `0001`/`0001a`/`0001b` equal `main`.

**Confirmed defect: high (P1-06, not closed by `0001c`).** The trigger
requires only that each record's `item_id`/`revision_id` name *some* existing
revision. It does not check that the revision belongs to that record's
identity or matches its sealed content.

- **Forgery path:** a second ordinary connection runs four plain statements
  in one transaction, on a staged later export whose identities already
  exist:
  1. set the run to `committing`;
  2. link each record to its item's current, older revision, with effect
     `unchanged`;
  3. set the run to `completed` with a forged summary;
  4. commit.
- **Result:** the run completes and later commits report `replayed`. The
  export's changed text is never stored as a revision (0 revisions). Without
  the forgery, the same flow completes and stores it (1 revision).
- **Reproduction:** scratch `forged_relink.py`, with a `--control` run.
- **Same invariant as before:** "only finalization may write operational
  results". No guard is dropped.
- **Narrowest correction (needs approval):** in `0001c`, or an additive
  successor if `0001c` must stay frozen, also require for each linked record:
  - the item's `namespace` and `external_id` equal the record's
    `normalized_json`;
  - the revision's `schema_version`, `original_text` and `content_json` equal
    the sealed normalized values.

  Add one regression from this probe. The digest itself cannot be
  recomputed in SQL.

**P1-08: BLOCKED (missing verification, not a defect).**

- **Prepared offline in the review scratchpad:**
  - a new source manifest: 28 files, `8155867ecfe079564f1feb0323ab26682e1577264a84736a05f2bc15d0dc435c`;
  - the cached setuptools wheel, re-verified (`062d3422…`, in the lock).
- **Why the run stopped:** the owner approved the rerun, but the local guard
  hook (unchanged, `e00f3ffb…4d8b`) refused `-m venv`. Project rules forbid
  working around it, so no environment, wheel or install was created.
- **The earlier wheel `31831bb9…`** no longer represents the tree.
- **Prerequisite:** the owner relaxes the guard for the disposable directory
  for this run, or runs the documented commands. The P1-08 run would also
  need repeating after the P1-06 repair.

**Remaining gates.**

1. Approval and repair of the P1-06 residual.
2. Non-implementer re-review of that repair.
3. The P1-08 rerun on the final tree.
4. The reviewer-separation decision.

### P1-06 residual repair (2026-10-18)

The owner approved repairing the re-review's P1-06 residual. The session
that re-reviewed `0001c` implemented this repair, so this is **implementer
evidence**. A different reviewer must re-review it.

**Fix:** additive migration `0001d_run_completion_evidence`. `0001`–`0001c`
are unchanged, so no database that already applied `0001c` sees a checksum
change. It adds one `BEFORE UPDATE OF status` trigger.

- **What completion now requires:** each record carrying a normalized item
  must link to an item with that record's `namespace` and `external_id`. The
  linked revision must have its `schema_version`, and content equal to the
  sealed `normalized_json` content apart from each link's `origin`.
- **Why it ignores `origin`:** finalization reuses the revision with the
  record's own content digest, and the digest ignores link origin. A revision
  can therefore legitimately differ from the record only in link origins.
- **Refusal:** `invalid_run_completion`.

**Regressions.**

| Test | Before the fix | After the fix |
| --- | --- | --- |
| `test_completion_requires_each_record_linked_to_its_own_evidence` (stale-revision and other-item links, from the re-review probe) | Both subtests failed (`IntegrityError not raised`) | Both refused; the database is unchanged, and a later legitimate commit stores the changed revision, then replays |
| `test_completion_reuses_a_revision_that_differs_only_in_link_origin` (protects the legitimate shared-digest path a naive content check would break) | — | Passes |

**Probes.**

- **`forged_relink.py`:** refused (`invalid_run_completion`). The control run
  and the post-refusal commit both store the changed revision.
- **Earlier reproductions:** b0 blocked; prefix owner refused; 8/8
  close-framing cases succeed.
- **Populated upgrades:** `0001b`→`0001d` and `0001c`→`0001d` each recover an
  interrupted pre-upgrade staged run, replay, and commit fresh data. 3 of 3
  runs complete, with 0 FK violations and integrity `ok`.

**Results.**

- **Environment:** project `.venv`, Python 3.12.0, SQLite 3.42.0.
- **Focused:** `test_staged_integrity test_review_fixes test_storage
  test_libsql_compat test_hrana_http` gives **95 run, 94 pass, 1 skip**,
  including the native `libsql` in-memory migration and the Hrana loopback
  contract.
- **Full suite:** **123 run, 122 pass, 1 skip** (symlink, error 1314).
- **Hrana loopback:** the migration session now uses 50 HTTP requests (two
  more), within the 200-request bound.

**Open risk (corrected 2026-10-18; see [current-selection
repair](#current-selection-binding-repair-2026-10-18)).** As first written,
this note overstated the finding. The probe's second connection had
`PRAGMA foreign_keys` off. With the pragma on, every repoint, including the
same-item one, is refused. With it off, cross-item and cross-owner repoints
were also possible, a confirmed high defect, now repaired by `0001e`. The
same-item case remains an owner decision.

The repair guarantees that a completed run's records point to their own
captured evidence. It does not authenticate which revision is selected as
current.

**Remaining gates.**

1. Non-implementer re-review of `0001d`.
2. The P1-08 rerun on the final tree, which needs the guard relaxed for one
   disposable directory, or the owner to run it.
3. The reviewer-separation decision.

### Current-selection binding repair (2026-10-18)

The owner approved repairing the confirmed current-version/observation
integrity defect. The session that implemented `0001d` implemented this
repair, so this is **implementer evidence**. It needs separate independent
review.

**Branch.** `phase1b/libsql-compatibility`, at the same commit as `main`
(`520c886`, PR #2's merge of `13c2fbc`, which includes `0001d`). `main` was
not modified.

**Reproduction before the fix.** Scratch probes `sel/selection_probe.py` and
`sel/downstream.py`, run on invented data with a second SQLite connection.

| Second-connection write | `foreign_keys=ON` | `foreign_keys=OFF` (SQLite default) | Next legitimate import (OFF) |
| --- | --- | --- | --- |
| Item 1 current → item 2's revision | refused (FK) | **allowed** | **`inserted`: conflicting body selected** |
| Item 1 current → another owner's revision | refused (FK) | **allowed** | **`inserted`: conflicting body selected** |
| Item 1 observation → item 2's record | refused (FK) | **allowed** | `conflict`; `migrate` later fails `foreign_key_violation` |
| Item 1 current → its other genuine revision | refused (deferred FK) | allowed | `conflict`, original kept; `migrate` fails closed |
| Control (no write) | — | — | `conflict`, original kept |

**Violated approved invariants.**

- [data-and-ingestion.md](data-and-ingestion.md) lines 101, 103 and 133: the
  current revision belongs to this item and owner; composite keys bind the
  owner, item, selected revision and record.
- Rule 5 and D-06 (conservative selection): a changed body stays a conflict.
- Severity: **high** (invariant bypass). No cross-owner read was observed,
  because joins are owner-scoped.
- The approved threat model already covers a second connection without the
  FK pragma: see `0001c`'s header and [phase1a.md](phase1a.md).

**Fix.** Additive `0001e_current_selection_binding`; `0001`–`0001d` are
byte-identical to `main`. Its triggers work without the FK pragma:

- item identity (owner, id, namespace, external id) is immutable, and the
  application never updates it;
- an item's current revision, on insert or update, must be one of that
  item's own revisions for the same owner, or NULL;
- a selected observation, on insert or update (including upsert), must be
  that owner's item at its current revision, through a record of the same
  owner, item and revision.

Choosing another revision of the *same* item stays possible. That is the
Phase 2 user-selection path, and the owner asked to preserve it.

**Regression.**
`test_current_selection_stays_bound_to_owner_and_item_without_foreign_keys`.

- **Refused writes:** six cases: another item's revision, another owner's
  revision, moving an item to another owner, an observation of another item,
  an observation of a non-current revision, and an observation for another
  owner.
- **Before the fix:** all six failed (`IntegrityError not raised`).
- **After the fix:** all six are refused with the database unchanged. The
  same-item selection is allowed. The next conflicting import stays
  `conflict` with the original selected, then replays, and
  `foreign_key_check` is empty.

**Probes after the fix.**

- **Selection probe:** cross-item and cross-owner writes are refused
  (`invalid_current_revision` / `invalid_current_observation`) with the FK
  pragma off or on.
- **Downstream probe:** every case now matches the control.
- **D-28 probes:** relink still blocked; b0 blocked; prefix owner refused;
  8/8 close-framing cases succeed.
- **Upgrades:** databases at `0001b`, `0001c` and `0001d` each upgrade to
  `0001e`. Each recovers an interrupted pre-upgrade staged run, replays and
  commits fresh data: 3 of 3 runs complete, 0 FK violations, integrity `ok`.

**Results.**

- **Environment:** project `.venv`, Python 3.12.0, SQLite 3.42.0.
- **Focused and full suite** (every test module): **124 run, 123 pass,
  1 skip** (symlink, error 1314). This includes the native `libsql`
  in-memory and Hrana loopback migration tests.
- **Hrana:** the migration session uses 56 HTTP requests, within 200.

**Not changed: owner decision.** A second connection *without* the FK pragma
can still switch an item to another genuine revision of the same item. That
leaves the observation pointing at the old revision. Ordinary imports then
behave like the control, and `migrate` fails closed with
`foreign_key_violation`. A database trigger cannot tell this apart from a
legitimate selection, so the owner must accept it or design authenticated
selection (Phase 2).

**Remaining gates.**

1. Independent review of `0001d` and `0001e`, by someone who implemented
   neither.
2. The P1-08 rerun on the final tree. It is **BLOCKED**: there is no current
   environment authorization, and the guard refuses `-m venv`.
3. The owner decisions on same-item switching and reviewer separation.

### Final offline closure review (2026-10-18)

**Phase 1A: FAIL.** Two new confirmed high defects; P1-08 is BLOCKED. The
"Final review closure" boxes stay unchecked.

**Reviewer and independence.** Claude Code (`claude-opus-5-5`), in the same
session that implemented `0001d` and `0001e`. The owner's decision makes a
*separate* implementation session count as independent, but this session is
not separate. Its review of `0001d`/`0001e` is therefore **self-review**, and
the independence gate for those two migrations stays open. Its earlier
reviews of D-26/D-27 remain independent.

**Branch and conduct.**

- **Branch:** `phase1b/libsql-compatibility` at `520c886` (= `main`). The
  D-29 changes are uncommitted; `main` was not modified.
- **Conduct:** no code change, download, credential, Turso access or real
  data.

**Owner decisions recorded (2026-10-18).**

- Same-item version switching is accepted for Phase 1A.
- The 4 MiB response cap is approved.
- Cross-host routing stays blocked.
- The synthetic TLS key is approved for tests only.
- A separate implementation session qualifies as independent review.

**Verified (project `.venv`, Python 3.12.0, SQLite 3.42.0).**

- **Tests:**
  - focused Phase 1A (`test_staged_integrity test_review_fixes test_storage
    test_ingestion`): **100 run, 99 pass, 1 skip**;
  - Phase 1B (`test_libsql_compat test_hrana_http`): **24/24**;
  - full suite: **124 run, 123 pass, 1 skip** (symlink, error 1314).
- **Original reproductions:**
  - the P1-06 one-statement and relink forgeries are refused
    (`invalid_run_completion`), and later legitimate commits store the
    changed revision;
  - P1-07 prefix and unrelated owners are refused;
  - `0001e` cross-item, cross-owner and observation repoints are refused
    with the FK pragma off or on, and the next import matches the control;
  - 8/8 Hrana close-framing cases succeed.
- **Upgrades:** from `0001b`, `0001c` and `0001d` to `0001e`, each recovers
  an interrupted pre-upgrade staged run, replays and commits: 3 of 3 runs,
  0 FK violations, integrity `ok`.
- **Revisions:** `item_revisions` rows cannot be updated
  (`immutable_revision`), so the revision-side bindings hold.

**Confirmed defect 1: high (forged completion via `INSERT`).** `0001c` and
`0001d` guard only `UPDATE OF status`, so a second connection can insert a
run that is already `completed`.

- **Probe:** a forged summary for an export the owner never imported, with
  no records and no seal. The later real import returned `replayed`, stored
  0 of its 2 items, and the run cannot be cleaned up. The control imports
  all items.
- **Violated invariant:** the P1-06 invariant ([phase1a.md](phase1a.md):
  only finalization may complete a run). The same gap exists on `main`.
- **Reproduction:** scratch probe `final/insert_completed.py`, with
  `--control`.
- **Narrowest correction (needs approval):** an additive trigger refusing
  `INSERT` into `import_runs` unless the status is `staged` and
  `summary_json`/`completed_at` are NULL. The application only inserts
  `staged` runs.

**Confirmed defect 2: high, cross-owner (identity rebinding via `REPLACE`).**
`0001e`'s `immutable_item_identity` is `UPDATE`-only. `INSERT OR REPLACE
INTO items` with an existing item id deletes and re-inserts the row, which
skips the guard. That is the same bypass `0001a` closed for revisions,
records and runs.

- **Probe, owner move:** the item moved to another owner while the original
  owner's revisions, records and observation still referenced it (4 FK
  violations). The original owner's next import treated the identity as new
  (`inserted`) and selected a conflicting body.
- **Probe, external-id change:** rebinds identity the same way.
- **Control:** a plain `UPDATE` is refused, and the next import is
  `conflict`.
- **Violated invariants:** owner-scoped identity (D-02,
  [data-and-ingestion.md](data-and-ingestion.md) lines 101/133) and
  conservative selection (D-06).
- **Reproduction:** `final/replace_item.py`.
- **Narrowest correction (needs approval):** an additive `BEFORE INSERT ON
  items` trigger refusing an existing `id` or owner/namespace/external-id.
  This is the `0001a` no-replace pattern; the application inserts only after
  a lookup miss.

**Accepted limitations (owner decisions, not defects).**

- Same-item version switching by a connection that leaves the FK pragma off.
  Imports then match the control, and `migrate` fails closed.
- The 4 MiB response cap.
- Cross-host `base_url` refusal (the session stops).
- The committed synthetic TLS key, for tests only.
- The P1-07 real-reparse/POSIX gaps (D-19).

**P1-08 rerun: BLOCKED (missing verification, not a defect).**

- **Prepared:** a source manifest over 30 files,
  `e29824391687a2e74e97d5a3d0df2a50e0ca3066db6e370dde53f5c964dc4c7e`, and
  the cached setuptools wheel (`062d3422…`, in the lock).
- **Why it stopped:** the owner authorized a narrow, temporary guard
  exception, but Claude Code's permission system denied the edit to
  `.claude/hooks/guard_commands.py`. The unchanged guard then refused
  `-m venv`, and the denial was not worked around.
- **State afterwards:** no environment, wheel or install was created, and
  the guard is byte-identical (`e00f3ffb…4d8b`).
- **Prerequisite:** the owner applies the exception (or permits the edit),
  or runs the documented commands, on the tree after the two repairs above.

**Remaining gates.**

1. Approved repairs for confirmed defects 1 and 2, with regressions.
2. Review of `0001d`, `0001e` and those repairs by a session that implemented
   none of them.
3. The P1-08 rerun on the final tree.

### Insert/replace/delete guard repair (2026-10-18)

The owner approved repairing the final review's two high defects. This
session implemented `0001d`, `0001e` and this repair, so everything below is
**implementer evidence**. It needs review by a session that implemented none
of them.

**Branch.** `phase1b/libsql-compatibility` at `520c886` (= `main`), with the
work uncommitted. `main` was not modified.

**Reproduced before the fix.** Scratch probes in `final/`, invented data, a
second connection with `PRAGMA foreign_keys` off:

- **`insert_completed.py`:** inserting an already-`completed` run was
  allowed. The real import then returned `replayed` with 1 of 3 items. The
  control imports all 3.
- **`replace_item.py`:** `INSERT OR REPLACE INTO items` moved an item to
  another owner (4 FK violations) or changed its external id. The next
  import then selected a conflicting body; the control `UPDATE` was refused.
- **`delete_paths.py`** (the requested DELETE check):
  - deleting an item, or deleting it and re-inserting it for another owner,
    had the same effect as `REPLACE`: the conflicting body was selected;
  - deleting the current revision left the item with no current revision;
  - deleting a completed run and re-inserting it as `completed` was another
    forged-completion route.

**Fix.** Additive `0001f_insert_delete_guards`; `0001`–`0001e` are
unchanged. Its triggers work without the FK pragma:

| Trigger | Refuses |
| --- | --- |
| `new_runs_start_staged` | Inserting a run that is not `staged`, or one with a summary or completion time |
| `no_replace_item` | Inserting an item over an existing id or owner/namespace/external id, or reusing an id that revisions or records still reference. This also covers `REPLACE`. |
| `item_delete_restrict` | Deleting an item that revisions, records, observations or memberships still reference |
| `revision_delete_restrict` | Deleting a revision that is current, or referenced by a record or observation |

Path coverage:

- **INSERT/REPLACE:** covered above. `REPLACE` on runs, records and
  revisions was already refused by `0001a`.
- **UPDATE:** covered by `0001a` and `0001c`–`0001e`; revisions are fully
  immutable.
- **DELETE:** items and in-use revisions are now restricted. Sealed records
  were already protected (`0001b`).

**Regression.**
`test_runs_and_item_identity_cannot_be_forged_by_insert_replace_or_delete`.

- **Refused cases (six):** inserting a completed run, inserting a staged run
  that already has a result, replacing an item for another owner, replacing
  an item's external id, deleting an item, and deleting the current
  revision.
- **Before the fix:** all six failed (`IntegrityError not raised`).
- **After the fix:** all six are refused with the database unchanged. The
  target export then imports with 4 items, a conflicting import stays
  `conflict` with the original revision, replay works, and
  `foreign_key_check` is empty.

**Probes after the fix.**

- **The three new probes:** every forgery path is refused, and every
  downstream import matches the control.
- **Earlier probes:** all unchanged (P1-06 relink and b0, P1-07,
  `0001e` selection, 8/8 close framing).
- **Upgrades:** from `0001b`, `0001c`, `0001d` and `0001e` to `0001f`, each
  recovers an interrupted pre-upgrade staged run, replays and commits fresh
  data: 3 of 3 runs, 0 FK violations, integrity `ok`.

**Results.**

- **Environment:** project `.venv`, Python 3.12.0, SQLite 3.42.0.
- **Focused:** Phase 1A (`test_staged_integrity test_review_fixes
  test_storage test_ingestion`) **101 run, 100 pass, 1 skip**; Phase 1B
  (`test_libsql_compat test_hrana_http`) **24/24**, including the native
  `libsql` and Hrana loopback migrations.
- **Full suite:** **125 run, 124 pass, 1 skip** (symlink, error 1314).
- **Hrana:** the migration session uses 61 HTTP requests, within 200.

**Remaining limitations (not defects of this repair).**

- **Deleting a selected observation** stays possible. It is a same-item
  selection change, covered by the owner's accepted same-item decision, and
  imports behave like the control.
- **Deleting a whole run** stays the explicit cleanup/erasure boundary. With
  the FK pragma off, its cascade does not run and orphan rows remain.
  `migrate` then fails closed, and a re-import creates a fresh run.
- **History before the upgrade:** guards cannot prove that rows written
  before the upgrade, for example by an earlier forged insert, are genuine
  (see [phase1a.md](phase1a.md)).

**P1-08: BLOCKED (missing verification).**

- **Prepared:** the disposable folder holds a 31-file source copy (manifest
  `31db959f01931a111a21d61764bc1c1d08835cda26e19044ef7340daa6084088`) and
  the hash-verified setuptools wheel (`062d3422…`, in the lock).
- **Why it stopped:** the owner-approved temporary guard exception, scoped
  to that folder with `--no-index` still required, was denied again by
  Claude Code's permission system as self-modification. It was not worked
  around.
- **State afterwards:** the guard is unchanged (`e00f3ffb…4d8b`), and no
  environment, wheel or install was created.

**Remaining gates.**

1. Review of `0001d`, `0001e` and `0001f` by a session that implemented none
   of them.
2. The P1-08 rerun on the final tree. Either the owner runs the documented
   steps, or applies the guard exception and allows the session to run.

### Independent review of `0001d`–`0001f` (2026-10-18)

**Phase 1A: FAIL.** Two confirmed high defects remain. P1-08 is
**BLOCKED**. The "Final review closure" boxes stay unchecked.

**Reviewer and conduct.**

- **Reviewer:** Claude Code (`claude-opus-5-5`), in a new session that
  implemented none of `0001d`, `0001e` or `0001f`. Under the owner's D-30
  decision, this counts as independent review.
- **Tree:** `phase1b/libsql-compatibility` at `520c886` (= `main`), plus
  the uncommitted working tree.
  - `0001`–`0001d` and every Python source equal `main`.
  - Source manifest (documented method, 31 files):
    `31db959f…4088`, the same as D-31's.
- **Conduct:**
  - no source, test, migration or guard change;
  - no download, install, environment, credential, Turso access or real data.
  - Probes ran on invented data in this session's scratchpad (`review/`).
    The guard hook is unchanged (`e00f3ffb…4d8b`).

**Tests (project `.venv`, Python 3.12.0, SQLite 3.42.0).**

| Run | Result |
| --- | --- |
| Full suite (`unittest discover`) | **125 run, 124 pass, 1 skip** (symlink, error 1314). 61–65 Hrana requests per session. |
| Phase 1A focused (`test_staged_integrity`, `test_review_fixes`, `test_storage`, `test_ingestion`) | **101 run, 100 pass, 1 skip** |
| Phase 1B focused (`test_libsql_compat`, `test_hrana_http`) | **24 run, 24 pass** |

**Verified without findings.**

- **Twelve further bypass attempts are refused,** with the FK pragma off
  and on. Each is a plain-DML attempt that the regressions do not
  enumerate:
  - `UPDATE OR REPLACE` of item identity;
  - `INSERT OR REPLACE` of a run or revision;
  - a new revision reusing an existing digest;
  - reopening a completed run;
  - deleting a sealed record or a seal;
  - relinking a completed record;
  - `REPLACE` of an observation onto another item's record;
  - re-inserting an item over a referenced id;
  - deleting an in-use item or a record-referenced revision.
- **Legitimate paths:** databases at `0001b`, `0001c`, `0001d` and `0001e`,
  populated by the same code with the older migration set, each upgrade to
  `0001f`. Each then recovers an interrupted pre-upgrade staged run (1
  conflict, 1 inserted), replays both exports and commits a partial export.
  All four end with 3/3 runs completed, 0 FK violations and integrity `ok`.
- **Accepted limitations behave as recorded.** Same-item switching and
  whole-run deletion by an FK-off connection each make the next commit fail
  closed (`foreign_key_violation`). Deleting only the selected observation
  leaves the next conflicting import as `conflict`.
- **`0001d` design:** omitting `original_text` is correct. The content
  digest does not cover it, so legitimate revision reuse would break if it
  were compared.

**Confirmed defect A: high (forged completion, D-30 #1 not closed).**
`0001f` blocks only the one-statement form. A second ordinary connection,
**with or without** `PRAGMA foreign_keys`, can still:

1. insert a `staged` run carrying another export's replay key, with no
   records;
2. set it to `committing`;
3. set it to `completed` with a forged summary.

`0001c`/`0001d` check only records, so their conditions are vacuous for an
empty run.

- **Effect:** the owner's later real import returns `replayed` and stores
  0 of 2 items. Cleanup cannot select the run. This is the D-30 #1 end state.
  The control imports 2 of 2.
- **Violated invariant:** [phase1a.md](phase1a.md) "only finalization may
  write operational results". Not an accepted risk: no guard is dropped,
  and nothing is erased.
- **Reproduction:** scratchpad `review/probes.py`, cases A and A2.
- **A database-only correction is insufficient.** Requiring a seal can be
  met by inserting a zero-count seal (A2), and zero-record imports are
  valid ([phase1a.md](phase1a.md)). SQL also cannot recompute the file digest.
- **Narrowest correction (needs approval):** before returning `replayed`,
  `commit_export` re-verifies the completed run with the existing
  `_capture(owner, run, envelope)` check and fails closed on mismatch.
- **Scratch feasibility:** the check refuses both forged runs
  (`staged_capture_mismatch`), and verifies a genuine replay and a genuine
  empty-export replay.

**Confirmed defect B: high (current selection removed, D-29/D-31 impact).**
`0001e` allows `current_revision_id` to become NULL. A second connection,
**with or without** the FK pragma, can make two writes:

1. delete the item's observation (accepted on its own);
2. set `current_revision_id` to NULL.

`migrate` and `foreign_key_check` still pass.

- **Effect:** the next import of a changed body plans `inserted` and selects
  the conflicting body. The control stays `conflict` with the original kept.
- **Same state D-31 refused:** "deleting the current revision left the item
  with no current revision". Here it is reached by UPDATE.
- **Outside the owner's same-item acceptance:** that acceptance is
  conditioned on imports matching the control and `migrate` failing closed.
  Here, neither holds.
- **Violated invariant:** D-06 conservative selection.
- **Reproduction:** `review/probes.py` case B. NULL alone with FKs off fails
  closed, and observation deletion alone matches the control.
- **Narrowest correction (needs approval):** an additive trigger refusing
  non-NULL→NULL `current_revision_id` while `import_records` still reference
  the item. Whole-run erasure, followed by item erasure, keeps a valid
  deletion order.
- **Scratch feasibility:** the trigger refuses the attack with FKs off and
  on; normal, promote and conflict imports still pass.

**P1-08: BLOCKED (missing verification, not a defect).**

- **Not run:** the run needs disposable environments, `pip install` and
  `pip wheel`.
  - The guard refuses `venv`/`ensurepip` and `pip install/wheel`
    ([guard](../.claude/hooks/guard_commands.py)).
  - No new environment approval was given.
  - Any result would be superseded once A/B are repaired.
- **Last valid evidence:** the `31831bb9…` wheel. It predates `0001c`–`0001f`
  and does not represent this tree.

**Remaining gates.**

1. Approved repairs of A and B, with regressions.
2. Their review by a session that did not implement them.
3. The P1-08 rerun on the final tree.
