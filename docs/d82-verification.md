# D-82 implementation and self-review evidence

## Follow-up repair on PR 27, 22 November 2026

The repair started on clean `codex/d82-knowledge-experience` at `6c1776e`. The earlier
record below describes the original implementation. Product changes and tests for this
follow-up are unstaged. The last hosted run of the prior commit had one Python failure
(HTTP 429 instead of 200 at the simulated 60-second boundary). The web job passed and
the dependent images job skipped. [Hosted failure](https://github.com/Abhi-lash19/chitragupta/actions/runs/44993917459/job/137120761267).

**Self-review.** Local functional checks pass. Fresh live quality acceptance is **BLOCKED**
within the approved request ceiling. The prior live quality verdict remains FAIL. The new
controlled benchmark meets the numerical improvement target. Only the existing provider
can establish what it will actually explain on these new inputs.

| Check from a single saved item | Old discovery | Repaired discovery |
| --- | ---: | ---: |
| Expected partner among up to 12 unchecked candidates | 8/10 | 10/10 |
| Expected partner in first three | 8/10 | 9/10 |
| Correct controlled explanation in those first three | 8/10 | 9/10 |
| Two held-out pairs, both directions, on each measure | 4/4 | 4/4 |
| Transfer/README among candidates, both directions | 0/2 | 2/2 |
| Transfer/README in first three, both directions | 0/2 | 1/2 |

The cold evaluator used the original invented corpus, local embedding model and both
directions of each pair. It collected every ranking before any pair generation, then
checked the union of the pairs actually returned in the first three. Expected IDs were
used for scoring only. Both paths used the same controlled response fixture for the
explanation column. Codex inspected the sentences and both quotes for the five distinct
accepted pairs. The held-out examples exercise retrieval on the frozen data. Their
scripted text cannot establish generalization of model reasoning. Starting from the
transfer post still ranks the README outside the first three. The earlier live 6/10
measured supported links after predetermined partners were supplied, so it is retained
separately from these cold results. Artifacts: `tmp/d82-repair-eval/cold-tkos1puh/`,
`cold-ranking.json` and `evaluation-results.json`.

**What reached generation.** A separate long-README regression built the real passage
index and GraphRAG context and inspected the request sent to the controlled transport.
The X passage was “When moving money between accounts, debit and credit must succeed
together. Undo both changes if either fails.” The README passage was “If any dependent
write fails, the database transaction rolls back every update.” The latter quote has
raw-source offsets [9333, 9412). A proposed alternative was reassessed once with identical
passages. The narrower explanation linked the transfer requirement to rollback of dependent
writes and passed the separate judge. An additional test exercises a second judge refusal.
The complementary health-check pair used “A readiness probe takes an unhealthy replica
out of traffic without restarting its process.” and “A liveness check restarts a stuck
process. Stop routing requests to it while it is unhealthy.” The controlled sentence
distinguished traffic gating from process restart. The two Atlas controls say “Atlas is
a telescope mount. Its motor follows stars across the night sky; exposure tracking depends
on polar alignment.” and “Atlas is a database dashboard. It plots query latency and disk
utilisation for database operators.” The new controlled transport withheld this pair.

**Failure-first and safety checks.** Before the selection fix,
`tests.test_knowledge_experience.ResearchSelectionTests.test_withheld_pair_cannot_consume_only_slot`
failed with an empty list despite a current owner-confirmed edge. The initial test fixture
needed a transaction before it could reproduce the assertion. The repaired read resolves
visibility, current versions and owner decisions before applying the limit. The rate test
now supplies integer time before session creation. The earlier fractional reproduction
at 12.3 seconds generated an expiry cutoff of 12.299999999999997. The unchanged 59/60
assertions now run against exact ticks. Source removal, owner corrections/rejections,
durable charge deduplication, failed semantic checks, revision refresh, budget refusal,
existing Learn context and Research selection are exercised by API regressions.

**Briefs and UI.** `CHITRAGUPTA_SAVE_BRIEFS=enabled` was exercised on the production Next
frontend with FastAPI, SQLite, real GraphRAG, and a controlled Sarvam HTTP transport. The
transfer post explained why both changes must succeed together. The repository brief
attributed transaction rollback to the README and showed its usage example. The UI
reopened the post, displayed the cached explanation, revised the invented README through
the repository store, reloaded, and showed the new revision's quote. The demo ledger
shows exactly three completed briefs across two sources and one revision change. The
concurrent regression checks exactly one dispatch across overlapping opens. Both viewports
completed the graph-to-Research draft journey without starting an investigation. The
existing missing-README first-paint check passed. Runtime enablement and feature limits
are in [Docker instructions](docker.md#automatic-explanations-for-saved-items).

**Spend.** Read back only aggregates from the original synthetic live ledger. 39 settled
requests, ₹1.005810 spent, zero open holds, lifetime ceiling ₹8 and 40 requests. This
repair made zero live calls and spent ₹0. A full proposal plus semantic review needs at
least two remaining requests. The cold run used 38 simulated requests in a separate
invented database. The original live ledger and request guard are preserved.

**Commands and results.** Windows project Python 3.12.0, FastAPI 0.141.1 and Pydantic
2.13.5. All host Python commands below use `C:\task\chitragupta\.venv\Scripts\python.exe`.
Linux rehearsal used the production-pinned Python 3.12.16 CI environment on a read-only
root with networking disabled.

- `-B -m unittest tests.test_api_security.ApiSecurityTests.test_rate_limits_and_failed_import_release tests.test_knowledge_experience -q` passed 14/14 on the intermediate repair.
- `-B -m scripts.d82.check --evaluate` produced the cold ranking above. `-B -m scripts.d82.check --serve` enabled the controlled browser run. `node scripts/d82/browser.cjs` passed at desktop 1440 and mobile 390, including revision refresh. Zero browser errors and zero investigation requests.
- `npm run lint`, `npm run build`, `npm run typecheck`, and `npm run check:types-drift` in `web` passed. The first build caught a missing field in the mock client. The exact drift command on Windows required Git's GNU diff on PATH and normal Windows permissions.
- `& ./tmp/d82-ci-repair/smoke.ps1` built and started both local images, checked unauthenticated and hostile-host refusals, protected the API port, exercised backup/restore and checked replacement persistence. New synthetic volumes were retained. Backend image `6947cede74be`, frontend `a7d8d8e2460d`.
- `scripts/d82/recovery.py` ran in the backend image on fresh tmpfs. Populated upgrade from before migration 0015, note and session retention, backup/restore, source-only fallback and startup HTTP 200 all passed.
- Final Linux suite **PASS**. `docker run --rm --network none --read-only --tmpfs /tmp:rw chitragupta-d82-full-candidate:local discover -v` ran 573 tests in 263.239 s, with 561 passed, 12 existing skips, zero failures and zero errors (exit 0). The image entrypoint invokes `/ci/.venv/bin/python -B -m unittest`. Log: `tmp/d82-full-candidate/final.log`. The earlier intermediate run passed 560/572 with 12 skips. Hosted results for this unpublished tree require the owner's commit and push. Historical Library layout and missing timing-baseline findings retain their recorded status.

## Original D-82 evidence

21 November 2026 (Asia/Calcutta). Branch `codex/d82-knowledge-experience`, created
from clean local `main` at `896e892`. All changes remain unstaged and uncommitted.
No publication, deployment, real-library access, Dev DB access or private-export
access occurred. Review used the repository `chitragupta-review` skill.

**Overall acceptance: FAIL (self-review).** The six implementation steps are present
and local verification is recorded below. Acceptance remains incomplete. The required improvement in useful links
failed on the frozen invented evaluation set. Passing functional tests do not close
that quality gate. No owner acceptance of that shortfall is assumed.

## Requirements, invariants and disposition

| Step | Delivered and checked | Disposition |
| --- | --- | --- |
| 1. Baseline | Clean checkout; frozen invented examples; actual Windows/Linux BERTopic and GraphRAG probes; baseline 39/39; dense 370-concept legacy-map browser check. | Implemented; exact owner-reported rendering failure remains unreproduced. |
| 2. Derived index | Current owner/revision-bound inputs; real BERTopic fit/transform; atomic published generations; prior-generation service during failed/interrupted refresh; removals, other-owner isolation and erasure; owner jobs reclaimed between index batches. | Functional PASS; before/after scheduling latency comparison BLOCKED (missing baseline). |
| 3. Briefs and relations | Immediate exact post/README extracts; honest missing-README outcome; two-sided revision-bound model interpretations, separate semantic check, deduplicated durable jobs, shared spend reservations, owner corrections/rejections; GraphRAG-to-Learn trace. | Functional PASS; useful-link quality FAIL. |
| 4. Focused graph | Bounded source neighborhood, suggested topics, source shapes, edge captions, shared canvas/list data, desktop evidence inspector, mobile sheet, original links, URL selection and in-memory pan/zoom preservation; additive API/client. | Functional desktop/mobile/theme/resize checks pass; caption visual review recorded below. Required historical before/after timing comparison is BLOCKED; no equivalent baseline capture exists. |
| 5. Research | Editable ordered multi-source draft, revision/owner checks, idempotency, existing primary anchor, no automatic investigation; controlled planner/writer/report citation verification. | PASS locally; a real-provider full investigation was not run in D-82. |
| 6. Regression/recovery | Full backend, API/security, frontend production checks; current Docker build and populated upgrade/backup/restore/startup; later workflow browser regression26/26 passes. | FAIL for intermittent full-matrix Library CLS; recovery and the separate later workflows PASS. |

Critical invariants: immutable original source/provenance; owner/current-revision and
visibility filtering on both read and dispatch; manual placements/feedback/history
retained; source claims separate from interpretation and external verification;
reservation before dispatch; no duplicate paid job; no uncertain replay; source
removal blocks both proposal and semantic-review disclosure; old graph retrieval
survives optional-engine failure. Automated data is invented throughout.

## What actually runs

- BERTopic **0.17.4**, Microsoft GraphRAG **3.3.0**, actual library APIs in a separate
  `.venv/d82-packages` subprocess group. Existing API pins remain unchanged.
  `requirements-knowledge.lock` records the full 158-package Windows resolution;
  `requirements-knowledge-runtime.lock` is the measured 48-package hash-locked
  execution subset used and fresh-tested by Linux/Docker. Windows used the full
  group; a fresh minimal Windows-only installation was not separately verified. It deliberately omits unused hosted providers
  and alternate embedding backends. Do not run `pip install` into the API group.
- Topic documents use existing local bge-small item vectors, one current item per
  document, representative purpose/usage passages, fixed configuration, stable
  application IDs matched by membership (Jaccard >=0.5), JSON and centroids in SQLite.
  Minimum 12 eligible documents; maximum 2,000 per fit. Refit after the smaller of
  12 additions/changes and 20% of the fit corpus (rounded up), or config change;
  otherwise actual BERTopic.transform at cosine >=0.65. Outliers remain usable.
  This is a conservative small-corpus trigger, not a measured optimal drift policy.
- Real GraphRAG `LocalSearchMixedContext` builds entity/relationship/text-unit
  context from explicit selected source entities. Text-unit IDs contain item,
  revision and offsets; records include source kind and exact text. Parent retrieval
  chooses candidates; GraphRAG has no hosted embedding or model provider configured.
  Supported relation -> GraphRAG relationship and text unit -> Learn context ->
  `[L1]` grounded answer is exercised in `test_knowledge_experience`.
- Model relations use the existing Sarvam transport and Learn spending ledger,
  exact two-sided quotation checks, a separate semantic judge, strict relation
  enums and conservative withholding. Repeated material cannot corroborate itself.
  Cached results are revision/model-version bound. Owner corrections take precedence;
  stale owner marks cannot be replaced by a fresh model claim. Old feedback has no
  directional provenance, so owner edges are drawn without arrows.
- Immediate briefs are attributed source extracts, not newly generated summaries.
  Repository implementation is explicitly uninspected. Existing Learn and historical
  cards remain available. No automatic paid brief-enrichment policy was enabled;
  this assignment's budget is not a recurring product allowance.
- Engines refuse socket DNS/connect and disable unused optional provider imports.
  Linux probes additionally ran with Docker `--network none`. The worker is not
  claimed to be an OS security sandbox. Failure falls back to source extracts and
  the existing graph context. No model files/pickles are persisted outside SQLite.

Hardware for local/browser measurements: Intel Core i7-1255U,12 logical processors,
16,890,978,304 bytes RAM; Windows, Chromium via Playwright1.63.0, Node24.21.0.
No equivalent pre-change browser timing was retained.

Measured Windows fit: **17.141 s / 302,772,224 bytes peak RSS**; GraphRAG context:
**1.766 s / 113,917,952 bytes** (`tmp/d82-engine-measure.json`). Two published
synthetic topic artifacts contain about **18.7 KB per library** of JSON. The full
Windows dependency group occupies **2,248,403,777 bytes**, including optional packages
not used by the runtime subset. Linux Python 3.12.16 probes: cold BERTopic fit
106.5 s, transform 3.748 s, GraphRAG 0.943 s. These small probes do not predict a
2,000-document production fit's latency or peak memory.

## Live evidence and cumulative cap

**Actual spend: ₹1.005810. Outstanding/uncertain holds: ₹0. Actual requests: 39.** All28 persisted live relation jobs are complete; no running/uncertain relation job remains.
Read back from the persistent ignored `tmp/d82-live/library.sqlite3` ledger after
resumption. All D-82 live requests used only the invented fixtures, the configured
Sarvam provider and its existing consent checks. No records from the owner's library
were disclosed. The separate `tmp/d82-demo` ledger records synthetic reported usage
from an HTTP stand-in and is not actual spend.

The live launcher wraps the existing atomic reservation operation. Before dispatch
it sums every provider/feature's settled spend plus open worst-case reservations,
then includes the proposed reservation against **₹8 / 8,000,000 INR micros**.
A focused cross-provider test proves that ₹7 settled/reserved plus a ₹1 hold refuses
one more micro. There was no ledger reset, automatic top-up or provider fallback.
Per-request timeout90 s and invocation dispatch deadline600 s are additional bounds.
Before exhaustion the finite request guard was refined 8 ->24 (7 used), then ->40
(16 used), to finish approved evaluation. It now remains **40 cumulative requests**;
one slot is insufficient for a normal proposal+judge. No further live call is planned.

Live command used earlier in the same assignment:
`& 'C:\task\chitragupta\.venv\Scripts\python.exe' -m scripts.d82.check --live --evaluate`.
**Do not rerun it automatically or replace its database.** Final aggregates and
invented-only evidence are in ignored `tmp/d82-live/evaluation-results.json` and
`tmp/d82-live-final-evaluation.log`.

| Frozen quality check (Codex evaluator, not owner judgement) | Old | Final new |
| --- | --- | --- |
| Directed known useful links in top three | 8/10 | 6/10 |
| Designated cross-wording transfer/README pair | 0/2 | 2/2 |
| Held-out idempotency and revision-cache pairs | 4/4 | 4/4 |
| Strong assertions on unrelated Atlas, repost and cake/repo controls | not a semantic baseline measure | 0/3 |
| Fabricated accepted quotation | not applicable | 0 |

Live supported example: an invented post says debit and credit must succeed together
or both be undone. The invented LedgerUnit README describes database transactions
that commit or roll back all dependent writes, plus a usage example. The saved
interpretation connects the goal to that mechanism, with exact quotes on both sides.
This is source-grounded interpretation, not independent verification of the code.

Live withheld example: two saves both named Atlas describe a telescope mount and a
database dashboard. No substantive relationship is asserted. Repost and cake/repo
controls are also withheld. The final new path misses the cake recipe pair and
withholds a readiness/liveness pair after the model overclaimed substitutability.
The latter defect was reproduced and a deterministic guard now requires actual
comparison/substitution language before accepting `alternative_to`.

Three quality iterations did not satisfy improvement (one earlier tied 8/10; the
final conservative path is 6/10). Further tuning stopped under the unresolved-fix
limit. **This is a medium confirmed quality shortfall, not an accepted risk.**
Next action: review these misses and agree a finite revised quality approach before
another tuning/live cycle. Do not lower the agreed criterion to label this PASS.

## Local commands and exact results

All Windows Python commands use
`C:\task\chitragupta\.venv\Scripts\python.exe` explicitly: CPython3.12.0,
FastAPI0.141.1, Pydantic2.13.5, NumPy2.5.4, HTTPX0.28.1. Test processes needed the
normal Windows token outside the app sandbox for protected private-directory ACLs;
no ACL checks were disabled. Initial sandbox baseline had30 setup errors out of39,
followed by39/39 passing outside it. That is environment evidence, not a product FAIL.

| Command (Python prefix above where applicable) | Result / artifact |
| --- | --- |
| `-m unittest tests.test_knowledge_graph tests.test_knowledge_quality tests.test_knowledge_index tests.test_research_api tests.test_api_contract -q` | Baseline39/39,110.248 s. |
| `-m unittest discover -s tests -q` | **568 run,565 passed,3 expected skips,0 failures/errors;614.112 s (before the final bounded default-anchor repair; current relevant rerun below)**; `tmp/d82-backend-final.txt`. These loopback Hrana/research tests do not access Dev despite historical test names. |
| `-m unittest tests.test_knowledge_experience tests.test_knowledge_graph tests.test_learn_context tests.test_api_contract -q` |33/33,70.727 s after owner/fallback repairs; **final34/34,341.629 s** in `tmp/d82-default-anchor-green.txt`. This is the current-tree relevant rerun after the last backend edit. The full568-test suite predates that final read-only default selection change; it was not silently relabelled as a new full run. |
| `-m unittest tests.test_knowledge_experience tests.test_research_investigate -q` (recorded pre-live gate) |12/12,21.895 s; full561-run suite also passed before initial live access. |
| `npm run typecheck --prefix web`; `npm run lint --prefix web`; `npm run build --prefix web` | All pass after CSP/metadata fixes; final static8/8 (21.6 s), `tmp/d82-final-web-checks.txt`. Final caption-only production build also PASS, `tmp/d82-caption-build.txt`. |
| `npx playwright test tests/ui/knowledge-graph.spec.ts --project=mobile-390 --project=desktop-1024 --workers=1` (in `web`) |21 passed,1 expected viewport-specific skip,7.1 min; `tmp/d82-knowledge-ui-final.txt`. Includes 370-concept retained map, list/keyboard feedback, explicit paid explanation, empty and failure states. |
| `node scripts/d82/browser.cjs` with controlled `-m scripts.d82.check --serve` API and production Next3210 |**Final PASS**: desktop1440 and phone390,5 screenshots including night theme,0 page/console errors,0 investigation/fetch POSTs; both ordered refs, editable question, expansion, back navigation retains pair/8-neighbor count, mobile Escape/focus return, theme/resize, metadata-only accessible label and delayed missing-README first paint. Final1205/164/190 ms desktop cold/selection/expansion;481/111/174 ms phone. `tmp/d82-demo/browser-results.json`. |
| `docker build -f docker/backend.Dockerfile -t chitragupta-d82-backend:local .` |PASS; final image `sha256:f94c52285471bf12b26475e07b723865417f453b39e0b4d7e9a34ebdce113a6c`; `tmp/d82-docker-last-build.txt`. |
| `docker run --rm --network none --read-only --tmpfs /data:rw,mode=0700,uid=10001,gid=10001 --tmpfs /backups:rw,mode=0700,uid=10001,gid=10001 --tmpfs /tmp:rw --mount type=bind,source=C:/task/chitragupta/tests,target=/checks/tests,readonly --mount type=bind,source=C:/task/chitragupta/scripts/d82,target=/checks/d82,readonly -e PYTHONPATH=/opt/chitragupta/src:/checks --entrypoint /opt/venv/bin/python chitragupta-d82-backend:local /checks/d82/recovery.py` |PASS: populated pre0015 upgrade, retained note and old single-anchor session, backup/restore, disabled-engine brief fallback, normal container serve health200; `tmp/d82-docker-last-recovery.txt`. Only fresh tmpfs storage. |
| `npm run test:integrated --prefix web` |Current repaired-tree full run:95 passed,1 failed,20 not run,11.5 min (`tmp/d82-integrated-accepted-tree.txt`). Remaining failure: desktop1024 Library CLS0.055898 against0.05. The original desktop case then passed with its six prerequisites (7/7,3.3 min) in an isolated diagnostic run; this is intermittent, not a proven fix. The20 later workflows are being run separately with their actual functional prerequisites, without changing the original suite or its verdict. Isolated pre-count-repair run:95 passed,1 failed (same Library CLS),20 not run,12.2 min; confirms the real layout defect separately from artifact interference. First resumed run:94 passed,2 failed,20 not run (9.0 min): unchanged Library CLS0.254 at390 px, plus a trace ENOENT caused by concurrently running static tests in the shared output directory. Static output is now isolated; rerun alone. Earlier usage-limit interruption stopped after60 passes with no final verdict. |
| `npx playwright test --project=static --workers=1 --reporter=line --output=../tmp/d82-static-results` (in `web`) | **8/8,15.2 s** after the raw-color/layout repair; `tmp/d82-web-static-repaired.txt`. |
| `npx playwright test --config=playwright.integrated.config.ts --project=integrated-desktop-1024 --grep="integrated V9" --reporter=list --output=../tmp/d82-layout-focused-results` (in `web`) | **7/7,3.3 min** including the unchanged original CLS assertion and six setup workflows; `tmp/d82-layout-focused-run.txt`. Diagnostic geometry only was added to the test. |
| `npx playwright test --config=.cache/d82-tail.config.ts --project=integrated-erase` (in `web`) | First run16 passed,1 failed (new canvas CSP stylesheet insertion),9 not run,7.1 min (`tmp/d82-tail-workflows.txt`). Reused the existing concept canvas marker to prevent injection; policy unchanged. **Original reproduction and broader rerun26/26 passed,9.2 min**, including CSP, feedback, privacy, API-through-Next performance and erasure (`tmp/d82-tail-repaired.txt`). This predates only the final empty-label fallback correction, which is verified in the final synthetic browser journey. Ignored diagnostic config makes later learning depend on session/import/keyboard directly, isolating20 later workflows from the already-recorded failing read-only matrix. No original assertions or release dependencies are changed. |
| `docker build -f docker/frontend.Dockerfile -t chitragupta-d82-frontend:local .` | Linux frontend builds PASS after Next16.4.6, CSP and metadata fixes; final caption-only image is `sha256:4c090b90c0182e7d1d9b4a9b5d665e8a67657ae466c3c0febf3e998eac2a0d01` (`tmp/d82-caption-docker.txt`). Normal standalone `/unlock` returns200 in a read-only, network-disabled, disposable tmpfs container. No keys/data in context. Test container stopped after200; Docker emitted a teardown `context canceled` diagnostic, command exit0. No long-running/Compose deployment is claimed. |
| `git diff --check` |PASS after code review; final documentation/hand-over check also PASS. |

The final backend's three platform skips are reported by unittest; historical Windows
symlink/junction restrictions remain. Expected loopback TLS disconnect messages do not
change the successful test verdict. The prior568-test command did not dispatch paid APIs.
The controlled investigation asserts selected K references reach planner/writer while
report citations still match immutable fetched evidence by exact quote digest. Existing
single-anchor APIs, import/replay, revisions, notes, categories and erasure are covered
by the full suites. No existing screenshot baseline was regenerated.

## Reproductions and self-review repairs

- Missing brief endpoint404 and scheduling that drained index before an owner job:
  failing-first probes, then focused and broad passing suites.
- Real provider invented unsupported relation labels despite good quotes: reproduce
  with unconstrained schema; strict enums; current focused/live evidence passes.
- Cleaned README/metadata offsets failed exact-raw-source checks; raw immutable README
  spans now pass; missing README yields limited context.
- Removal during GraphRAG retrieval or between proposal/judge could disclose removed
  quotes: red race test, dispatch revalidation before each reservation,62/62 then
  final full suite pass. No second request after removal.
- Owner correction was ignored by cached model relation: red test
  `tmp/d82-owner-override-red.txt`, correction precedence repair,1/1 focused and33/33
  resumed group followed by final full suite PASS. Owner relation feeds GraphRAG/Learn.
- Optional-engine error discarded old owner graph context: red test
  `tmp/d82-fallback-red.txt`, isolated fallback repair,33/33 and final full suite PASS.
- Removed-item page mounted new brief and logged404: integrated reproduction, hide
  derived brief immediately on removal, restore workflow retained and browser rerun.
- Missing README first paint attributed description to README: failing browser
  assertion, remove description fallback, delayed-response browser regression PASS.
- Real production-CSP Knowledge check failed on Cytoscape stylesheet injection
  (16 prior workflows passed,9 dependent checks not run). Reused the existing concept
  canvas initialization marker so the new canvas uses its own position classes and
  no injected stylesheet. CSP is unchanged; original reproduction and broader26-test workflow group PASS (9.2 min).
  The final synthetic journey now checks console warnings/errors as well as page errors.
- Metadata-only candidate had an empty link label because an empty excerpt bypassed
  its fallback (`tmp/d82-empty-label-red.txt`: fixture=true, accessible_name=false).
  Use the existing author/title fallback for empty excerpts. Final controlled
  browser journey passes the same metadata-only candidate regression.
- Default entry chose an arbitrary isolated source while a current owner connection
  existed: one-test failing reproduction (`tmp/d82-default-anchor-red.txt`), then
  bounded selection of current owner-marked/model-supported pairs before the isolated
  fallback. Explicit anchors are unchanged; no inference or provider call is added.
  Original reproduction plus the relevant graph/Learn/API suites pass34/34 (341.629 s).
- Desktop screenshot showed edge caption under source label: caption separated
  vertically. The first35 px adjustment still overlapped in the actual day/night
  screenshots, so70 px was checked in a fresh production build/journey. The final
  caption is readable in both themes; the failing screenshot is retained as
  `tmp/d82-demo/desktop-knowledge-caption-overlap.png`. Static frontend gate also reproduced
  hardcoded graph colors and an arbitrary layout class (7 passed /1 failed).
  Reused computed design-token colors, added theme-change updates without relayout,
  and moved the isolated grid rule to globals.css. Typecheck/lint pass and the
  original static gate now passes8/8 (15.2 s). No threshold or baseline was changed.
- The unchanged Library mobile CLS failure repeated in isolation. A read-only
  browser diagnostic reproduced0.2541765812 and identified the delayed Review count
  making `saved-tab-review` wrap, shifting `saved-panel` down52 px. A narrowly scoped
  optional count-space reservation in Tabs, enabled only by Saved Review, preserves
  the existing count/actions without a loading-time wrap. Original read-only reproduction now measures0.04786 (below0.05), and the
  original integrated390 px CLS test passes. The repaired full run passed the original390 px case; it exposed a smaller intermittent1024 px Library CLS failure0.055898. Its isolated7-test reproduction passes without another product change, so it remains an unresolved low UI defect rather than a closed PASS. This two-line call-site/shared-control repair is an
  evidence-driven workflow preservation deviation outside Knowledge, not a redesign. Source/list evidence stays the same.

Review inspected tracked diff and new files: additive migration0015 (no existing
migration edited), request schemas/security allowlist, Research creation/dispatch,
owner erasure, runner scheduling, actual engine worker/pins, model job/accounting,
revision/visibility guards and UI fallback. Docker context still excludes all keys,
private files, `tmp/`, databases and `.venv`. Next16.4.2's security build advisory was
resolved with a reviewed patch to Next/eslint-config-next16.4.6; no other product
redesign. Primary references: [Next November2026 security release](https://nextjs.org/blog/november-2026-security-release) and [16.4.6 release](https://github.com/vercel/next.js/releases/tag/v16.4.6).

The browser harness's first delayed-response failure also produced a temporary
synthetic session cookie in a request error. That task-only API was stopped (revoking
its session), local header lines redacted and subsequent raw browser diagnostics
sent to a credential-free sink. No provider credential or owner record was involved.
Automatic approval review correctly blocked raw-log display and a rerun that could
persist fresh headers; safer redacted/sink-based verification succeeded. No action
remains blocked by that review.

## Remaining gaps and recovery

- **Confirmed low UI defect:** intermittent Library CLS0.055898 at1024 px exceeds0.05. The Review-count52 px wrap is repaired; the residual pagination/loading shift is not reliably reproduced or fixed. Full matrix is not green; its isolated reproduction passed7/7. No assertion was relaxed or screenshot baseline changed.
- **Quality FAIL:** useful top-three count6/10 versus8/10. Frozen set is small and
  agent-evaluated; no real-owner corpus quality claim is made. Contradiction and
  richer multi-topic pattern quality need a subsequent agreed evaluation.
- **Missing verification:** same-data pre-change cold/warm/expansion timing capture,
  physical-phone pinch/zoom, a measured before/after owner-job latency, and the exact original owner-reported graph break.
  Dense invented legacy-map checks pass; they do not reproduce that unknown trigger.
- No full live Research/fetch/Prism/Tavily run in D-82. Model relation evidence is live;
  Learn/report end-to-end evidence uses controlled transports, real local engines,
  real APIs and immutable citation validation. This distinction is intentional.
- Automatic generated brief enrichment is not activated. Source extracts and Learn
  are delivered; no fake generated summary or recurring budget is implied.
- Topic fit is bounded to2,000 docs and has not been load-tested at that limit. The
  trigger is conservative; metadata-only and <12-document collections remain usable
  without a topic. Optional engines add measurable import/memory cost.
- Recover through the existing Docker backup-before-migrate/restore runbook. Retain
  sources, feedback and sessions. Rebuild topic generations via the normal organizer;
  failed refresh keeps the published generation. Temporarily disable the optional
  worker group in an owner-controlled environment to retain extracts and old graph
  retrieval; do not delete real caches, library files or backups as a workaround.
  Restore was verified only on disposable invented data, never on an owner volume.

Next owner gate: review the failed quality criterion and missing evidence before
acceptance/publication. No commit, staging, push, merge, PR, deploy or persistent-data
cleanup has been performed or is authorized by this report.


## Delivery artifacts and final disposition

Final synthetic screenshots were opened and reviewed locally: day/night desktop
Knowledge, phone evidence sheet, and desktop/phone Research. Exact output paths:
`tmp/d82-demo/desktop-knowledge.png`, `desktop-knowledge-dark.png`,
`mobile-knowledge.png`, `desktop-research.png`, `mobile-research.png`.
The private browser handoff token was used once; task servers are stopped at closure.
No database, backup or Docker volume is deleted. The one live ledger is retained.

**FAIL (self-review)** for the agreed assignment's acceptance. Implementation exists
across all six steps; the useful-link criterion fails and an intermittent Library
layout threshold is unresolved. Required historical performance comparisons are
missing. These are not owner-accepted risks. The original full116-test suite is not
called PASS:95 passed,1 failed,20 initially gated; those20 subsequently pass in the
separate26-test prerequisite/workflow group. The isolated desktop failure case
passes7/7 but has no demonstrated residual-shift fix. Final standalone journeys and
static/production/Docker checks pass as detailed above. No further model tuning was
performed after the third unsuccessful quality attempt (AGENTS.md continuous-work
stop rule); no owner approval is inferred to waive the target or reset a bound.

Next finite action: review the missed recipe/complementary-health examples and
agree a revised quality approach; reproduce the residual Library loading/pagination
shift before changing layout. Carry the same spend balance and request bound into
any authorized continuation. Publication and deployment remain owner actions.
