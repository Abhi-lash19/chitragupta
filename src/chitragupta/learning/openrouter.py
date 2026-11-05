"""OpenRouter zero-price route: local key, exact pin, endpoint verification, activation (plan 10.4–10.5).

Nothing here runs at import or chooses a model. OpenRouter becomes usable only when
``PINNED_ROUTE`` names one exact model and upstream (a reviewed code change made after
owner consent and verification), the Git-ignored ``.env.chitragupta-ai-local`` holds
``OPENROUTER_API_KEY``, the AppContainer boundary launches on this host, and one fresh
endpoints lookup proves that exact upstream still serves the model at zero price with
the parameters we require. Every request also pins the upstream with fallbacks off,
``max_price`` zero, ``data_collection: deny`` and ZDR, so OpenRouter refuses rather than
reroutes or bills. Groq and Sarvam remain disabled; their keys are never read into a Secret.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import stat
import time
from urllib.parse import quote

from ..config_paths import AI_ENV_VARIABLE, REPO_ROOT, configured
from ..contracts import SafeError
from .providers import OpenAICompatibleAdapter, ProviderProfile, Secret

BASE_URL = "https://openrouter.ai/api/v1"
AI_ENV = configured(AI_ENV_VARIABLE, REPO_ROOT / ".env.chitragupta-ai-local")
KEY = "OPENROUTER_API_KEY"
# Tolerated in the shared file, never read here (Sarvam's key and retention confirmation belong to Learn).
DISABLED_KEYS = frozenset({"GROQ_API_KEY", "SARVAM_API_KEY", "SARVAM_DATA_RETENTION", "SARVAM_PLAN", "SARVAM_TRAINING"})
MAX_ENV_BYTES = 4096
MAX_CATALOG_BYTES = 512 * 1024
EVIDENCE_HOURS = 24
REQUIRED_PARAMETERS = frozenset({"max_tokens", "temperature", "response_format"})
# Live measurements change every minute; they are not part of the pinned price/route snapshot.
VOLATILE = re.compile(r"^(uptime|latency|throughput|perf)_")
_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}/[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,63}$")


def load_secret(path: Path = AI_ENV) -> Secret:
    """Read only ``OPENROUTER_API_KEY`` from the local key file. Values are never printed or logged."""
    values: dict[str, str] = {}
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or path.is_symlink()
                or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                or info.st_size > MAX_ENV_BYTES):
            raise SafeError("invalid_provider_credentials")
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, sep, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if not sep or key not in DISABLED_KEYS | {KEY} or key in values:
                raise SafeError("invalid_provider_credentials")
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key] = value
    except (OSError, UnicodeError):
        raise SafeError("provider_credentials_unavailable") from None
    value = values.pop(KEY, "")
    values.clear()
    if not value:
        raise SafeError("provider_credentials_unavailable")
    return Secret(value)


@dataclass(frozen=True)
class Route:
    """One exact OpenRouter model on one exact upstream. Any change is a new work identity."""
    model: str                      # exact model ID including variant, e.g. "vendor/name:free"
    upstream_slug: str              # provider.only/order slug (endpoint "tag")
    upstream_name: str              # endpoint "provider_name", also reported in openrouter_metadata
    served_model: str | None = None  # response "model" when it differs from the request (verified at canary)
    zdr: bool = True
    max_output_tokens: int = 1500
    min_context_tokens: int = 16000
    served_aliases: tuple[str, ...] = ()   # the same model's catalog canonical slug, with/without variant
    reasoning_off: bool = False            # ask the upstream not to spend output tokens on reasoning

    def __post_init__(self):
        names = (self.model, *self.served_aliases) if isinstance(self.served_aliases, tuple) else ("",)
        if (any(not isinstance(n, str) or not _MODEL.match(n) or n.lower().startswith("openrouter/") for n in names)
                or (self.served_model is not None and self.served_aliases)
                or not _SLUG.match(self.upstream_slug) or not self.upstream_name
                or len(self.upstream_name) > 64 or type(self.zdr) is not bool or type(self.reasoning_off) is not bool
                or not 1 <= self.max_output_tokens <= 8000 or not 1 <= self.min_context_tokens <= 1_000_000):
            raise SafeError("invalid_configuration")   # no router/auto/free-router aliases, no guessing

    def preferences(self) -> dict:
        return {"order": [self.upstream_slug], "only": [self.upstream_slug], "allow_fallbacks": False,
                "require_parameters": True, "data_collection": "deny", "zdr": self.zdr,
                "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}}

    def profile(self) -> ProviderProfile:
        extra = {"provider": self.preferences()}
        if self.reasoning_off:
            extra["reasoning"] = {"enabled": False}
        return ProviderProfile(provider="openrouter", base_url=BASE_URL, model=self.model,
                               served_model=self.served_model or self.model, served_aliases=self.served_aliases,
                               max_output_tokens=self.max_output_tokens, expected_upstream=self.upstream_name,
                               extra_body=extra)


# No route is pinned: verification and owner consent come first (docs/phase3-provider-checkpoint.md).
PINNED_ROUTE: Route | None = None


@dataclass(frozen=True)
class RouteEvidence:
    model: str
    upstream: str
    digest: str          # SHA-256 of the matched endpoint's price/route snapshot
    checked_at: datetime
    valid_until: datetime


def _zero(value) -> bool:
    try:
        return isinstance(value, str) and Decimal(value) == 0
    except InvalidOperation:
        return False


def _free(endpoint: dict) -> bool:
    pricing = endpoint.get("pricing")
    return (isinstance(pricing, dict) and {"prompt", "completion"} <= set(pricing)
            and pricing.get("overrides") in (None, [])
            and all(_zero(v) for k, v in pricing.items() if k not in ("discount", "overrides")))


def zero_price_upstreams(payload) -> list[tuple[str, str]]:
    """Discovery only: (tag, provider_name) of each zero-price endpoint with the required parameters.

    A listed upstream is a pin candidate for owner review, never a route chosen automatically.
    """
    data = payload.get("data") if isinstance(payload, dict) else None
    endpoints = data.get("endpoints") if isinstance(data, dict) else None
    if not isinstance(endpoints, list):
        raise SafeError("route_evidence_invalid")
    return sorted((e["tag"], e["provider_name"]) for e in endpoints
                  if isinstance(e, dict) and isinstance(e.get("tag"), str) and isinstance(e.get("provider_name"), str)
                  and _free(e) and isinstance(e.get("supported_parameters"), list)
                  and REQUIRED_PARAMETERS <= set(e["supported_parameters"]))


def verify_endpoints(route: Route, payload, *, at: datetime) -> RouteEvidence:
    """Accept only the pinned model served by exactly one pinned upstream at zero price."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not isinstance(data.get("endpoints"), list):
        raise SafeError("route_evidence_invalid")
    if data.get("id") != route.model:
        raise SafeError("route_model_mismatch")
    matches = [e for e in data["endpoints"]
               if isinstance(e, dict) and e.get("tag") == route.upstream_slug
               and e.get("provider_name") == route.upstream_name]
    if len(matches) != 1:
        raise SafeError("route_upstream_unavailable")
    endpoint = matches[0]
    if not _free(endpoint):
        raise SafeError("route_not_zero_price")   # free credits on a priced model do not qualify
    parameters = endpoint.get("supported_parameters")
    context = endpoint.get("context_length")
    completion = endpoint.get("max_completion_tokens")
    required = REQUIRED_PARAMETERS | ({"reasoning"} if route.reasoning_off else set())
    if (endpoint.get("status", 0) != 0 or not isinstance(parameters, list)
            or not required <= set(parameters)
            or type(context) is not int or context < route.min_context_tokens
            or (completion is not None and (type(completion) is not int or completion < route.max_output_tokens))):
        raise SafeError("route_capability_mismatch")
    snapshot = {k: v for k, v in endpoint.items() if not VOLATILE.match(k)}
    digest = hashlib.sha256(json.dumps({"model": route.model, "endpoint": snapshot},
                                       sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return RouteEvidence(route.model, route.upstream_name, digest, at, at + timedelta(hours=EVIDENCE_HOURS))


def fetch_endpoints(route: Route, secret: Secret, *, transport=None, log=None) -> dict:
    """Exactly one GET of the model's endpoint list: no retries, redirects, proxies or compression."""
    import httpx
    from .diagnostics import emit, ratelimit_fields
    author, slug = route.model.split("/", 1)
    url = f"{BASE_URL}/models/{quote(author, safe='')}/{quote(slug, safe=':')}/endpoints"
    headers = {"Accept": "application/json", "Accept-Encoding": "identity",
               "Authorization": "Bearer " + secret.reveal()}
    started, status, size = time.monotonic(), None, 0
    try:
        with httpx.Client(transport=transport or httpx.HTTPTransport(retries=0, trust_env=False),
                          timeout=httpx.Timeout(15.0, connect=10.0), follow_redirects=False,
                          trust_env=False) as client:
            with client.stream("GET", url, headers=headers) as response:
                status = response.status_code
                emit(log, "catalog.response", model=route.model, status=status, **ratelimit_fields(response.headers))
                encoding = response.headers.get("content-encoding", "identity").strip().lower()
                if response.status_code != 200 or encoding not in ("identity", ""):
                    raise SafeError("route_lookup_failed")
                raw = []
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_CATALOG_BYTES:
                        raise SafeError("route_lookup_failed")
                    raw.append(chunk)
        from .contracts import strict_json
        return strict_json(b"".join(raw).decode("utf-8"))
    except (httpx.HTTPError, UnicodeDecodeError, ValueError):
        raise SafeError("route_lookup_failed") from None
    finally:
        emit(log, "catalog.end", model=route.model, status=status, bytes=size,
             latency_ms=round((time.monotonic() - started) * 1000))


def key_info(secret: Secret, *, transport=None, log=None) -> dict:
    """One ``GET /api/v1/key``: the account's limit facts as numbers/booleans only (never the key label)."""
    import httpx
    from .contracts import strict_json
    from .diagnostics import emit, ratelimit_fields
    headers = {"Accept": "application/json", "Accept-Encoding": "identity",
               "Authorization": "Bearer " + secret.reveal()}
    started, status = time.monotonic(), None
    try:
        with httpx.Client(transport=transport or httpx.HTTPTransport(retries=0, trust_env=False),
                          timeout=httpx.Timeout(15.0, connect=10.0), follow_redirects=False,
                          trust_env=False) as client:
            response = client.get(f"{BASE_URL}/key", headers=headers)
            status = response.status_code
            limits = ratelimit_fields(response.headers)
            if status != 200 or len(response.content) > 65536:
                raise SafeError("key_info_failed")
            data = strict_json(response.content.decode("utf-8")).get("data")
    except (httpx.HTTPError, UnicodeDecodeError, ValueError, AttributeError):
        raise SafeError("key_info_failed") from None
    finally:
        emit(log, "account.end", status=status, latency_ms=round((time.monotonic() - started) * 1000))
    if not isinstance(data, dict):
        raise SafeError("key_info_failed")

    def number(name):
        value = data.get(name)
        return value if type(value) in (int, float) and value == value else None
    info = {"is_free_tier": data.get("is_free_tier") if type(data.get("is_free_tier")) is bool else None,
            "key_limit": number("limit"), "key_limit_remaining": number("limit_remaining"),
            "key_usage": number("usage"), "key_usage_daily": number("usage_daily"), **limits}
    emit(log, "account.limits", **info)
    return info


def route_fields(route: Route) -> dict:
    """The non-secret routing configuration of a pin, as diagnostic fields."""
    prefs = route.preferences()
    return {"model": route.model, "upstream": route.upstream_name, "upstream_slug": route.upstream_slug,
            "zdr": route.zdr, "data_collection": prefs["data_collection"], "fallbacks": prefs["allow_fallbacks"],
            "require_parameters": prefs["require_parameters"],
            "max_price_zero": all(v == 0 for v in prefs["max_price"].values()), "reasoning_off": route.reasoning_off}


def activate(route: Route | None = None, *, at: datetime, secret: Secret | None = None, transport=None,
             isolation_check=None, log=None) -> tuple[OpenAICompatibleAdapter, RouteEvidence]:
    """Local gates first (pin, isolation, key); the one catalog request only after all of them pass."""
    from .diagnostics import emit
    route = route or PINNED_ROUTE
    if route is None:
        raise SafeError("provider_not_verified")
    emit(log, "route.selected", **route_fields(route))
    if isolation_check is None:
        from .isolation import preflight as isolation_check
    isolation_check()
    secret = secret or load_secret()
    try:
        evidence = verify_endpoints(route, fetch_endpoints(route, secret, transport=transport, log=log), at=at)
    except SafeError as error:
        emit(log, "route.verified", model=route.model, outcome="refused", reason=error.code)
        raise
    emit(log, "route.verified", model=route.model, outcome="ok", evidence_digest=evidence.digest[:16])
    return OpenAICompatibleAdapter(route.profile(), secret, transport=transport, log=log), evidence
