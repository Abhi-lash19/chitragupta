# Phase 3 post-3A provider checkpoint — OpenRouter setup record (plan 10.4–10.5)

**Status (2026-10-29): OpenRouter offline setup complete; awaiting owner consent. Groq and Sarvam
disabled (owner chose OpenRouter only).** No provider, catalog or inference endpoint has been called; no
credential was read, displayed or created by the agent; no route is pinned (`PINNED_ROUTE = None`), so
OpenRouter cannot be activated yet. Canary inputs are synthetic only. The copied export, private data
and the owner's library database are never canary inputs.

## What is implemented (offline, synthetic tests only)

| Control | Where | Behaviour |
| --- | --- | --- |
| Local key | [`learning/openrouter.py`](../src/chitragupta/learning/openrouter.py) `load_secret` | Reads only the Git-ignored repository-root `.env.chitragupta-ai-local` (`.env.*` rule). It must be a regular file, not a link or reparse point, and at most 4 KiB. Only `OPENROUTER_API_KEY` becomes an in-memory `Secret`, and `Secret` never renders. `GROQ_API_KEY`/`SARVAM_API_KEY` lines are tolerated but never used. Any other key, duplicates or malformed lines refuse. The shell environment and `.env.chitragupta-dev` are never consulted. Fixed error codes never echo values. |
| Exact route | `Route` / `PINNED_ROUTE` | One exact model ID and one upstream (`only` = `order` = `[slug]`) with `allow_fallbacks:false`, `require_parameters:true`, `data_collection:"deny"`, `zdr:true` and `max_price` zero for prompt, completion, request and image. Router aliases (`openrouter/*`) are refused, as are `models`, `route`, `plugins` and tool keys in any profile. The route is part of the policy `config_hash` (work identity). |
| Price/route evidence | `verify_endpoints`, `zero_price_upstreams` | Accepts only the pinned model served by exactly one pinned upstream. Every price field must be exactly `"0"`, with no time-based overrides. Status must be OK. `max_tokens`/`temperature`/`response_format` must be supported, with enough context and completion room. The SHA-256 snapshot digest excludes live uptime/latency figures. |
| Catalog lookup | `fetch_endpoints` | Exactly one `GET /api/v1/models/{author}/{slug}/endpoints`. No retry, redirect, proxy or compression; at most 512 KiB. |
| Served-route check | `providers.OpenAICompatibleAdapter` | OpenRouter requests send `X-OpenRouter-Metadata: enabled`. The single `selected` upstream in `openrouter_metadata` must equal the pin, there must be at most one upstream attempt, and the served `model` must match. Anything else is `uncertain/route_mismatch`, never success. |
| Activation gate | `openrouter.activate`, CLI `learning-run --provider openrouter` | Order: pin present → usable OpenRouter policy → real AppContainer preflight (`isolation.preflight`) → key file → one catalog lookup → verification. Any failure stops before a chat request. `serve --learning-provider openrouter` only lets a policy name the pinned route; it never reads the key or dispatches. |
| Policy/budget | `jobs._validate_policy`, `budgets` | An OpenRouter policy must be USD with zero prices and zero day/batch/session caps; holds are therefore zero. `day_request_cap` is the request ceiling. Uncertain results keep their hold, with no retry or provider switch. |

Evidence: `tests/test_openrouter.py` and the extended `tests/test_learning_provider.py` /
`tests/test_learning_isolation.py` cover changed price, removed/wrong upstream, model mismatch,
fallback injection (two attempts / two selected upstreams), missing metadata, 429, redirect, oversize,
compressed and malformed catalogs, missing isolation and unpinned activation (zero requests, key unread),
and a zero-price worker run that spends 0 and stops at the request cap. Results are in the
[Current handover](decisions-and-progress.md#current-handover-2026-10-28).

## Official documentation findings (public pages read 2026-10-29; most pages are undated)

- **Routing:** `provider.only`/`order`/`allow_fallbacks`/`require_parameters`/`data_collection`/`zdr`/
  `max_price` (USD per million tokens; "will prevent your request from running if the price is not
  available"). The `models` array is a fallback list that can bill a paid model, so it is refused here.
- **Served upstream:** the chat response has no top-level provider field. It is reported only in
  `openrouter_metadata.endpoints.available[].{provider, selected}` when the request opts in via
  `X-OpenRouter-Metadata: enabled`.
- **Endpoints API:** bearer authentication. Its 403 text mentions management keys, so a normal key may
  be refused; if so, activation fails closed with `route_lookup_failed`. Pricing is given as USD-per-token
  strings with optional `overrides`. The schema has **no training/retention fields**.
- **Privacy:** by default OpenRouter stores metadata (token counts, latency) but not prompts/outputs.
  Prompt logging and OpenRouter's own training use are opt-in. Upstream training is governed by separate
  account settings for **paid and free** models. `zdr:true` routes only to ZDR endpoints (list:
  `GET /api/v1/endpoints/zdr`). The ZDR page notes CSAM screening of all traffic from 2026-10-27.
  **Free-endpoint training/retention terms are not documented publicly: still UNKNOWN.**
- **Free variants:** no charge for the `:free` model itself; rate limits differ (earlier record: 20/min,
  50/day under 10 purchased credits).

**Not verified (needs consent):** whether any free endpoint of the shortlisted models
(`openai/gpt-oss-20b:free`, `openai/gpt-oss-120b:free`, `meta-llama/llama-3.3-70b-instruct:free`) is
also ZDR / no-training. Also unverified: whether the endpoints `data.id` and the served `model` keep the
`:free` suffix (a mismatch fails closed and is then pinned via `served_model`), and actual quality and
availability. If no free endpoint satisfies `data_collection:"deny"` + `zdr:true`, the plan's outcome
is "no suitable verified candidate". The owner may then explicitly decide whether to relax ZDR; the
agent will not weaken it.

## Owner configuration steps (the owner does these; never paste a key into chat)

1. **OpenRouter account:** in privacy settings, disable training for both paid and free models and keep
   prompt logging off. Enable ZDR enforcement if you want it account-wide (requests already send
   `zdr:true`). Purchase no credits; a negative balance can block even free calls.
2. **Short-lived key:** create a dedicated key named e.g. `chitragupta-canary`, with the lowest credit
   limit allowed. Note its expiry/revocation date (proposed below).
3. **Local file:** create `C:\task\chitragupta\.env.chitragupta-ai-local` in your own editor, containing
   one line `OPENROUTER_API_KEY=<key>`. Check it is ignored with `git check-ignore -v .env.chitragupta-ai-local`,
   which should report the `.env.*` rule. Do not reuse `.env.chitragupta-dev`.
4. **Revocation:** after the canary expires, delete the key in OpenRouter and delete the local file.
5. **Consent message:** reply with the decisions below (or your changes to them).

## Proposed finite canary limits (owner to approve or amend)

| Limit | Proposed value | Enforced by |
| --- | --- | --- |
| Expiry | One UTC day of your choice; policy `expires_at` = end of that day; key revoked afterwards | policy expiry (code); key revocation (owner) |
| Discovery | ≤ 3 catalog requests, one per shortlisted model, to list zero-price upstreams; no inference | runbook (one call each) |
| Candidates | ≤ 3, evaluated one at a time; each pin is a reviewed code change | `PINNED_ROUTE` |
| Inference per candidate | 24 synthetic card requests in two windows ≥ 1 h apart (12 + 12), including failures | `day_request_cap = 24` (one-day policy); `--max-jobs 12` per run |
| Catalog per candidate | 2 (one per run activation) | one lookup per `learning-run` |
| Total requests | ≤ 3 + 3 × (24 + 2) = **81** | sum of the above; no automatic retry anywhere |
| Tokens per request | `max_input_tokens` 4,000 (UTF-8-byte bound), `max_output_tokens` 1,500 | policy; route `max_output_tokens` |
| Tokens total | input ≤ 288,000, output ≤ 108,000 (worst case, 72 requests) | per-request ceilings × request cap |
| Time | 30 s per request (adapter deadline); `--max-seconds 600` per run; ≤ 2 h total | adapter/worker |
| Concurrency | 1 | single worker |
| Money | **USD 0** for price, day, batch and session caps; `max_price` 0; no credits/top-up/paid fallback | policy validation + request preferences |
| Rate limit / uncertainty | 429 → `rate_limited`, held, end the window; timeout/mismatch → `uncertain`, no retry | adapter + jobs |
| Disclosure | Synthetic post text, synthetic author handle/title/language, body-state/truncation flags, sent to OpenRouter and the one pinned upstream | card context DTO |
| Persistence | Cards and category suggestions stored in a **disposable local synthetic database** only | policy `persist_cards`/`persist_categories` |
| Human E5 review | You score all completed outputs (≥ 24 per candidate) with the plan 10.5 rubric | owner |

Procedural rather than code-enforced: the discovery and catalog-request counts, and the number of
`learning-run` invocations. Code counts dispatched requests per policy day, not catalog lookups.

## Decisions requested from the owner (once)

1. Approve or amend the limits above, and name the canary day.
2. Disclosure consent for the synthetic fields listed, to OpenRouter and the pinned upstream.
3. Confirm the account settings in step 1 and that the key file exists (do not send the key).
4. ZDR policy: keep `zdr:true` (recommended; may leave no free route) or explicitly accept a named
   non-ZDR free upstream after reading its terms.
5. Groq and Sarvam: remain disabled (current choice).
