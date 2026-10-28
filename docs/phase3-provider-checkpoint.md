# Phase 3 post-3A provider checkpoint — preparation record (plan 10.4–10.5)

**Status: prepared, awaiting owner decisions. No provider was called and no credential exists.** This file
records public-documentation findings (official pages only, read 2026-10-28; most pages carry no date) and
the concrete decisions the owner must make once at the post-M2 checkpoint. Nothing here authorizes a call.
Canary inputs are synthetic only (never the copied export or private data).

## Findings from official public documentation

| Provider | Endpoint / model | Structured output and usage | Data use (default) | Price / limits |
| --- | --- | --- | --- | --- |
| Groq | `https://api.groq.com/openai/v1`; small models `openai/gpt-oss-20b`, `openai/gpt-oss-120b` | `json_object` on all models; strict `json_schema` on gpt-oss models; usage `prompt_tokens`/`completion_tokens` | No training without permission (Services Agreement §4.2, modified 2026-06-22); inputs/outputs may be logged up to 30 days for abuse monitoring; Zero Data Retention selectable in Data Controls (eligibility wording differs between docs and agreement) | gpt-oss-20b $0.075 in / $0.30 out per 1M tokens; gpt-oss-120b $0.15 / $0.60; free-plan quotas did not render (UNKNOWN) |
| Sarvam AI | `POST https://api.sarvam.ai/v1/chat/completions`, model `sarvam-105b` (Sarvam-M deprecated) | `json_schema` (strict off by default) / `json_object`; usage includes reasoning tokens billed as output | **Trains on inputs/outputs unless the Owner opts out** (privacy policy updated 2026-07-29); retention docs conflict (30 days vs. indefinite until set); "No retention" option exists | ₹15 in / ₹60 out per 1M tokens (tax not stated); ₹100 credits for verified users; 60 requests/min pay-as-you-go |
| OpenRouter | `provider.order` / `only`, `allow_fallbacks:false`, `require_parameters:true`, `data_collection:"deny"`, `zdr:true`, `max_price` | Served upstream is not a top-level response field: needs `X-OpenRouter-Metadata` or the generation lookup | OpenRouter stores only metadata by default; prompt logging/training opt-in; upstream policies shown per endpoint (JS-rendered); free-endpoint training/retention UNKNOWN | `:free` variants: 20 req/min; 50 req/day (<10 credits purchased); negative balance can block even free calls |

No provider documents that an HTTP 429 means the request was not executed. The adapter therefore keeps
`rate_limit_not_executed=False` for all three: a 429 stays `rate_limited` (held, never retried automatically).

## OpenRouter zero-price shortlist (provisional, unverified)

`openai/gpt-oss-20b:free`, `openai/gpt-oss-120b:free`, `meta-llama/llama-3.3-70b-instruct:free` are labelled
"Free" on public pages, but **no exact upstream route, zero input/output/request price or upstream data
policy could be proven from public HTML** (two slug pages returned 404). Under plan 10.5 a candidate without
a pinned upstream route and dated zero-price/privacy evidence must be rejected. Verifying them needs either
the owner's reading of the logged-in model pages or the endpoints/catalog API within the checkpoint's finite
request budget.

## Decisions requested from the owner at the checkpoint (once)

1. **Per provider: approve, decline or defer.** Defer/decline keeps that provider disabled; offline work continues.
2. **Disclosure consent:** which synthetic fields (post text, author handle, title, language) may be sent, and
   output persistence (cards and category suggestions) per provider/upstream.
3. **Secrets:** the local secret mechanism, location, expiry and revocation for short-lived keys (never a chat
   paste, never `.env.chitragupta-dev`).
4. **Account settings before any call:** Sarvam training opt-out and "No retention"; Groq Zero Data Retention;
   OpenRouter `data_collection:"deny"`, ZDR and the free-model training toggle.
5. **Finite canary limits:** expiry; per-request and total input/output tokens; per-provider and total request
   ceilings (including catalog/preflight/failures); per-request timeout and total wall clock; concurrency one;
   monetary ceilings (OpenRouter **zero**; any non-zero Groq/Sarvam spend needs explicit amounts).
6. **OpenRouter route evidence:** confirm or supply exact upstream + zero-price + privacy evidence per shortlisted
   slug, or authorize a bounded endpoints-API lookup.
7. **Human E5 review scope** for canary outputs (at least 24 synthetic cases per candidate per plan 10.5).

## Prepared technical state

- Adapter: direct typed HTTPX, one attempt, pinned model/route, served-model and upstream verification, token
  estimate method pinned in the profile identity (`utf8_bytes` for every real provider).
- Isolation: M0 AppContainer boundary PASS on this host ([E1 record](phase3-evaluations.md)).
- Policy gate: `PUT /learning/policy` accepts only `fake` until a verified provider profile exists; budgets,
  holds, fences and uncertainty handling are implemented and tested offline (M1).
- Synthetic canary inputs: [`tests/phase3_cases.py`](../tests/phase3_cases.py) seed cases.
