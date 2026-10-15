# MVP1 decisions, progress, and questions

Updated: 2026-10-15. This records planning decisions and execution approvals separately. [Foundation plan](mvp1-foundation.md) defines scope/acceptance; [data design](data-and-ingestion.md) defines contracts/migrations. Phase 1A implementation and reviewed commit/push are approved; no Phase 1B/later work or live access is approved.

## Decision register

“Agreed” preserves user direction/principles. “Selected” is the justified architectural choice in this revision. Neither grants coding, database, provider, or deployment permission.

| ID | Status | Decision and reason | Consequence / revisit trigger |
| --- | --- | --- | --- |
| D-01 | Agreed | Start with controlled owner-supplied XUtil JSON; X bookmarks remain the first source. | Official X access/cost feasibility is separate; file import does not validate it. |
| D-02 | Agreed principle | Separate application owner, platform/string external ID, collection, and adapter/version. | Future adapters converge by identity without text-based deduplication or premature implementation. |
| D-03 | Agreed sequencing | Target Turso; local SQLite tests/review in Phase 1A precede a separately authorized, synthetic-only `chitragupta-dev` compatibility gate in Phase 1B, before UI/batch work. | Exact engine/client/token scope remains open; local success is not remote proof. No personal fallback. |
| D-04 | Agreed principle | Private raw observations and immutable normalized source revisions stay separate from user edits and generated output. | Preserve provenance, owner constraints, loss-aware normalization, and erasure coverage; no real data in Git/logs. |
| D-05 | Agreed principle; refined coverage | Preserve valid metadata-only items and unknown fields/states. Include every valid item in learning coverage, allowing unset category and an honest limited-context card. | The two empty-text items are never silently dropped, fabricated, or counted as substantive learning. |
| D-06 | Agreed principle | Additive imports, replay keys, conservative revision selection, visible conflicts. | Sparse later imports do not erase richer source data; absence does not imply deletion. |
| D-07 | Selected after comparison | Next.js App Router + strict TypeScript + Tailwind over one FastAPI domain API. Interactive import/learning controls justify typed reusable components; templates remain viable but are superseded. | Accept Python/Node maintenance cost; no second ORM/BFF/auth/domain implementation, Redux, broker, or competing frontend. See [comparison](mvp1-foundation.md#server-rendered-python-versus-nextjs). |
| D-08 | Agreed principle | One Python-owned checksummed forward migration ledger, populated synthetic upgrade tests, and appropriate backup/isolation before approved remote changes. | No live auto-migration on web/worker startup; no untested down-migration promise. |
| D-09 | Agreed behavior; bounded design | Every valid imported bookmark eventually gets automatic category suggestions and a short contextual card from a resumable, finite-budget batch. One combined provider operation, durable jobs, atomic reservations, bounded retries, and explicit uncertain-call handling. | Disabled/fake default until provider/data-sharing/scope/budget approval; no auto top-up, duplicate completed work, or forced processing without budget. Deep research stays user-initiated. |
| D-10 | Agreed principle | Revision-bound claim/citation integrity, read-only model source access, deterministic validated writes, separate source report/inference/recommendation labels. | Structural citation validity is not semantic support. No URL-only corroboration, automatic verified badge, or model write tools. |
| D-11 | Retained proposal | Retain source provenance while items exist; delete request temp copies promptly and abandoned staging after 24 hours; erase source-bearing jobs, labels/cards, and indexes with items. | Confirm provider retention and backup expiry before live processing/remote real-data operations. |
| D-12 | Current authorization | Implement Phase 1A offline foundation and private local acceptance, review/fix verified issues, then commit/push to the existing branch. | No Phase 1B/later features, Turso/live DBs, paid calls, merge, deployment or schedules. Personal access remains separately prohibited. |
| D-13 | Retained scope control | No new reusable skills, frameworks, service scaffolds, CI or hosting manifests during documentation review. | Add only when a phase's acceptance needs them; no distributed worker infrastructure for a single-owner backlog. |
| D-14 | Phase 1A repair | Keep immutable evidence revisions; select current quality/metrics/provenance through an owner/item/revision-bound immutable observation. Add forward migration `0001a`; normalizer version 2 is separate from unchanged evidence schema 1. | No source-history rewrite or duplicate evidence for quality-only corrections; old databases need an explicit upgrade; see [repair evidence](phase1a.md#independent-findings-focused-repair). |

## Progress and evidence

| Work | Status | Evidence / next gate |
| --- | --- | --- |
| Initial repository/export review | Completed | Full 620-record read-only audit and structural findings in [export review](export-review.md); no private content copied into docs |
| Upstream instruction reconciliation | Completed | Fetched the existing GitHub branch, preserved its newer AGENTS rules, and rebased the local branch onto that revision; no merge commit or source changes |
| Automatic-learning refinement | Documented, not implemented | All-valid-item coverage, limited-context outcomes, backlog/backfill, leases, budgets, attempts, uncertainty, and erasure now specified |
| UI architecture review | Completed planning decision | Next.js/TypeScript/Tailwind selected with explicit tradeoffs and one FastAPI ownership/security boundary |
| Early dev gate | Documented, not executed | Phase 1B sits immediately after local tests/review; exact dev target and separate access approval required |
| Phase 1A | **Approved, implemented, locally validated** | P1-01–P1-08 results in [runbook](phase1a.md); 87 synthetic tests and private 620-item acceptance pass; independent re-review pending |
| Independent findings repair | Locally validated; re-review pending | Verified `HEAD`/remote `main` at implementation `cc6d1dd`, reproduced all three defects before fixing; 87 tests plus repeated private acceptance pass; additive upgrade tested against actual baseline code |
| Phase 1B | Not approved; not started | Dev-only acceptance D1-01–D1-06; no live database has been accessed |
| Phase 2 | Not approved; not started | Mobile library/API/FTS/contract/build/security gates follow reviewed dev validation |
| Phase 3 | Not approved; not started | Automatic batch/category/card gates P3-01–P3-06; separate live-provider consent and finite budget required |
| Phase 4 | Not approved; not started | Operational auth/recovery/retention gates; no first-time dev validation deferred here |
| Official X/API/deep research | Outside MVP1; unverified | Later user-initiated/scoped feasibility and access/cost approval |
| Application tests and integrations | Local Phase 1A passed | Editable and isolated-wheel suites: 87 tests each, none skipped. Private local acceptance passed. No UI build, provider call, live Turso test, remote migration, merge, or deployment |
| Documentation validation | Updated for implemented Phase 1A | Usage, migration/recovery behavior, actual acceptance results, fixes and remaining review/access gates in the runbook; all seven Markdown files and their local links/anchors plus focused-diff private-value/excerpt scans passed; staged scope checked before publication |
| Publication | Phase 1A commit/push authorized after review | Verified implementation baseline is commit `cc6d1dd`; focused repair publication outcome is reported in chat and Git history |

### Review evidence and risks

The earlier complete-file audit checked 620 unique identities, five key profiles, all field/null/type and array shapes, timezone-aware dates, URL syntax without fetching, and content-quality heuristics. It did not verify claims, infer semantic categories, or validate an importer/provider. No application test success is implied.

The prior planning revision reviewed every repository Markdown document for obsolete on-demand-only learning, permanently skipped placeholders, template-only UI, deferred compatibility, stale publication restrictions, broken references, and missing gates. Local checks passed for links/anchors, five ordered implementation stages, 30 acceptance IDs, and migration ownership. Privacy scans found no exact matches to 804 exported IDs, 1,547 URL values, 607 source bodies of at least 20 characters, account/filename values, or 756 scanned author/handle values of at least six characters; 158,589 whitespace-normalized 64-character source windows also produced no matches. Common credential-pattern scans found no matches. Those historical checks validate the planning documents, not application functionality. Phase 1A now has actual local evidence and an adversarial self-review in [the results](phase1a.md#review-findings-and-resolution); all verified findings have regression tests and fixes. Independent findings were subsequently supplied for `cc6d1dd`; the three defects and additional self-review REPLACE/completed-capture bypasses now have regression fixes. No second reviewer has assessed this repair; independent re-review remains pending. Self-review is not independent approval. The final staged scope/privacy checks cover the new code/tests and documentation before publication.

Principal implementation risks and mitigations are in [the foundation plan](mvp1-foundation.md#security-review-risks-and-controls). Especially review uncertain paid attempts, budget rollover, revision/deletion races, client/engine FTS compatibility, and Next.js cache/session boundaries. If a required capability or permission is absent, report the precise blocker; do not quietly switch architecture or skip a gate.

## Remaining questions and defaults

| Question | Default / decision boundary | Resolve before |
| --- | --- | --- |
| Independent re-review and sign-off on the repaired Phase 1A results? | User approved implementation/private acceptance; implemented and self-reviewed with no known failing checks; independent re-review pending | Advancing to Phase 1B |
| Which exact dev endpoint/engine, supported Python client/version, token scope, scratch isolation and cleanup? | Resolve after local tests; allowlist only trusted `chitragupta-dev` mapping and synthetic data | Separate Phase 1B access approval/execution |
| What if required dev FTS/transaction/constraint behavior fails? | Stop for compatibility review; do not silently replace search/storage or use personal | Phase 1B exit, before UI/batch commitment |
| Which maintained authentication solution/private runtime? | Next.js routing with FastAPI owner/session authority; local-only until approved; no invented auth framework | Non-loopback use; deployment separately authorized |
| Which supported Node/Next.js/TypeScript/Tailwind versions and exact build routing? | Pin one frontend lockfile; same-origin API contract and no private build/cache data | Phase 2 implementation |
| Which topic vocabulary and manual-override UX? | Five intents plus unset; small editable topics; AI label distinct from user choices | Phase 2 UX and Phase 3 schema freeze |
| Which AI provider/model, retention/data-sharing consent, trusted pricing, cost ceilings, expiry, and batch/future-import scope? | Automatic backlog is agreed; provider disabled until a finite policy is approved; one worker/concurrency one initially | Any live canary/batch or paid request |
| How should over-limit text or unresolved uncertain calls proceed? | Pause without truncation/retry; approve a bounded input strategy or reconcile the reserved attempt | Dispatch/resumption of affected jobs |
| What retention, backup expiry, and erasure guarantees apply? | Keep private source provenance while items exist; clear temps/staging; never revive erased items from a late job | Durable remote real-data storage/provider use |
| When may personal data or `chitragupta-personal` be accessed? | Never under dev/coding approval; no separate authorization exists | Any such access, including read-only probes |

## Approval record and next checkpoint

The user explicitly approved **Phase 1A implementation only**, the private local 620-post acceptance run, requirement-derived synthetic tests, review/fixes, and commit/push to the existing branch after review. This supersedes the earlier documentation-only boundary for Phase 1A, not for later phases or live access.

Phase 1A is implemented and locally validated. See [runbook/evidence](phase1a.md) for commands, 87-test results, private aggregate acceptance, packaging verification, and fixed review findings. No outstanding implementation defect is known from these checks; independent re-review of the repair remains required. This request authorizes the focused repair commit/push specifically to `main`, without merge or deployment. No live database or paid API was accessed.

**Next checkpoint: independent Phase 1A re-review, then explicit Phase 1B dev-only access approval.** Review the exact `chitragupta-dev` endpoint/engine, scoped secure credentials, permitted synthetic-only scratch operations and migration/FTS probes, runtime/cost bounds, backup/isolation and cleanup. D1-01–D1-06 are unrun; no permission exists to execute them. `chitragupta-personal`, later features, paid AI/X calls, merge, deployment, and schedules stay excluded. Record reviewer identity/findings and exact access approval before any advance; credentials, a successful push, or test success do not grant it.
