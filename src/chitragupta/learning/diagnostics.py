"""Opt-in structured provider diagnostics (JSON lines) that cannot carry content or secrets.

Nothing is logged unless a caller passes a ``DiagnosticLog``. Every field name comes from a fixed
allowlist, and every value must be a bool, a finite number, None or a short *token* (no spaces, at most
96 characters, no key-like prefix). Free text cannot pass, so a prompt, bookmark text, raw response,
provider message or credential cannot reach the log through this path, even by mistake: a disallowed
field or value is dropped and counted in ``dropped``. Logging never raises into the request path.

Provider error text is reduced to a fixed category by ``error_category`` (pattern match; the text is
never stored). Rate-limit headers are kept only as integers.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import threading
import time

FIELDS = frozenset({
    # identity of the event and of the configured route (non-secret configuration)
    "seq", "probe", "provider", "operation", "model", "upstream", "upstream_slug", "zdr", "data_collection",
    "fallbacks", "require_parameters", "max_price_zero", "reasoning_off",
    # request lifecycle and sizes (numbers only)
    "input_token_estimate", "max_output_tokens", "input_tokens", "output_tokens", "latency_ms", "bytes",
    # outcomes
    "outcome", "reason", "status", "code", "category", "served_model_match", "upstream_match", "cost_zero",
    "attempts", "state", "contract", "evidence_digest",
    # limits: local budget and the provider's rate-limit headers / key information (numbers or booleans)
    "requests_used", "requests_max", "ratelimit_limit", "ratelimit_remaining", "ratelimit_reset_ms",
    "retry_after_s", "is_free_tier", "key_limit", "key_limit_remaining", "key_usage", "key_usage_daily",
})
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,95}$")
_KEYLIKE = re.compile(r"(?i)^(sk-|bearer|or-)|key")

# Ordered (category, patterns): the first category with any matching pattern wins. Text is lower-cased.
_CATEGORIES = (
    ("free_models_per_day", ("free-models-per-day",)),
    ("free_models_per_min", ("free-models-per-min",)),
    ("upstream_rate_limited", ("rate-limited upstream", "rate limited upstream", "temporarily rate-limited")),
    ("data_policy_training", ("data policy (free model training", "data policy (paid model training",
                              "model training")),
    ("data_policy_publication", ("model publication", "free model publication")),
    ("data_policy_zdr", ("zero data retention", "data policy (zdr")),
    ("data_policy", ("data policy",)),
    ("no_endpoints_parameters", ("support all the parameters", "requested parameters", "require_parameters")),
    ("no_endpoints_price", ("max_price", "maximum price")),
    ("no_allowed_providers", ("no allowed providers", "allowed providers")),
    ("no_endpoints", ("no endpoints found",)),
    ("model_not_found", ("not a valid model", "model not found", "is not a valid model id")),
    ("insufficient_credits", ("insufficient credits", "more credits", "requires more credits")),
    ("rate_limited", ("rate limit", "too many requests")),
    ("provider_error", ("provider returned error", "upstream error")),
)


def error_category(*texts) -> str:
    """Fixed category for provider error text; ``unknown`` if nothing matches. The text is not kept."""
    joined = " ".join(t for t in texts if isinstance(t, str)).lower()
    if not joined:
        return "none"
    for category, patterns in _CATEGORIES:
        if any(p in joined for p in patterns):
            return category
    return "unknown"


def _int(value) -> int | None:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if 0 <= number < 10**15 else None


def ratelimit_fields(headers) -> dict:
    """Integer rate-limit facts from response headers (absent headers are omitted)."""
    out = {}
    for field, name in (("ratelimit_limit", "x-ratelimit-limit"), ("ratelimit_remaining", "x-ratelimit-remaining"),
                        ("ratelimit_reset_ms", "x-ratelimit-reset"), ("retry_after_s", "retry-after")):
        value = _int(headers.get(name)) if headers is not None else None
        if value is not None:
            out[field] = value
    return out


def _safe(value) -> bool:
    if value is None or type(value) is bool or type(value) is int:
        return True
    if type(value) is float:
        return math.isfinite(value)
    return isinstance(value, str) and bool(_TOKEN.match(value)) and not _KEYLIKE.search(value)


class DiagnosticLog:
    """Append-only JSON-lines writer for one explicit diagnostic session."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._started = time.monotonic()

    def emit(self, event: str, **fields) -> None:
        try:
            if not _safe(event):
                return
            kept = {k: v for k, v in fields.items() if k in FIELDS and _safe(v)}
            line = {"at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    "t_ms": round((time.monotonic() - self._started) * 1000), "event": event, **kept}
            if len(kept) != len(fields):
                line["dropped"] = len(fields) - len(kept)
            text = json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n"
            with self._lock:
                fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                try:
                    os.write(fd, text.encode("utf-8"))
                finally:
                    os.close(fd)
        except Exception:   # noqa: BLE001 - diagnostics must never change provider behaviour
            pass


TMP = Path(__file__).resolve().parents[3] / "tmp"


def log_under_tmp(path, *, root: Path = TMP) -> DiagnosticLog:
    """A diagnostic log only inside the Git-ignored ``tmp/`` directory (never a tracked path)."""
    from ..contracts import SafeError
    target = Path(path)
    target = (target if target.is_absolute() else Path.cwd() / target).resolve()
    if target.parent != root.resolve() or not target.name.endswith(".jsonl") or target.is_symlink():
        raise SafeError("diagnostic_log_outside_tmp")
    return DiagnosticLog(target)


def emit(log, event: str, **fields) -> None:
    """``log.emit`` when logging was opted into; a no-op otherwise."""
    if log is not None:
        log.emit(event, **fields)
