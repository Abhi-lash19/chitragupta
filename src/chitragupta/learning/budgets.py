"""Atomic finite budgets in integer micro-units (plan 2.2 steps 4, 5 and 7; invariant I6).

Every check and write runs inside the caller's write transaction. A reservation is
the worst case for the attempt (maximum input and output tokens at the policy's
trusted price plus margin). Holds on earlier days still count against today's
dispatch ceiling until they are settled or released, so a new day or batch never
hides an uncertain obligation. ``reserved + spent <= cap`` is also a SQL CHECK.
"""
from __future__ import annotations

from ..contracts import SafeError

MAX_MICROS = 10**15
UNLIMITED_REQUESTS = 100_000


def worst_case_micros(policy, input_tokens: int, output_tokens: int) -> int:
    raw = input_tokens * policy["price_in_mtok_micros"] + output_tokens * policy["price_out_mtok_micros"]
    numerator = raw * (100 + policy["margin_percent"])
    return -(-numerator // (100 * 1_000_000))  # ceiling, integers only


def actual_micros(policy, input_tokens: int, output_tokens: int) -> int:
    raw = input_tokens * policy["price_in_mtok_micros"] + output_tokens * policy["price_out_mtok_micros"]
    return -(-raw // 1_000_000)


def _ensure(repo, account, kind, key, currency, cap, cap_requests):
    rows = repo._batch([("SELECT * FROM learning_budgets WHERE budget_account=? AND kind=? AND period_key=?",
                         (account, kind, key))])[0]
    if rows:
        if rows[0]["currency"] != currency:
            raise SafeError("budget_currency_mismatch")
        return rows[0]
    repo._batch([("INSERT INTO learning_budgets VALUES (?,?,?,?,?,0,0,?,0)",
                  (account, kind, key, currency, cap, cap_requests))])
    return repo._batch([("SELECT * FROM learning_budgets WHERE budget_account=? AND kind=? AND period_key=?",
                         (account, kind, key))])[0][0]


# routine cards / lesson-tutor-memory work / research-brainstorm-plan drafting
LINK_TABLES = ("budget_reservations", "workflow_budget_links", "assist_budget_links")


def reserve(repo, *, owner, run_id, ordinal, account, policy, amount, day, batch_id=None, session_id=None,
            links="budget_reservations"):
    """Hold ``amount`` against every applicable cap or raise ``budget_exhausted`` without writing."""
    if links not in LINK_TABLES:
        raise SafeError("invalid_configuration")
    if type(amount) is not int or not 0 <= amount <= MAX_MICROS:
        raise SafeError("budget_exhausted")
    currency = policy["currency"]
    scopes = [("day", day, policy["day_cap_micros"], policy["day_request_cap"])]
    if batch_id is not None:
        scopes.append(("batch", batch_id, policy["batch_cap_micros"], UNLIMITED_REQUESTS))
    if session_id is not None:
        scopes.append(("session", session_id, policy["session_cap_micros"], UNLIMITED_REQUESTS))
    rows = {kind: _ensure(repo, account, kind, key, currency, cap, requests) for kind, key, cap, requests in scopes}
    outstanding_days = repo._batch([(
        "SELECT coalesce(sum(reserved_micros),0) FROM learning_budgets WHERE budget_account=? AND kind='day'",
        (account,))])[0][0][0]
    for kind, key, cap, requests in scopes:
        row = rows[kind]
        limit = min(cap, row["cap_micros"])
        held = outstanding_days if kind == "day" else row["reserved_micros"]
        if row["spent_micros"] + held + amount > limit:
            raise SafeError("budget_exhausted")
        if kind == "day" and row["used_requests"] + 1 > min(requests, row["cap_requests"]):
            raise SafeError("budget_exhausted")
    steps = []
    for kind, key, _cap, _requests in scopes:
        steps.append(("UPDATE learning_budgets SET reserved_micros=reserved_micros+?, used_requests=used_requests+? "
                      "WHERE budget_account=? AND kind=? AND period_key=?",
                      (amount, 1 if kind == "day" else 0, account, kind, key)))
        steps.append((f"INSERT INTO {links} VALUES (?,?,?,?,?,?,?, 'held')",
                      (owner, run_id, ordinal, kind, account, key, amount)))
    repo._batch(steps)


def _close(repo, owner, run_id, ordinal, spent, state, links="budget_reservations"):
    if links not in LINK_TABLES:
        raise SafeError("invalid_configuration")
    holds = repo._batch([(f"SELECT kind, budget_account, period_key, amount_micros FROM {links} "
                          "WHERE owner_id=? AND run_id=? AND ordinal=? AND state='held'", (owner, run_id, ordinal))])[0]
    steps = []
    for hold in holds:
        charge = hold["amount_micros"] if spent is None else spent
        if charge > hold["amount_micros"]:
            raise SafeError("budget_settlement_exceeds_hold")
        steps.append(("UPDATE learning_budgets SET reserved_micros=reserved_micros-?, spent_micros=spent_micros+? "
                      "WHERE budget_account=? AND kind=? AND period_key=?",
                      (hold["amount_micros"], charge, hold["budget_account"], hold["kind"], hold["period_key"])))
    steps.append((f"UPDATE {links} SET state=? WHERE owner_id=? AND run_id=? AND ordinal=? AND state='held'",
                  (state, owner, run_id, ordinal)))
    repo._batch(steps)


def settle(repo, owner, run_id, ordinal, spent: int, links="budget_reservations"):
    """Replace the hold with the known charge (``spent`` never exceeds the hold)."""
    _close(repo, owner, run_id, ordinal, spent, "settled", links)


def release(repo, owner, run_id, ordinal, links="budget_reservations"):
    """Nothing was charged (provably not sent or not executed)."""
    _close(repo, owner, run_id, ordinal, 0, "released", links)


def charge_worst_case(repo, owner, run_id, ordinal, links="budget_reservations"):
    """Erasure of uncertain work: convert the hold into worst-case spend so no cap resets."""
    _close(repo, owner, run_id, ordinal, None, "settled", links)
