"""Frozen before quality tuning. Every record here is invented, including repository names."""
POSTS = [
    "When moving money between accounts, debit and credit must succeed together. Undo both changes if either fails.",
    "Atlas is a telescope mount. Its motor follows stars across the night sky; exposure tracking depends on polar alignment.",
    "Atlas is a database dashboard. It plots query latency and disk utilisation for database operators.",
    "A readiness probe takes an unhealthy replica out of traffic without restarting its process.",
    "A liveness check restarts a stuck process. Stop routing requests to it while it is unhealthy.",
    "RT: A readiness probe takes an unhealthy replica out of traffic without restarting its process.",
    "A recipe for lemon cake needs zest, flour, butter and sugar; bake until the crumb is set.",
    "For lemon cake, cream the butter and sugar, then fold in zest and flour before baking.",
    "Idempotency keys let clients repeat a payment request without creating a second charge.",
    "Record the request identity before applying a transfer; return its saved receipt when the caller sends it again.",
    "Cache invalidation must include the document revision. Changed evidence must never reuse an earlier answer.",
    "Store derived answers under a digest of the exact source text. A modified document creates a different cache entry.",
    "A saved link with no readable source text.",
]
README = """# LedgerUnit

## Purpose
The README describes atomic transactions for dependent database writes: all updates commit together or all roll back.

## Usage
Use `with db.transaction():` around the account updates. Raising an exception rolls back the transaction.

These are README claims. The implementation has not been inspected.
"""
POSITIVE = (0, "repo")
UNRELATED = (1, 2)
HELD_OUT = [(8, 9), (10, 11)]
