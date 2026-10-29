# Phase 3 Dev verification `phase3-final-synthetic-v1` (plan 10.3, as amended by D-70)

## Runner

**Code:** [`phase3_dev_verification.py`](../src/chitragupta/phase3_dev_verification.py) and the thin
[`scripts/phase3_dev_verify.py`](../scripts/phase3_dev_verify.py).

**Bounds:**
- One transport and one invocation: 180 requests / 600 s, including close.
- A step starts only while 20 requests and 30 s remain.
- The exclusive receipt `tmp/phase3-final-synthetic-v1.json` is written before the first request and never reused.
- No retry.

**Fixed plan:**
1. Read-only preflight. Unknown versions, a history gap, changed checksums or any schema difference refuse.
2. Controlled forward migration of exactly the pending suffix, in one transaction.
3. Exact schema check, then a collision check for the fresh synthetic owners.
4. Fake-provider policy, then a plan, a queued plan draft, the fake draft worker and an If-Match adoption.
5. Denial probes as `synthetic-phase3-negative-<uuid>`, then aggregate item-delta and foreign-key checks.

**Never:** reading other owners' content, deletion, erasure, reset, or any provider/search/public-URL call (the fake provider and injected fetch are used).

**Not separately enforced:** the plan's "≤ 4 s per SQL transaction". Only the 600 s total and the transport timeouts apply.

## Attempt 1 (2026-10-30 IST / 2026-10-29 19:19Z): BLOCKED `remote_request_limit`, no commit

| Field | Value |
| --- | --- |
| Preflight | Recognized schema: 11 migrations applied (Phase 2), 621 items in aggregate. Pending: `0003`, `0003a`, `0003b`, `0003ba`, `0003c`, `0003d`, `0003da` |
| Requests / time | **180 / 180** in 27 s, all within the forward-migration step |
| Result | The transport refused request 181 before sending it. COMMIT was never sent, so the migration transaction cannot have committed. Dev should still be at 11 migrations. This was **not re-read**, because the allowance is spent |
| Synthetic data | None written (the run stopped before any synthetic step) |

**Root cause (reproduced offline, failing first).** The 0003a follow-up called `search.rebuild()`. It re-projects every item through about 11 dependent single-statement round trips (`search.sync_item`), which over Hrana means about 11 requests per item, so roughly 6,800 for Dev's 621 items. The rehearsal had seeded only 2 items, so it missed this.

**Fix:** `search.rebuild_batched` uses one read batch and one write batch per 50 items, and both the 0002 and 0003a follow-ups now use it.
- `test_batched_rebuild_equals_the_per_item_rebuild`: identical `library_entries` and `items_fts` rows on 620 items with a manual topic, and `check()` finds 0 mismatches.
- A populated 620-item forward migration over loopback Hrana now costs **94 requests**; a test bounds it at ≤ 100.
- The rollback-on-backfill-failure invariant still holds (`test_library`).

**Re-planned rehearsal at Dev size** (620 existing items, `tests/test_phase3_dev_verification.py`): **157/180 requests, PASS**.

| Step | Requests at step start |
| --- | --- |
| schema | 1 |
| policy | 71 |
| plan_draft | 79 |
| denial | 149 |
| aggregate | 151 |

The other measured steps do not fit alongside the migration within the unchanged bound: the synthetic import costs 33, a fake card 50 and research 59. They remain covered offline. Card and label paths also have loopback Hrana parity tests.

**Status:** BLOCKED, awaiting owner authorization. A second live attempt needs explicit owner authorization (plan 10.3: no retry or new allowance without it), for example a new task ID `phase3-final-synthetic-v2` with the same bounds. The consumed receipt is preserved.
