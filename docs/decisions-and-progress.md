# MVP1 decisions, progress, and questions

Updated: 2026-10-15. This records planning decisions and execution approvals separately. [Foundation plan](mvp1-foundation.md) defines scope/acceptance; [data design](data-and-ingestion.md) defines contracts/migrations. No implementation phase or live access is approved.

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
| D-12 | Current authorization | Review/refine documentation, then commit and push documentation to the existing GitHub branch. No application features, live DBs, paid calls, merge, deploy, or schedules. | This publication permission does not approve any implementation phase. All `chitragupta-personal` access requires separate explicit authorization. |
| D-13 | Retained scope control | No new reusable skills, frameworks, service scaffolds, CI or hosting manifests during documentation review. | Add only when a phase's acceptance needs them; no distributed worker infrastructure for a single-owner backlog. |

## Progress and evidence

| Work | Status | Evidence / next gate |
| --- | --- | --- |
| Initial repository/export review | Completed | Full 620-record read-only audit and structural findings in [export review](export-review.md); no private content copied into docs |
| Upstream instruction reconciliation | Completed | Fetched the existing GitHub branch, preserved its newer AGENTS rules, and rebased the local branch onto that revision; no merge commit or source changes |
| Automatic-learning refinement | Documented, not implemented | All-valid-item coverage, limited-context outcomes, backlog/backfill, leases, budgets, attempts, uncertainty, and erasure now specified |
| UI architecture review | Completed planning decision | Next.js/TypeScript/Tailwind selected with explicit tradeoffs and one FastAPI ownership/security boundary |
| Early dev gate | Documented, not executed | Phase 1B sits immediately after local tests/review; exact dev target and separate access approval required |
| Phase 1A | **Not approved; not started** | Offline acceptance P1-01–P1-08 and independent review pending |
| Phase 1B | Not approved; not started | Dev-only acceptance D1-01–D1-06; no database has been accessed |
| Phase 2 | Not approved; not started | Mobile library/API/FTS/contract/build/security gates follow reviewed dev validation |
| Phase 3 | Not approved; not started | Automatic batch/category/card gates P3-01–P3-06; separate live-provider consent and finite budget required |
| Phase 4 | Not approved; not started | Operational auth/recovery/retention gates; no first-time dev validation deferred here |
| Official X/API/deep research | Outside MVP1; unverified | Later user-initiated/scoped feasibility and access/cost approval |
| Application tests and integrations | Not run: no application exists | No UI build, provider call, live Turso test, real DB migration, merge, or deployment |
| Documentation validation | Passed local review | Six Markdown documents, 21 local links/anchors, 30 phase acceptance gates, migration ownership, whitespace/conflict markers, documentation-only scope, and private-value/excerpt/credential scans checked |
| Documentation publication | Authorized for this revision | Commit/push follows final staged review; actual commit and remote result are reported in chat and Git history rather than assumed here |

### Review evidence and risks

The earlier complete-file audit checked 620 unique identities, five key profiles, all field/null/type and array shapes, timezone-aware dates, URL syntax without fetching, and content-quality heuristics. It did not verify claims, infer semantic categories, or validate an importer/provider. No application test success is implied.

This revision reviewed every repository Markdown document for obsolete on-demand-only learning, permanently skipped placeholders, template-only UI, deferred compatibility, stale publication restrictions, broken references, and missing gates. Local checks passed for links/anchors, five ordered implementation stages, 30 acceptance IDs, and migration ownership. Privacy scans found no exact matches to 804 exported IDs, 1,547 URL values, 607 source bodies of at least 20 characters, account/filename values, or 756 scanned author/handle values of at least six characters; 158,589 whitespace-normalized 64-character source windows also produced no matches. Common credential-pattern scans found no matches. These checks plus a separate manual review pass validate documentation, not application functionality or semantic model quality. Independent implementation review remains pending; self-review is not independent approval. The final staged scope must match these reviewed files before publication.

Principal implementation risks and mitigations are in [the foundation plan](mvp1-foundation.md#security-review-risks-and-controls). Especially review uncertain paid attempts, budget rollover, revision/deletion races, client/engine FTS compatibility, and Next.js cache/session boundaries. If a required capability or permission is absent, report the precise blocker; do not quietly switch architecture or skip a gate.

## Remaining questions and defaults

| Question | Default / decision boundary | Resolve before |
| --- | --- | --- |
| Approve Phase 1A offline implementation and the private local acceptance run? | Await explicit approval; no coding now | Any application/dependency/migration work |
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

Agreed planning refinements: automatic bounded learning for every valid import, reconsidered UI architecture with a documented choice, early dev-only Turso validation, and preserved evidence/security/data principles. **No application implementation or live access has been approved.**

Current explicit permission: review/validate, then commit and push these documentation changes to the existing GitHub branch; do not merge or deploy. The initial planning-only no-Git instruction has been superseded for this documentation task, not for future code.

**Next requested decision: approve Phase 1A only**, as scoped in [the approval checkpoint](mvp1-foundation.md#phase-1-approval-checkpoint). After passing tests and independent review, request the precise Phase 1B `chitragupta-dev` access approval. Record reviewer identity, findings, and the user's exact approval scope before advancing. Do not infer permission from available credentials, a branch push, test success, or silence.
