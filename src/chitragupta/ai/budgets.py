"""Per-feature and per-run limits on top of the shared Sarvam allowance (one ledger: ``learn_spend``).

Every paid call is reserved at its worst case before it is sent, inside the caller's transaction. A reservation
is refused (before anything leaves the machine) when it would take committed spend (settled + open holds) over:
1. the shared allowance (₹100 and 400 requests per UTC calendar month, D-71/D-83) — ``budget_exhausted``;
2. the owner's monthly cap for that feature, or its monthly request cap — ``feature_budget_exhausted``;
3. the run's cap (a research run, an Ask answer) — ``run_budget_exhausted``.
Caps are owner-set (``ai_budgets``); a missing row or NULL means no limit beyond the shared allowance.
"""
from __future__ import annotations

from datetime import datetime, timezone

from ..contracts import SafeError
from ..storage import now


def month_start(at: datetime | None = None) -> str:
    """Start of the current UTC calendar month, in the ledger's timestamp format (D-83: the allowance is monthly)."""
    at = at or datetime.now(timezone.utc)
    return at.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat(
        timespec="microseconds").replace("+00:00", "Z")


# A call counts in the month it was reserved; an open reservation always counts, whatever its month, so a hold
# is never forgotten at a month boundary (it is settled exactly once later).
THIS_MONTH = "(state='reserved' OR created_at>=?)"

FEATURES = ("learn", "ask", "research", "organize", "connections")
# Starting run caps (owner-editable). Research: O3's standard run (≤ 6 searches, ≤ 12 pages, ≤ 2 rounds) was
# estimated at ₹1.5–4 with reasoning; with reasoning off for JSON steps (S0) it measures well under ₹1.5.
DEFAULT_RUN_CAPS = {"research": 1_500_000, "ask": 1_500_000}   # Ask: 4 worst-case calls (Starter) fit
MAX_CAP_MICROS = 100 * 1_000_000


def _committed(repo, where: str, args) -> tuple[int, int]:
    row = repo._batch([(
        "SELECT coalesce(sum(CASE WHEN state='settled' THEN spent_micros ELSE reserved_micros END),0), count(*) "
        "FROM learn_spend WHERE " + where, args)])[0][0]
    return row[0], row[1]


def limits(repo, owner, feature: str) -> dict:
    rows = repo._batch([("SELECT cap_micros, request_cap, run_cap_micros, version FROM ai_budgets "
                         "WHERE owner_id=? AND feature=?", (owner, feature))])[0]
    if rows:
        r = rows[0]
        return {"cap_micros": r[0], "request_cap": r[1], "run_cap_micros": r[2], "version": r[3]}
    return {"cap_micros": None, "request_cap": None, "run_cap_micros": DEFAULT_RUN_CAPS.get(feature), "version": 0}


def check(repo, owner, *, feature: str | None, run_id: str | None, run_cap: int | None, reserve: int):
    """Raise if ``reserve`` more would break the feature or run limit (the shared cap is checked by the caller)."""
    if feature is not None:
        if feature not in FEATURES:
            raise SafeError("invalid_request")
        limit = limits(repo, owner, feature)
        spent, requests = _committed(repo, "owner_id=? AND feature=? AND " + THIS_MONTH,
                                     (owner, feature, month_start()))
        if limit["request_cap"] is not None and requests >= limit["request_cap"]:
            raise SafeError("feature_budget_exhausted")
        if limit["cap_micros"] is not None and spent + reserve > limit["cap_micros"]:
            raise SafeError("feature_budget_exhausted")
    if run_id is not None and run_cap is not None:
        spent, _ = _committed(repo, "run_id=?", (run_id,))
        if spent + reserve > run_cap:
            raise SafeError("run_budget_exhausted")


def run_spent(repo, run_id: str) -> int:
    return _committed(repo, "run_id=?", (run_id,))[0]


def summary(repo, owner) -> dict:
    """Shared allowance plus each feature's committed spend, requests and limits (for the owner's view)."""
    from ..learn import conversations
    features = []
    start = month_start()
    for feature in FEATURES:
        spent, requests = _committed(repo, "owner_id=? AND feature=? AND " + THIS_MONTH, (owner, feature, start))
        features.append({"feature": feature, "committed_micros": spent, "requests": requests} | limits(repo, owner, feature))
    untagged, untagged_requests = _committed(repo, "owner_id=? AND feature IS NULL AND " + THIS_MONTH, (owner, start))
    return {"shared": conversations.budget(repo), "features": features,
            "other_micros": untagged, "other_requests": untagged_requests}


def set_limits(repo, owner, feature: str, *, cap_micros, request_cap, run_cap_micros, expected_version: int) -> dict:
    """Owner action: replace one feature's limits (optimistic version check)."""
    if feature not in FEATURES:
        raise SafeError("not_found")
    for value, top in ((cap_micros, MAX_CAP_MICROS), (request_cap, 400), (run_cap_micros, MAX_CAP_MICROS)):
        if value is not None and (type(value) is not int or not 0 <= value <= top):
            raise SafeError("invalid_request")
    with repo.transaction():
        current = limits(repo, owner, feature)
        if current["version"] != expected_version:
            raise SafeError("version_mismatch")
        at = now()
        if current["version"] == 0:
            repo._batch([("INSERT INTO ai_budgets VALUES (?,?,?,?,?,1,?)",
                          (owner, feature, cap_micros, request_cap, run_cap_micros, at))])
        else:
            repo._batch([("UPDATE ai_budgets SET cap_micros=?, request_cap=?, run_cap_micros=?, version=version+1, "
                          "updated_at=? WHERE owner_id=? AND feature=?",
                          (cap_micros, request_cap, run_cap_micros, at, owner, feature))])
        return limits(repo, owner, feature) | {"feature": feature}
