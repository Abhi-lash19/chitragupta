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

The first usable release should support:

1. **Bookmark ingestion:** Securely import my own X bookmarks, including available text, IDs, URLs, author references, linked resources, and retrieval metadata. Deduplicate by stable post ID and support repeatable incremental sync.
2. **Knowledge triage:** Categorize posts by topic and intent, such as Learn, Research, Try, Opportunity, and Reference. Preserve original content separately from generated interpretations.
3. **Search:** Search saved bookmarks and linked resources without requiring embeddings or a vector database initially.
4. **Teach Me:** Generate an understandable, source-grounded explanation of a selected concept on demand.
5. **Research This:** Examine a selected claim or tool using accessible primary sources; show citations, limitations, and unverified claims.
6. **Ask My Knowledge:** Answer questions spanning multiple saved items, with links back to the relevant evidence.

AI enrichment and external research should be **on demand** initially, rather than running expensive operations on every imported post.

## First milestone: prove ingestion before building the app

**Do not implement the full MVP until official X API feasibility is tested.**

The initial experiment should:

1. Verify X developer app permissions, OAuth 2.0 user authorization, bookmark-read access, and current endpoint pricing.
2. Implement an isolated, read-only bookmark ingestion proof of concept with mocked tests first.
3. Make a small real request only after explicit approval and a known cost limit.
4. Verify returned fields, pagination, deduplication, and incremental sync with newly bookmarked posts.
5. Verify rate-limit handling, token expiry/refresh behavior, and actual API usage costs.
6. Record findings and a go/no-go decision before expanding the implementation.

If official access is unavailable or unaffordable, retain the same normalized ingestion interface and validate manual URL or file import instead. Do not silently switch to session-cookie scraping or unofficial authenticated automation.

## Proposed architecture (not yet finalized)

```text
X bookmarks / future feeds / manual links
                  |
                  v
         Source-specific adapters
       OAuth, fetch, pagination, retry
                  |
                  v
       Normalize and deduplicate
                  |
                  v
       Persistent knowledge storage
                  |
         +--------+---------+
         |                  |
         v                  v
   Search & retrieval   Source enrichment
         |                  |
         +--------+---------+
                  |
                  v
         On-demand AI workflows
       Teach / Research / Connect
                  |
                  v
           Web interface
```

### Technology preferences

- **Language:** Python for ingestion, backend logic, and research workflows.
- **Backend:** FastAPI when an HTTP service becomes necessary.
- **Search:** Start with SQLite FTS5 for prototypes; evaluate other retrieval approaches only if needed.
- **Persistent cloud storage:** Decide after validating ingestion and deployment requirements. GitHub Actions runners do not provide persistent application storage.
- **Frontend:** A minimal, mobile-friendly web interface when the ingestion and intelligence flows work.
- **AI:** Provider-agnostic interface; do not commit to a provider or incur API charges without approval.
- **Development:** Private GitHub repository and Codex Cloud, with browser-based workflows; no local clone required.
- **Automation:** GitHub Actions for tests and potentially scheduled collection, once credentials and durable storage are designed.

These are preferences, **not permission to scaffold every component immediately**.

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
| 0 — Foundation | Private repo, project documentation, Codex connection | Planned |
| 1 — Ingestion feasibility | Verified OAuth, access, actual cost, and small real sync | Not started |
| 2 — Reliable collection | Normalization, deduplication, incremental sync, persistent storage | Not started |
| 3 — Knowledge discovery | Classification, searchable library, linked-resource references | Not started |
| 4 — Learning and research | Teach Me, Research This, and cross-bookmark questions | Not started |
| 5 — Personal dashboard | Simple hosted UI and usable daily workflow | Not started |
| Later | Following feed, opportunities, resurfacing, smarter retrieval | Not committed |

## What success looks like

- At least 100 real bookmarks can be imported and searched when access permits.
- Repeated syncs do not duplicate existing records.
- I can quickly find a saved tool or idea without scrolling through X.
- I can learn a concept or research a claim in a short session.
- Research results link to evidence and disclose uncertainty.
- The system helps me apply knowledge rather than simply accumulate content.
- Costs and access limitations are visible and controllable.

## Current status

**Planning / repository initialization.** X developer-console access has been established, but OAuth bookmark-read authorization, real API access, pricing applicability, and syncing have **not** been validated. No production credentials or paid integrations should be assumed to exist.

## Working with Codex

Read this README and [`AGENTS.md`](AGENTS.md) before making changes. Start by inspecting the repository and proposing a small, testable implementation plan. Implement only the approved phase, use mock data by default, run available tests, and keep changes reviewable. Do not create infrastructure or use real credentials without explicit authorization.
