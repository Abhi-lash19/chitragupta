# Phase 3 evaluation record (E1–E5)

Decisions under the [approved implementation plan](phase3-implementation-plan.md) section 8. Synthetic
inputs only ([`tests/phase3_cases.py`](../tests/phase3_cases.py)); cases were frozen before comparison.
Fake/offline verdicts and actual-model verdicts are recorded separately; no fake result is a statement
about Sarvam, Groq or OpenRouter quality, availability or price.

## E1 — provider adapter and isolation (M0, 2026-10-28): direct typed HTTPX adapter selected

**Environment:** Windows 11 Pro 10.0.26300 x64; `C:\task\chitragupta\.venv\Scripts\python.exe`, CPython
3.12.0 (base `C:\Python312`); pip 26.2.1; baseline pins unchanged (Pydantic 2.13.5, pydantic-core 2.46.5,
HTTPX 0.28.1, FastAPI 0.141.1, Starlette 1.6.0, Uvicorn 0.53.0).

### Candidate dependency review (no install; `.venv` unchanged)

Procedure (plan 10.2): exact-pin constraints from the installed baseline
(`tmp/phase3-dependencies/baseline-constraints.txt`, ignored), wheel-only resolution with
`--uploaded-prior-to 2026-10-28T00:00:00Z`, then official PyPI JSON metadata for the top-level packages.

| Candidate (resolved) | New distributions | Decisive findings | Disposition |
| --- | --- | --- | --- |
| `pydantic-ai-slim[openai]` 2.62.0 (MIT, uploaded 2026-10-27) | 17 | Core requires `httpx2>=2.7`, `opentelemetry-api`, `genai-prices`, `griffelib`, `pydantic-graph`; the OpenAI-compatible path needed for Groq/Sarvam/OpenRouter adds `openai` 3.40.0 (Apache-2.0; requires `httpx2`) and `tiktoken` (encoding files are fetched from a remote store on first use unless pre-cached) | **Rejected at dependency review** |
| `any-llm-sdk[openai]` 1.40.2 (Apache-2.0, uploaded 2026-10-26) | 15 | Unconditionally requires the `openai` and `anthropic` SDKs, `openresponses-types` and `rich` — an all-provider stack the plan excludes; `openai` again brings `httpx2` | **Rejected at dependency review** |
| Instructor | — | E1 trigger not met: the direct adapter exposes the required structured output and usage controls | Not evaluated |
| Direct typed HTTPX adapter ([`learning/providers.py`](../src/chitragupta/learning/providers.py)) | 0 | Uses the pinned, reviewed HTTPX 0.28.1 | **Selected** |

Both SDK paths send provider traffic through a second HTTP stack (`httpx2`/`httpcore2` 2.16.0) instead of
the pinned HTTPX baseline. The controls E1 requires — one attempt, no environment proxies/netrc, no
redirects, bounded uncompressed bodies, pinned route verification — would have to be re-established on an
unreviewed stack inside the isolation boundary. Under the plan's rule (least-complex passing adapter; reject
overlapping stacks and remote downloads) neither was installed; no candidate code ran.

**E1 footprint metrics.** Direct adapter: 0 new distributions, 299 lines (`providers.py`), cold import
≈0.57 s cumulative (`-X importtime`, mostly Pydantic, already loaded by the API). Rejected candidates
(not downloaded or imported, so no cold-start figure exists): 17 / 15 new distributions; top-level wheels
`pydantic_ai_slim` 2.64 MB, `openai` 2.35 MB, `any_llm_sdk` 0.37 MB (PyPI metadata). Their full transitive
wheel bytes were not measured.

### Frozen 12-case result (direct adapter, offline in-memory transport)

`tests.test_learning_provider.E1TransportCaseTests`: **12/12 expected outcomes** — valid JSON → completed;
invalid JSON / extra field / wrong enum / excessive text / tool request → `invalid_output`; missing usage →
`uncertain`; refusal → `refused`; connect failure → `not_sent`; read timeout → `uncertain`; 429 →
`rate_limited` (execution unproven); cancellation → `cancelled` with zero transport calls. Every case made at
most one transport call (no hidden retries or fallback); reasons and reprs contain neither the credential
nor source text; modules open no connection at import. Further conservative cases: route/served-model or
upstream mismatch, 5xx, oversize and compressed bodies → `uncertain`; 4xx → `rejected`; truncated output →
`invalid_output`.

**M0 review repairs (self-review subagent, D-58).** Four confirmed defects were each reproduced red, then
fixed: (D1, medium) HTTPX's default `Accept-Encoding: gzip, deflate` would have made every compressed
billed success `uncertain`; the client now requests `identity`. (D2) Only 400/401/403/404/413/422 count as
pre-execution `rejected`; 408/409/499 and other non-200s are `uncertain`. (D3) `"version": true` no longer
passes `Literal[1]`. (D4) A failed token check now terminates the suspended, unjobbed worker and raises
`isolation_unavailable`; a profile is never leaked if its SID cannot be rendered. Also added: a total
per-dispatch deadline (HTTPX timeouts are per read; a slow drip is now `uncertain/deadline_exceeded`).
Forged-citation resolution is M1 work (`learning/cards.py`) and happens before anything is persisted.

### OS isolation (M0 amendment) — PASS on this host

[`learning/isolation.py`](../src/chitragupta/learning/isolation.py); evidence by actual launches in
`tests.test_learning_isolation` (5 tests, none skipped). Mechanism: AppContainer with **zero capabilities**
(token verified before the worker runs: AppContainer, 0 capabilities, low integrity `S-1-16-4096`), job
object (one active process, 256 MiB process memory, 10 s CPU, kill on close, all UI restrictions), OS
child-process creation policy, `DETACHED_PROCESS` (a hidden console would need a `conhost` child), explicit
three-handle inheritance list, explicit environment (`SystemRoot`, `LOCALAPPDATA` → scratch; Windows adds
package-folder `TEMP`/`TMP`), 20 s wall clock, 64 KiB request / 256 KiB response / 16 KiB stderr.

The base runtime (`C:\Python312`) is administrator-owned and grants AppContainers nothing; the boundary
therefore runs a **hash-verified copy** (40 binaries compared byte-for-byte with their sources; standard
library compiled into a stored zip without `site-packages`, tests or GUI modules) in a new directory whose
only package grant is read/execute. Scratch is the only writable path. No system ACL, policy, firewall,
service or software was changed.

| Probe (synthetic sentinels created per run) | Outcome |
| --- | --- |
| Read sentinel in user temp / in a repository-ACL directory | denied |
| Write outside scratch; list user profile | denied |
| Open SQLite sentinel database | failed (`OperationalError`) |
| Spawn child process | refused, WinError 367 (child process blocked) |
| Connect to a parent loopback listener | failed (timeout); listener accepted nothing |
| Parent environment secret / inheritable parent handle | absent / unusable (worker killed or error) |
| Write inside scratch (positive control); bounded echo exchange | allowed / correct |
| Wall-clock, CPU and memory limits | terminated |
| Oversized output, non-JSON output, unknown mode, oversized request, malformed request | fixed errors, fail closed |

Limits of this evidence: Internet denial is inferred from the verified zero-capability token plus the
loopback probe; no public address was contacted. The boundary is proven for standard-library worker code.
Provider HTTP stays in the trusted broker with the reviewed adapter, so no third-party code handles
credentials. Later untrusted parsers (E4/M5) must add their exact files to the image and re-run these probes.

### Live prerequisites still missing (post-M2 checkpoint, plan 10.4–10.5)

Short-lived Sarvam/Groq/OpenRouter credentials and the local secret mechanism, provider/upstream disclosure
consent, finite canary limits, verified zero-price exact OpenRouter routes, and human E5 review. Until then
the provider setting accepts only `disabled` (default) or explicitly labelled `fake`.

### OpenRouter-only offline setup (2026-10-29)

The owner chose OpenRouter only; Groq and Sarvam stay disabled. The exact-route pin, the zero-price
endpoint verifier, the served-upstream check through `openrouter_metadata`, the local key loader and the
activation gate are all implemented. The gate runs the pin, policy, a real AppContainer preflight, the
key and then a single catalog lookup. Everything is tested with synthetic transports only
([checkpoint record](phase3-provider-checkpoint.md)). No route is pinned and no live price, privacy,
quality or availability evidence exists yet: E5 and plan 10.5 criteria remain **unverified**. Isolation
is now also checked at every real activation (`isolation.preflight`, an actual zero-capability launch).

### Network and download consumption (cumulative, plan 10.2 ceilings)

Two `pip lock` resolutions (metadata only via PEP 658 files; no wheel installed) and three PyPI JSON metadata
reads. New distributions installed: **0 / 200**. Package downloads: metadata only (well under 3 GiB). Model
files: 0. Paid services: none.

## E2–E5

Pending at their milestones (M8, M3–M6, M5, M1–M8).
