# Phase 1A evidence-closure checklist

Status: **P1-01 through P1-07 PASS for local Phase 1A closure; P1-07 carries two explicitly accepted verification risks; P1-08 remains BLOCKED, with no confirmed application defect**. Prepared and updated 2026-10-16 (Asia/Calcutta). This checklist closes only P1-01, P1-02, P1-07, and P1-08 for the current Phase 1A tree. It does not authorize Turso, Phase 1B, real remote data, dependency downloads, publication, security weakening, or deployment.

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

- [ ] Run `py -3.12 -m unittest tests.test_storage.StorageTests.test_database_symlink_is_rejected_or_explicitly_unexercised -v`; closure requires `ok`, not `skipped`.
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

With separate network/download approval, populate a private cache once without
changing the pins:

```powershell
$cache = 'C:\path\to\private-offline-build-cache'
New-Item -ItemType Directory -Path $cache
py -3.12 -m pip download --only-binary=:all: --no-deps --require-hashes `
  -r C:\task\chitragupta\requirements-build.lock --dest $cache
Get-FileHash -Algorithm SHA256 (Join-Path $cache 'setuptools-80.9.0-py3-none-any.whl')
```

For the pinned wheel, the reported SHA-256 must be
`f36b47402ecde768dbfafc46e8e4207b4360c654f1f3bb84475f0a28628fb19c`,
which is already present in the lock. A missing or different digest stops the
build; do not substitute another setuptools version or disable hash checking.

After comparing that digest with `requirements-build.lock`, the closure run may
create disposable build/install virtual environments, install the lock with
`--no-index --no-deps --require-hashes --find-links $cache`, assert setuptools
80.9.0, and invoke `pip wheel --no-index --no-deps
--no-build-isolation`. Network-deny the build and installed-wheel checks. Keep
all environments and wheel output under one validated disposable directory and
remove only that directory after review.

- [ ] Create disposable build and install environments outside the repository; install build requirements from the offline cache with hash checking and no dependency resolution.
- [ ] Build one wheel from the identified current tree without network access. Keep build outputs outside the repository.
- [ ] Inspect the wheel inventory: application modules include `windows_security.py`; package data includes `0001`, `0001a`, and `0001b`; no tests, private data, credentials, databases, caches, or unrelated files are present.
- [ ] Install only that wheel into a fresh offline environment and run all 95 tests against the installed package, including the platform checks applicable to that host.
- [ ] From outside the source tree, verify import, `chitragupta --help`, preview, commit, replay, cleanup preview, and migration-resource loading with invented fixtures.
- [ ] Record wheel SHA-256, interpreter/build-tool versions, aggregate tests, and inventory result. Delete only the verified disposable environments/artifacts after review, or retain the wheel at an explicitly approved local path.

Closure: the isolated installed-wheel checks pass with all three migrations and the Windows module present. Missing pinned build prerequisites leaves P1-08 **BLOCKED**, not failed.

## Final review closure

- [ ] A reviewer other than the implementer inspects the identified final diff and the new P1-01/P1-02/P1-07/P1-08 evidence using `chitragupta-review`.
- [ ] Every P1 criterion is PASS; no confirmed defect, mandatory skip, or unverified artifact remains.
- [ ] Accepted risks, if any, have explicit owner approval in `docs/decisions-and-progress.md`.
- [ ] Progress documents report exact evidence and do not imply Phase 1B or publication approval.

Only then may Phase 1A be recorded PASS. Phase 1B still requires its own explicit approval.
