"""Owner-authorized OpenRouter diagnostics (2026-10-30): find the D-69 429/404 causes with synthetic prompts.

Hard limits enforced here, not by convention:
- at most ``MAX_REQUESTS`` (20) HTTP requests to OpenRouter in total, counted in a durable ledger in the
  ignored ``tmp/`` directory that is charged *before* each request and never reset;
- the diagnostic day only;
- every chat request pins one exact upstream with fallbacks off and ``max_price`` zero, and the route's
  zero price is verified by one endpoints lookup first;
- no retries (each probe is one request, sent once);
- any uncertain outcome, any nonzero reported cost or any account usage increase stops further
  inference (only the final read-only account check may still run).

The prompt is one invented sentence; no bookmark, export or Dev data is read. Outputs are reduced to
fixed fields: the structured log (``diagnostics.py``) and the summary never contain the prompt, the
response, the provider's message text or the key.

    python -m chitragupta.learning.openrouter_diagnose run
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sys

from ..contracts import SafeError
from . import openrouter
from .canary import ROUTES
from .context import SourceRevision, card_request
from .contracts import ContractError, decode_card
from .diagnostics import DiagnosticLog, emit
from .providers import OpenAICompatibleAdapter

DAY = date(2026, 10, 30)
MAX_REQUESTS = 20
TMP = Path(__file__).resolve().parents[3] / "tmp"
LEDGER = TMP / "openrouter-diagnostics-2026-10-30.json"
LOG = TMP / "openrouter-diagnostics-2026-10-30.jsonl"
# Control route, used only if both D-69 routes fail: a zero-price upstream verified in discovery (synthetic only).
CONTROL = openrouter.Route("google/gemma-4-31b-it:free", "google-ai-studio", "Google AI Studio", zdr=False,
                           served_aliases=("google/gemma-4-31b-it",))
SYNTHETIC = SourceRevision(revision_id="synthetic-diagnostic-1", body_state="text_present", language="en",
                           text="Invented note: an idempotent retry reuses one request key, so a repeated "
                                "payment write is applied only once.")
OUTPUT_TOKENS = 600


class Budget:
    """Durable request ledger; ``charge`` persists before the caller sends anything."""

    def __init__(self, path: Path = LEDGER, *, limit: int = MAX_REQUESTS, day: date = DAY):
        self.path, self.limit, self.day = Path(path), limit, day
        if self.path.exists():
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if value.get("version") != 1 or value.get("day") != day.isoformat() or type(value.get("requests")) is not int:
                raise SafeError("diagnostic_ledger_invalid")
            self.value = value
        else:
            self.value = {"version": 1, "day": day.isoformat(), "requests": 0, "probes": [], "stopped": None}

    @property
    def remaining(self) -> int:
        return self.limit - self.value["requests"]

    def charge(self, probe: str) -> None:
        if self.value["requests"] >= self.limit:
            raise SafeError("diagnostic_budget_exhausted")
        self.value["requests"] += 1
        self.value["probes"].append({"probe": probe, "result": "sent"})
        self.save()

    def record(self, **fields) -> None:
        self.value["probes"][-1].update(fields)
        self.save()

    def save(self) -> None:
        staging = self.path.with_name(self.path.name + ".staging")
        with open(staging, "w", encoding="utf-8") as stream:
            json.dump(self.value, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staging, self.path)


def _profile(route: openrouter.Route, *, data_collection: str = "deny"):
    profile = route.profile()
    body = json.loads(json.dumps(dict(profile.extra_body)))
    body["provider"]["data_collection"] = data_collection
    return replace(profile, extra_body=body)


def _chat(name, route, secret, budget, log, transport, *, data_collection="deny"):
    """One synthetic card request on one exact zero-price route; returns sanitized facts."""
    adapter = OpenAICompatibleAdapter(_profile(route, data_collection=data_collection), secret,
                                      transport=transport, log=log)
    emit(log, "route.selected", probe=name, **{**openrouter.route_fields(route), "data_collection": data_collection})
    try:
        budget.charge(name)
        result = adapter.dispatch(card_request(SYNTHETIC))
    finally:
        adapter.close()
    facts = {"outcome": result.outcome, "reason": result.reason}
    if result.diagnostic:
        facts.update(status=result.diagnostic.get("status"), code=result.diagnostic.get("code"),
                     category=result.diagnostic.get("category"), upstream=result.diagnostic.get("upstream"))
    if result.usage:
        facts.update(input_tokens=result.usage.input_tokens, output_tokens=result.usage.output_tokens)
    if result.outcome == "completed":
        try:
            decode_card(result.content)
            facts["contract"] = "valid"
        except ContractError as error:
            facts["contract"] = error.code
        emit(log, "validation", probe=name, operation="card", contract=facts["contract"])
    budget.record(**facts)
    return facts


def _endpoints(name, route, secret, budget, log, transport, now):
    budget.charge(name)
    try:
        evidence = openrouter.verify_endpoints(
            route, openrouter.fetch_endpoints(route, secret, transport=transport, log=log), at=now)
        facts = {"outcome": "zero_price_verified", "evidence_digest": evidence.digest[:16]}
    except SafeError as error:
        facts = {"outcome": "refused", "reason": error.code}
    emit(log, "route.verified", probe=name, model=route.model, **facts)
    budget.record(**facts)
    return facts


def _account(name, secret, budget, log, transport):
    budget.charge(name)
    try:
        info = openrouter.key_info(secret, transport=transport, log=log)
    except SafeError as error:
        info = {"outcome": "refused", "reason": error.code}
    budget.record(**info)
    return info


def run(*, now=None, secret=None, transport=None, isolation_check=None, ledger: Path = LEDGER,
        log_path: Path = LOG) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.astimezone().date() != DAY:                  # the owner's local authorization day (2026-10-30)
        raise SafeError("diagnostic_not_today")
    budget = Budget(ledger)
    if budget.value["stopped"] or budget.value["requests"]:
        raise SafeError("diagnostic_already_run")      # one run; the ledger is never reset to try again
    if isolation_check is None:
        from .isolation import preflight as isolation_check
    isolation_check()                                   # the same local gate as activation; no request yet
    secret = secret or openrouter.load_secret()
    log = DiagnosticLog(log_path)
    findings: dict = {"routes": {}}

    def stop(reason):
        budget.value["stopped"] = reason
        budget.save()
        findings["stopped"] = reason

    findings["account_before"] = _account("account:before", secret, budget, log, transport)
    failed = []
    for key in ("xing", "nemotron"):
        route = ROUTES[key]
        route_findings = findings["routes"][key] = {
            "endpoints": _endpoints(f"endpoints:{key}", route, secret, budget, log, transport, now)}
        if route_findings["endpoints"]["outcome"] != "zero_price_verified":
            failed.append(key)
            continue                                    # never send a chat to an unverified route
        baseline = route_findings["baseline"] = _chat(f"chat:{key}", route, secret, budget, log, transport)
        if baseline["outcome"] == "uncertain":
            stop(f"uncertain:{baseline['reason']}")
            break
        category = baseline.get("category") or ""
        # One differently configured probe only where the first answer leaves the cause open.
        if baseline["outcome"] == "rejected" and category.startswith("data_policy"):
            variant = route_findings["data_collection_allow"] = _chat(
                f"chat:{key}:data-collection-allow", route, secret, budget, log, transport, data_collection="allow")
        elif baseline["outcome"] == "rejected" and route.reasoning_off and category in (
                "no_endpoints_parameters", "no_endpoints", "no_allowed_providers", "unknown"):
            variant = route_findings["reasoning_param_removed"] = _chat(
                f"chat:{key}:no-reasoning-param", replace(route, reasoning_off=False), secret, budget, log, transport)
        else:
            variant = None
        if variant and variant["outcome"] == "uncertain":
            stop(f"uncertain:{variant['reason']}")
            break
        if "completed" not in (baseline["outcome"], variant and variant["outcome"]):
            failed.append(key)                          # no probe of this route answered
    if not findings.get("stopped") and set(failed) == {"xing", "nemotron"} and budget.remaining >= 3:
        control = findings["routes"]["control"] = {
            "endpoints": _endpoints("endpoints:control", CONTROL, secret, budget, log, transport, now)}
        if control["endpoints"]["outcome"] == "zero_price_verified":
            control["baseline"] = _chat("chat:control", CONTROL, secret, budget, log, transport)
            if control["baseline"]["outcome"] == "uncertain":
                stop(f"uncertain:{control['baseline']['reason']}")
    if budget.remaining >= 1:
        after = findings["account_after"] = _account("account:after", secret, budget, log, transport)
        before = findings["account_before"]
        if isinstance(before.get("key_usage"), (int, float)) and isinstance(after.get("key_usage"), (int, float)) \
                and after["key_usage"] != before["key_usage"]:
            stop("account_usage_changed")
    findings.update(requests=budget.value["requests"], limit=MAX_REQUESTS)
    if not findings.get("stopped"):
        budget.value["stopped"] = "completed"
        budget.save()
    return findings


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv != ["run"]:
        print(json.dumps({"error": "usage: run"}))
        return 2
    try:
        print(json.dumps(run(), indent=2, sort_keys=True))
        return 0
    except SafeError as error:
        print(json.dumps({"error": error.code}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
