# Chitragupta

**A personal AI-powered knowledge, learning, and research companion.**

> From saved information to understanding, evidence, and action.

## Why this exists

I regularly discover useful ideas through X (Twitter): AI models, software engineering techniques, coding agents, GitHub projects, research papers, tools, tutorials, and opportunities. I bookmark many of them, but rarely have time to read, verify, organize, or apply them.

Chitragupta is intended to close that gap. Its name is inspired by Chitragupta, the keeper of records in Indian tradition. Instead of becoming another bookmark manager, it should turn information I encounter into a searchable, trustworthy, reusable personal knowledge resource.

**Core principle:** Capture → Organize → Understand → Verify → Connect → Apply.

## What I want to accomplish

- **Learn:** Explain a saved concept from first principles, with clear examples and practical applications.
- **Research:** Investigate claims against original documentation, repositories, papers, and other reliable sources. Distinguish evidence from opinion and uncertainty.
- **Connect:** Find related ideas across saved posts and sources, and synthesize them with traceable references.
- **Act:** Identify tools worth testing, opportunities requiring attention, and ideas worth incorporating into projects.
- **Resurface:** Eventually bring back high-value saved knowledge at useful times rather than generating noisy digests.

The system is **personal and private by default**. It is designed for learning and research, not for publicly republishing X content or selling collected data.

## Intended information sources

| Source | Purpose | Priority |
| --- | --- | --- |
| My X bookmarks | High-intent posts I explicitly saved | First ingestion source |
| My X Following timeline | Recent posts from accounts I follow | Later, subject to API access and cost validation |
| My own X posts | My published thoughts and notes | Later |
| Manually supplied X post URLs | Fallback and ad hoc capture | Useful early alternative |
| External linked sources | GitHub repositories, documentation, papers, articles, and tools referenced by posts | On-demand enrichment |

The X **Following** timeline is not assumed to be identical to the personalized **For You** feed. Access, pricing, and limitations must be independently verified before implementing additional feeds.

## Smallest useful MVP

The long-term goals are listed below. The focused **MVP1 plan** starts with an owner-supplied XUtil JSON export, then adds a private mobile library and automatic AI categorization with short contextual knowledge cards for every valid imported bookmark. A controlled, budget-limited, resumable batch handles learning; deeper research stays user-initiated. These architectural decisions do not approve implementation or paid processing.

1. **Bookmark ingestion:** Securely import my own X bookmarks, including available text, IDs, URLs, author references, linked resources, and retrieval metadata. Deduplicate by stable post ID and support repeatable incremental sync.
2. **Knowledge triage:** Categorize posts by topic and intent, such as Learn, Research, Try, Opportunity, and Reference. Preserve original content separately from generated interpretations.
3. **Search:** Search saved bookmarks and linked resources without requiring embeddings or a vector database initially.
4. **Teach Me:** Generate an understandable, source-grounded explanation of a selected concept on demand.
5. **Research This:** Examine a selected claim or tool using accessible primary sources; show citations, limitations, and unverified claims.
6. **Ask My Knowledge:** Answer questions spanning multiple saved items, with links back to the relevant evidence.

Routine categorization and short cards are **automatic within an approved finite budget policy**, with durable pause/resume and honest limited-context outcomes. No paid processing is approved yet. Deeper explanations/research require an explicit user action and their own scope/cost gate; importing never starts a crawler or research agent.

## MVP1 foundation proposal and approval boundary

Phase 1A now provides an offline XUtil importer, strict validation/normalization, local SQLite migration, source provenance, replay/recovery, and aggregate-only CLI. All **620 supplied records** passed private local acceptance; no bookmark content appears in project documentation. See the [Phase 1A runbook and evidence](docs/phase1a.md) for tested setup/import commands, review findings, and limitations.

Read the proposal in this order:

1. [MVP1 foundation and phased implementation plan](docs/mvp1-foundation.md): scope, architecture, UI, AI, security, acceptance criteria, and Phase 1 checkpoint.
2. [Export review](docs/export-review.md): aggregate schema and quality findings from the entire supplied file, plus synthetic edge-case designs.
3. [Ingestion, Turso data model, and migrations](docs/data-and-ingestion.md): contracts, identity, provenance, failure handling, and persistence design.
4. [Decisions, progress, and open questions](docs/decisions-and-progress.md): proposed decisions, evidence, status, and outstanding approvals.

**Phase 1A PASS; Phase 1B PASS (offline, and live D1-01–D1-06 by independent review D-47).** Owner-executed P1-08 records 133 installed tests / 131 passed / two expected skips, eight migrations, synthetic CLI/integrity and validated cleanup PASS. This closes the remaining artifact gate alongside independent D-33/D-34 review and private P1-02 acceptance. See [final evidence reconciliation](docs/phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18). Phase 2 progress is under [Current status](#current-status); publication remains separately gated; see [D-47](docs/phase1b-readiness.md#independent-d1-06-acceptance-review-2026-10-18-d-47).

Official X API ingestion is a later, independently gated adapter to the same source-independent normalization and trusted repository write boundary; it is not a second database path. Before any live request, verify OAuth user authorization, current permissions/terms, pricing and an explicit cost limit, pagination/cursor recovery, refresh-token rotation, rate limits, retention and actual usage costs. File import does not demonstrate official API feasibility and does not authorize session-cookie scraping or authenticated automation.

## Selected MVP1 architecture

```text
Private JSON → Python validation/normalization → owner-scoped storage
                                  |                    |
                                  v                    v
                     durable learning backlog    FastAPI API
                                  |                    |
                      budget-limited Python      same-origin private UI
                           batch runner          Next.js + TypeScript
                                  |                   + Tailwind
                      validated categories
                       and short source-bound cards
```

- **Backend:** Python 3.12 for source-independent ingestion, FastAPI APIs, storage, migrations, and one resumable batch runner. No broker or distributed worker platform.
- **Frontend:** Next.js App Router + strict TypeScript + Tailwind. The [UI comparison](docs/mvp1-foundation.md#server-rendered-python-versus-nextjs) weighs the extra toolchain against reusable interactive import/learning controls and chooses this stack. FastAPI remains the only domain/auth/persistence authority; no duplicated backend in Next.js.
- **Storage:** Turso target, local SQLite development. Validate the exact `chitragupta-dev` engine/client early in Phase 1B; local SQLite alone does not establish compatibility. `chitragupta-personal` stays denied without separate authorization.
- **Search:** FTS keyword search, tested against the intended engine; no vector database initially.
- **Learning:** Every valid item enters a durable backlog; bounded approved batches generate categories and short evidence-aware cards. Missing text permits abstention and an explicit limited-context card, never invented source content. User edits override generated labels.
- **Evidence/security:** Immutable source revisions, separately stored generated output, source-bound citations, owner isolation, read-only model input, deterministic validated writes, and private/no-store frontend data.
- **Development:** Existing isolated Codex checkout, reproducible Python/Node toolchains added only in their owning phases, synthetic tests, evidence-based self-review checkpoints (independent review only on owner request, D-58). Deeper research, official API collection, scheduling, and deployment remain separately scoped.

This is the selected planning architecture, not a working integration or permission to scaffold every component.

## Data and evidence principles

- Preserve source IDs, URLs, available original text, fetch timestamps, and provenance.
- Separate original posts, linked source material, classifications, lessons, research outputs, and user notes.
- Treat social-media claims as unverified until corroborated.
- Attribute evidence to its original source; do not invent citations or imply a source was checked when it was not.
- Clearly distinguish observed facts, generated explanations, hypotheses, and recommendations.
- Expect deleted, unavailable, edited, or partially accessible content.
- Avoid collecting unnecessary personal information and respect source-platform terms and API restrictions.

## Security and cost boundaries

- Never commit API keys, OAuth access/refresh tokens, session cookies, personal bookmark exports, or database contents.
- Keep runtime credentials in the secret store appropriate to the environment (for example, GitHub Actions secrets for Actions jobs). GitHub Actions secrets are not automatically available to Codex Cloud or hosted services.
- Use placeholders and mocks in tests and examples.
- Do not call paid APIs, buy credits, enable auto-recharge, or schedule billable ingestion without explicit approval.
- OAuth must use appropriate user authorization for private bookmarks; an app-only bearer token is insufficient.
- Plan for refresh-token rotation and secure persistence before unattended syncing.
- Use least-privilege permissions and never log tokens or sensitive headers.

## Delivery phases

| Phase | Outcome | Status |
| --- | --- | --- |
| 0 — Review and design | Full private export audit and architecture/batch/UI/dev-gate plan | Baseline documented |
| 1A — Offline ingestion foundation | Versioned normalization, local migration, idempotent import, acceptance tests | **PASS:** independent review, private acceptance and owner-executed P1-08 reconciled |
| 1B — Early dev compatibility | Exact `chitragupta-dev` target, synthetic-only transaction/constraint/FTS/driver checks | Offline **PASS**; live D1-01–D1-06 **PASS** (independent review, D-47) |
| 2 — Private responsive library | FastAPI contract/API, typed synthetic mocks, Next.js/TypeScript/Tailwind desktop/mobile UI, search and manual triage | **Plan approved** ([D-48](docs/phase2-plan.md), amended D-55/D-57). M0–M4 committed, M4 closed (D-56); M5 integration **self-review PASS**; M6 review findings F1/F2 repaired (D-59, self-review PASS); awaiting the owner's local check, O8, the M6 self-review and the owner's closure decision; local-only, no live DB |
| 3 — Automatic learning | Durable budgeted batches, categorization, short evidence-aware cards, coverage controls | Not approved; live provider/budget policy separately gated |
| 4 — Operational readiness | Authenticated routing, backup/restore, erasure, safe startup | Not approved; personal access and deployment separately gated |
| Later | Official X API, feeds, user-initiated deep research, cross-library answers, digests | Outside MVP1 |

## What success looks like

- The supplied 620-item workload is fully accounted for: 618 text-bearing items and two retained metadata-only placeholders, with searchable local provenance.
- Repeated imports do not duplicate existing records or completed learning jobs.
- I can quickly find a saved tool or idea without scrolling through X.
- I can learn a concept or research a claim in a short session.
- Every valid imported bookmark has visible learning progress toward categories and a short card under the approved budget; limited-context, failed, paused, and completed outcomes remain distinct.
- Cards cite available source claims and disclose uncertainty; deeper research stays user-initiated.
- The system helps me apply knowledge rather than simply accumulate content.
- Costs and access limitations are visible and controllable.

## Current status

**Phase 1A PASS; Phase 1B PASS (offline and live D1-01–D1-06, D-47).** Independent repair review, private 620-record acceptance and owner P1-08 evidence are complete for the identified implementation; owner installed-wheel tests remain historical (133 run / 131 passed / two expected skips). Accepted platform risks remain explicit. The **Phase 2 plan is approved (D-48)**; M0–M4 are committed and M4 is closed on independent review (D-56). M5 connects the real Next.js UI to the local FastAPI service and SQLite, with the A1 warm editorial design (D-55) and the D-57 decisions, and has **self-review PASS**: Python 212 run / 211 passed / one expected symlink skip; mock browser 221 passed / 59 viewport skips; integrated real-app 105/105; list/search p95 87/61 ms; first-load JS 145.7 KiB (budget 180). A non-author M6 readiness review found two defects: erased text left in the FTS5 index (F1) and rowid-REPLACE bypasses on evidence tables (F2). The owner then removed mandatory independent review (D-58), and both repairs have self-review PASS (D-59): Python 214 run / 213 passed / one expected skip; integrated 105/105. **Stopped** for the owner's local check, O8 private acceptance, the M6 self-review and the owner's Phase 2 closure decision. [M5 evidence](docs/phase2-m5-verification.md); [M3/M4 evidence](docs/phase2-m34-verification.md). Further live access, private P2-02 acceptance, Phase 3, publication and deployment are not approved.

## Working with Codex and Claude Code

Phase 2 M0–M5 are implemented on `phase2/private-library` (M5 self-review,
D-57; M6 repairs D-59), stopped for the owner's local check, O8 and the M6 self-review. To try the UI with mocks or
the real local app on synthetic data, follow the
[Windows PowerShell manual walkthrough](docs/phase2-m2-manual-verification.md)
(section 7 runs the real app). The canonical handover records current evidence and gates.

Read this README and [`AGENTS.md`](AGENTS.md) before making changes. Both tools follow its "Shared agent workflow". Resume from Git state and the tracked handover in [decisions and progress](docs/decisions-and-progress.md), then continue the approved milestone instead of re-planning. Implement only the approved phase, use invented data by default, run available tests, and keep changes reviewable. Do not create infrastructure or use real credentials without explicit authorization.


### Dev DB integration (A5 / D-61, 2026-10-21)

Explicit local and Dev Turso API modes are implemented using the existing bounded
Hrana transport. See [Dev integration evidence and exact startup commands](docs/dev-db-integration.md)
for the current acceptance status, one-shot 100-request verification and owner UI
startup. Credentials stay in ignored `.env.chitragupta-dev`; remote erasure and
`chitragupta-personal` access remain unavailable. This does not close O8 or Phase 2.
