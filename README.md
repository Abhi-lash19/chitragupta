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
| 2 — Private responsive library | FastAPI contract/API, typed synthetic mocks, Next.js/TypeScript/Tailwind desktop/mobile UI, search and manual triage; bounded Dev integration | **CLOSED / PASS by owner decision D-63 (2026-10-27):** D-62 evidence and operating limits accepted; no repeat private acceptance required |
| 3 — Expanded learning programme (3A–3D) | Organize/cards/discover; guided lessons/tutor/memory; controlled research; connections/brainstorming/editable plans | **Programme approved (D-64); implementation separately gated.** [Consolidated specification](docs/chitragupta-phase3-consolidated-specification.md); P3-01–P3-06 retained; provider/disclosure/budget policy separately gated |
| 4 — Operational readiness | Authenticated routing, backup/restore, erasure, safe startup | Not approved; personal access and deployment separately gated |
| Later | Official X API, feeds, unrestricted cross-library answering, digests | Outside the approved programme; selected-source lessons and user-controlled research are now in 3B/3C |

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

**D-82 implementation (21 November 2026, working tree only):** saved posts and
repositories now show immediate attributed extracts, Knowledge has a bounded source
graph with BERTopic topic suggestions and real GraphRAG context, and a selected
connection can become an editable Research draft carrying both source revisions.
Research starts separately. Existing views and workflows are retained.
**Overall self-review: FAIL** because the required useful-link improvement did not
pass (6/10 versus 8/10 on frozen invented examples). No deployment or acceptance is
claimed. [Verification, actual ₹1.005810 spend and remaining gaps](docs/d82-verification.md).

**Phase 1A and Phase 1B PASS; Phase 2 CLOSED / PASS (D-63, 2026-10-27).** The owner accepts D-62's scoped self-review and owner-confirmed import, search, notes persistence after restart and mobile UI acceptance, with the recorded operating limits. Historical final evidence: Python 224 run / 223 passed / one expected Windows symlink skip; integrated browser 105/105; permission hooks 34/34; one Dev verification used 75/100 HTTP requests. These are recorded results, not new runs. Owner testimony is not an agent-run private P2-02 count report. Earlier findings and results remain in [M5 evidence](docs/phase2-m5-verification.md), [M3/M4 evidence](docs/phase2-m34-verification.md) and [Dev evidence](docs/dev-db-integration.md).

**New direction (D-71, 2026-11-01): one genuinely usable workflow first.** **Learn** answers natural questions about one saved post with a real Sarvam model (`sarvam-105b`), streamed and saved per post, with no form, worker command or refresh. It is limited to a ₹100 allowance and 400 requests per month (D-83; originally a one-off testing allowance), and sends nothing until the owner adds a key and confirms zero retention. Setup, privacy and costs: [docs/learn.md](docs/learn.md). Live Sarvam verification is pending the owner's key.

**Topic-first Home (D-72, 2026-11-02).**
- **Organizing:** fully automatic, with no button or worker command. New, changed and never-organized posts are sorted in the background (at server start, after imports and when Home is opened), into an editable category → topic → subtopic tree with a dedicated GitHub category. It uses a local CPU embedding model (`bge-small-en-v1.5`, chosen by measurement), the existing FTS5 index and the owner's corrections.
- **Review:** uncertain posts wait in a review inbox. Sarvam decides them only when the owner opens the optional section and starts a capped job, within the same ₹100 allowance.
- **Home** (the landing page `/`): Browse by topic first, then Review, Recently added and Continue. Navigation is Home, All posts (`/library`), Review, Research, Import and Data. Learning happens inside each post (**Learn**); the older offline learning pages are no longer in the navigation.

Design, measurements and testing steps: [docs/library-map.md](docs/library-map.md).

**GitHub Stars (D-73, 2026-11-02).** Your public starred repositories are imported read-only through GitHub's official API, using a token in the ignored `.env.chitragupta-github-local`.
- **Sync:** automatic at start and every 6 hours, plus **Sync now** on Import. It is incremental and rate-limit aware, and resumes after a restart.
- **Repositories:** each saves its README, metadata and topics, and appears under GitHub and its technical topics. Unstarred ones are kept and marked.
- **Learn:** each repository has its own Learn conversation over its README. For code questions it reads up to 3 public source files at an exact commit and lists every file it read.

Setup, privacy and testing steps: [docs/github-stars.md](docs/github-stars.md).

**Docker Desktop and private CI/CD (D-74, 2026-11-02).** The real FastAPI backend and production Next.js frontend run together with Docker Compose. The SQLite library lives in the persistent `chitragupta-data` volume. The existing key files are mounted read-only into the backend only, and the app is reachable at `http://127.0.0.1:3000` on this PC only.
- **Library tools:** `tools` commands import an existing library, back up, restore and migrate. They never overwrite or delete a library.
- **CI:** GitHub Actions checks every pull request.
- **Publishing:** after a merge to `main`, both images are published privately to GHCR; publishing refuses if a package is public.

Setup, daily use, updates, backup/restore and troubleshooting: [docs/docker.md](docs/docker.md).

**Research with Sarvam (D-75, 2026-11-03).** Start research from a saved post or repository with a natural question.
- **Sources:** **Suggest sources** lists the post's links, relevant repository files at one exact commit and, only if you allow sharing the question, pages Sarvam proposes. Suggestions are proposals; every fetch, disclosure and save still needs its own exact permission.
- **Reports:** **Write report with Sarvam** gives an answer, findings, limitations and uncertainties. Every citation is matched word for word against the pages you allowed it to read; unmatched claims are saved only as "insufficient evidence". Each run adds a report version and never changes an earlier one.
- **Storage and safety:** sessions, evidence and reports survive restarts. In Docker, page text is extracted in a seccomp-sandboxed worker with no network or write access.

How it works, what Sarvam sees and testing steps: [docs/research.md](docs/research.md).

**Learn, Research and Ask My Library (S1–S7 of [docs/learn-research-ask-plan.md](docs/learn-research-ask-plan.md),
in progress, 2026-11-05).**
- **Learn** brings in other saved things that Prism judges relevant, cited as chips.
- **Research this** runs one approved, capped investigation: scholarly search (arXiv, Crossref, OpenAlex) and optional Tavily web search,
  sandboxed reading including PDFs, and a cited report that starts with a plain summary.
- **Ask My Library** answers across the whole library and says plainly when nothing saved covers a question.
- Answers render tables, code and diagrams safely. Per-feature spending limits sit on top of the shared allowance.

Details: [docs/learn.md](docs/learn.md), [docs/research.md](docs/research.md), [docs/ask.md](docs/ask.md). Status and
evidence: the current handover in [docs/decisions-and-progress.md](docs/decisions-and-progress.md).

**Roadmap (D-78), all six steps implemented.** Step 1, legacy cleanup (Plans, Brainstorms and the old
`/connections` page removed), was done on 2026-11-05. Steps 2–6 were owner-authorized as one run (D-79) and done
on 2026-11-06 with a separate ₹5 test allowance. See [docs/knowledge-graph.md](docs/knowledge-graph.md) and
[docs/research.md](docs/research.md).
2. **Research:** general web search with Tavily (free tier only, a key file of its own, local caps of 40 a day
   and 800 a month), source-quality ordering, a plain-language **Explained** section, and a list of pages that
   could not be read. Search snippets are never evidence.
3. **Knowledge graph:** concepts and evidence-backed connections in SQLite, built locally and incrementally with
   no AI call. Confirm, Reject and Correct feedback survives revisions and removals.
4. **Graph-aware Learn and Ask:** confirmed and strong connections join the context, still behind the relevance
   check. Each cited answer gets one Prism citation-support check.
5. **Discoveries:** at most 3 per pass, 10 open at a time, each with quotes from both items. A pair you reject is
   never proposed again.
6. **Learning path:** progress only as you mark it, next concepts that say why they are suggested, and
   experiments and applications on request, each grounded in a saved excerpt.

**Phase 3 implementation under the approved plan (D-68), offline only; the workflows below use no real provider.**

| Milestone | Status |
| --- | --- |
| 3A (M0–M2) | Self-review PASS: cards, categories, topics, dashboard. |
| M3/M4 | Lessons, tutor and automatic memory: backend, API and UI implemented. Their queued runs are processed only by an explicit, bounded command: `learning-run --work workflows --provider fake` (`--work cards`, the default, keeps routine cards unchanged). |
| M5–M7 | Research permissions and bound exact-URL fetch (off unless `serve --research-fetch enabled`; on by default in Docker), evidence assessments and reports: backend, API and UI implemented. Research now uses real Sarvam instead (D-75). Connections, brainstorms and editable plans were **retired on 2026-11-05 (D-78)**; item-level Connections replace the old `/connections` page, and the historical rows are kept. |
| M8 | Offline PASS: lexical retrieval baseline measured. Embeddings not adopted (candidates not installed, so unmeasured). |
| M9 | Offline regression and local upgrade/backup/restore/erasure evidence PASS. The bounded Dev task is blocked until the owner provides backup/restore evidence. |

- **OpenRouter:** the D-69 real-bookmark canary found no suitable zero-price route, so OpenRouter stays disabled.
- **Learning:** runs only with the offline `fake` provider, visibly labelled.
- **Evidence and gates:** see the Current handover in [decisions and progress](docs/decisions-and-progress.md). D-65/D-67 workflow rules and the Git/publication and Phase 4 boundaries still apply.

## Working with Codex and Claude Code

Phase 2 implementation is merged into local `main` (integration merge `b38a4db`);
the canonical handover records the current working branch and owner gates. For the UI with mocks or
the real local app on synthetic data, follow the
[Windows PowerShell manual walkthrough](docs/phase2-m2-manual-verification.md)
(section 7 runs the real app). The canonical handover records current evidence and gates.

Read this README and [`AGENTS.md`](AGENTS.md) before making changes. Both tools follow its "Shared agent workflow". Resume from Git state and the tracked handover in [decisions and progress](docs/decisions-and-progress.md), then complete explicitly authorized milestones without repeated confirmation of routine choices, checks and in-scope repairs. Use invented data by default; stop for new scope or permission boundaries. Programme approval alone is not implementation approval. Leave changes unstaged and uncommitted unless the owner delegates an exact Git action.


### Dev DB integration (A5 / D-61, 2026-10-21)

Explicit local and Dev Turso API modes are implemented using the existing bounded
Hrana transport. See [Dev integration evidence and exact startup commands](docs/dev-db-integration.md)
for the current acceptance status, one-shot 100-request verification and owner UI
startup. Credentials stay in ignored `.env.chitragupta-dev`; remote erasure and
`chitragupta-personal` access remain unavailable. D-63 subsequently closes Phase 2
using D-62 evidence and accepted limits. D-65 governs future bounded Dev tasks;
the completed one-shot verification and its unused request budget cannot be reused.
