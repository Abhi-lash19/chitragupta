# PR #27 CI repair — self-review

21–22 November 2026. Existing branch `codex/d82-knowledge-experience`, owner-published
head `547d7a930e3ee74a7447a6a490fc21582b1273c0`. Clean checkout at repair entry;
no branch switch, staging, commit, push, merge or workflow dispatch.

## Observed failure and focused plan

[CI run 44910225530](https://github.com/Abhi-lash19/chitragupta/actions/runs/44910225530)
tested PR #27's merge tree against main `896e892`. The GitHub connector reports:

- Web lint/build/typecheck/generated-type drift: PASS.
- Python: 569 run, 4 failures, 12 skips, 170.439 seconds.
- Images build/start: gated/skipped after the Python failure, not an image failure.

The Python job installed only `requirements-docker.lock`. It omitted the isolated
BERTopic/GraphRAG worker installed by the production Dockerfile. Its four failures
are real integration tests: two evidence-relation checks return
`embeddings_unavailable`, the second half of the removal race cannot dispatch its
controlled proposal, and topic refresh cannot run. The local developer dependency
group hid this clean-runner omission during the initial implementation.

Invariants: preserve API pins and worker isolation; keep every assertion and security
check; no skips/continue-on-error to conceal failures; no schema, model, UI, dependency-pin or workflow-permission changes; no live providers, owner data or publication.

Focused plan: reproduce the exact four failures in a fresh API-only Linux virtual
environment; install both hash-locked groups in the same layout as Docker; rerun
those four and the full offline suite; inspect all jobs and exercise the skipped
image/Compose smoke operations using isolated invented storage and empty keys.
No persistent volume or database is deleted during local verification.

## Change

The CI Python job now creates its own `.venv`, installs API dependencies there,
installs `requirements-knowledge-runtime.lock` into `.venv/d82-packages`, and runs
unittest through that interpreter. Both installs retain hashes, wheels-only and
`--no-deps`. The worker group is not added to the API import path. Dependency versions,
existing test assertions, other jobs and the publication workflow are preserved.
The rate-window regression now controls time and adds expiry-boundary assertions.
One minimal worker filesystem repair is described below; no model,
clustering, retrieval, budget or UI behavior is redesigned.

## Evidence

- Initial local interpreter: explicit project `.venv`, Python 3.12.0, FastAPI0.141.1,
  Pydantic2.13.5, NumPy2.5.4, HTTPX0.28.1.
- Linux rehearsal uses the pinned Python3.12 Docker base and a fresh `/ci/.venv`.
  Verified interpreter `/ci/.venv/bin/python`, Python3.12.16; the API versions
  match those above. Worker versions: GraphRAG3.3.0, BERTopic0.17.4,
  NumPy2.5.5 and Numba0.68.1 (`tmp/d82-ci-repair/linux-environment.json`).
  A read-only `git archive HEAD` export of tracked files plus the exact reviewed
  `engines.py` repair enters the test container. Ignored keys, databases, private exports and the developer `.venv`
  are excluded. Tests run with `--network none --read-only --tmpfs /tmp:rw`.
- Failing-first reproduction: the exact four GitHub failures reproduce locally:
  **4 run /4 failed,46.262 s** (`tmp/d82-ci-repair/red.log`).
- With the missing group installed,3/4 original cases pass; the topic case raises
  `embeddings_unavailable` (4 run/1 error,77.261 s). Its actual worker traceback
  proves Numba cannot register `make_epochs_per_sample` caching beside root-owned,
  read-only installed packages (`tmp/d82-ci-repair/worker-red.log`). This also affects
  the hardened production container, whose user has no writable home.
- Repair: `engines.run` creates a private temporary directory for `NUMBA_CACHE_DIR`
  during each subprocess call and cleans it on completion/failure/timeout. It holds
  compiled library code; source text/vectors continue through stdin only. Package
  files and the container root stay read-only; no network or provider guard changes.
- Both repairs: original four tests now **4/4 PASS,151.112 s** under the same
  read-only/non-root/offline conditions (`tmp/d82-ci-repair/focused-cache-green.log`).
- Image/Compose rehearsal: **PASS**. Both images build/start; empty library
  refusal; frontend/API200, unauthenticated items401, hostile Host421; no host
  API8000 binding; empty keys disable Learn; live-library restore refused; backup/
  restore and replacement persistence/integrity/current schema all pass. Results:
  `tmp/d82-ci-repair/smoke-results.json`. Only project `codex-d82-ci-781d5ee8` was
  started/stopped. Its new synthetic data/backups volumes are retained, never
  deleted. An initial harness preflight omitted the inactive tools profile and
  stopped before mutation; including that profile for configuration inspection
  validated the existing volume override. It was not a production defect.
- Windows knowledge/graph/Learn/API regression: **34/34 PASS,330.950 s** through
  `C:\task\chitragupta\.venv\Scripts\python.exe` (`tmp/d82-ci-repair/windows-regression.log`).
- First full Linux suite: **569 run / 556 passed / 1 failed / 12 skipped,
  2235.917 s** (`tmp/d82-ci-repair/full-linux.log`). The remaining failure was
  `test_rate_limits_and_failed_import_release`: its 60 removal requests exceeded
  the real 60-second window on this slow run, so the next request correctly returned
  200 instead of the test's expected 429. This is a timing assumption in the test,
  not evidence of a rate-limit bypass. No production security code is changed.
- Repair that existing test using the session store's injected clock, freezing it
  during each burst. Retain all original assertions and add checks that mutation
  and read requests remain blocked at 59 seconds and resume at exactly 60 seconds.
  Production thresholds, expiry, authentication and request processing stay intact.
- Windows API security regression: **17/17 PASS,22.558 s** with normal user
  permissions (`tmp/d82-ci-repair/windows-security-unrestricted.log`). An initial
  restricted-tool attempt had 17 fixture-setup errors (`database_not_private`)
  before any assertion; that sandbox result is not counted as a product failure
  or a passing run. The normal-permission rerun uses the same project interpreter
  and only invented temporary databases.
- Linux API security regression: **17/17 PASS,107.592 s** under the same
  read-only/non-root/offline conditions (`tmp/d82-ci-repair/linux-security.log`).
- Final full Linux suite: **569 run / 557 passed / 12 skipped / 0 failures /
  0 errors,256.999 s**, exit 0 (`tmp/d82-ci-repair/full-linux-source-final.log`).
  All four original failures and the rate-window reproduction pass in this run.
  The 12 existing skips are 10 Windows-only isolation/security checks, one absent
  pinned embedding-model artifact and the optional native libsql-client check;
  no skip was added by this repair. To avoid the Windows bind-mount overhead
  seen in the first full run, the same tracked snapshot plus the two exact reviewed
  Python repairs is copied into a local test image. API/worker environments,
  non-root user, read-only root and disabled network are unchanged. The redundant
  bind-mounted rerun was stopped (exit137, not a suite result). The first source-image harness attempt inherited
  the production `.dockerignore` (which deliberately excludes tests), reported
  zero tests and exited 5; a test-only ignore file corrects that harness. Neither
  incomplete run counts as a pass. No production ignore rule is changed.

## Exact verification commands

Run from `C:\task\chitragupta`. The ignored test Dockerfile creates `/ci/.venv`
from the production-pinned Python 3.12 base and executes precisely these locked
installs (the complete stage adds only the second group):

```sh
python -m venv /ci/.venv
/ci/.venv/bin/python -m pip install --disable-pip-version-check --require-hashes --no-deps --only-binary=:all: -r requirements-docker.lock
/ci/.venv/bin/python -m pip install --disable-pip-version-check --target /ci/.venv/d82-packages --require-hashes --no-deps --only-binary=:all: -r requirements-knowledge-runtime.lock
```

The existing test image entrypoint is `/ci/.venv/bin/python -B -m unittest`.
The exact original four test selectors, used in the API-only, dependency-only
and repaired runs above, are:

```text
tests.test_knowledge_experience.ResearchSelectionTests.test_removal_during_local_retrieval_prevents_model_dispatch
tests.test_knowledge_experience.ResearchSelectionTests.test_supported_relation_has_two_quotes_caches_and_rejection_survives_refresh
tests.test_knowledge_experience.ResearchSelectionTests.test_valid_quotes_do_not_justify_a_misleading_relation
tests.test_knowledge_experience.TopicRecoveryTests.test_actual_fit_failed_refresh_restart_and_erasure_preserve_sources
```

All those runs use `docker run --rm --network none --read-only --tmpfs /tmp:rw
--mount type=bind,source=C:/task/chitragupta/tmp/d82-ci-repair/head,target=/workspace,readonly`
followed by `chitragupta-d82-ci-api-only:local` or
`chitragupta-d82-ci-complete:local`, the four selectors, and `-q`.
Broader commands (PowerShell redirects their output into the named ignored logs):

```powershell
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -m unittest tests.test_knowledge_experience tests.test_knowledge_graph tests.test_learn_context tests.test_api_contract -q
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -m unittest tests.test_api_security -q
docker run --rm --network none --read-only --tmpfs /tmp:rw --mount type=bind,source=C:/task/chitragupta/tmp/d82-ci-repair/head,target=/workspace,readonly chitragupta-d82-ci-complete:local tests.test_api_security -q
docker run --rm --network none --read-only --tmpfs /tmp:rw --mount type=bind,source=C:/task/chitragupta/tmp/d82-ci-repair/head,target=/workspace,readonly chitragupta-d82-ci-complete:local discover -q
docker build --network none -t chitragupta-d82-ci-source:local -f tmp/d82-ci-repair/Dockerfile.source tmp/d82-ci-repair/head
docker run --rm --network none --read-only --tmpfs /tmp:rw chitragupta-d82-ci-source:local discover -v
& ./tmp/d82-ci-repair/smoke.ps1
git diff --check
git diff --exit-code -- requirements-docker.lock requirements-knowledge-runtime.lock requirements-knowledge.lock web .github/workflows/publish.yml
```

The first complete `discover -q` command is the recorded 569-test failing run;
the final `discover -v` runs the same discovery with per-test progress. The smoke
script builds the actual Dockerfiles and executes the CI image checks described
above, using an isolated backup volume instead of the Linux-runner bind folder
and retaining both synthetic volumes. It does not run CI's destructive `down -v`.
The existing hosted web job passed at the unchanged source commit, including lint,
production build, TypeScript and generated API-type drift. No web change requires
repeating that passed job during this repair.

## Self-review disposition

**PASS — CI repair self-review**, against the actual workflow, engine and test
diff plus the evidence above:

- Clean-runner dependency availability and actual topic/context behavior: PASS.
  The original failing cases are retained as behavioral regressions and pass in
  the focused and full read-only Linux runs.
- Security and existing workflows: PASS. API/worker pins and isolation remain
  separate; no schema, model, retrieval, budget or UI rules change. All prior rate
  assertions remain, with new deterministic expiry-boundary checks. Full offline
  suite, Windows regressions and production-image smoke checks pass.
- Workflow controls: PASS. YAML parsed through the project interpreter; three
  jobs, read-only permissions, image-job prerequisites, required test command and
  hash/wheel/no-dependency install flags are verified. Web and publication jobs
  are unchanged. `git diff --check` and the unchanged-file check above exit0.
- Data/spend/publication boundaries: PASS. Synthetic data only; no provider/Dev/
  personal access or disclosure. No staging, commit, push, merge or deployment.
  Test containers are stopped; only the new `codex-d82-ci-781d5ee8-data` and
  `codex-d82-ci-781d5ee8-backups` synthetic volumes remain. No persistent data
  was deleted.

Remaining verification: a **new hosted GitHub run is pending** the owner's
commit/push. Local Docker Linux rehearses the jobs; it is not a claim that GitHub
has already tested this unpublished repair or that a merge is complete. The
existing deprecation warning about HTTPX/Starlette remains a warning, with no
dependency upgrade or unrelated change made to suppress it.

Original D-82 useful-link quality and intermittent Library CLS findings retain their
recorded status; this CI repair does not change them. This repair spends **₹0**;
the D-82 total remains **₹1.005810 / ₹8** (39 earlier calls, no new calls).
