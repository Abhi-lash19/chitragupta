"""Sarvam chat completions for Learn: one exact model, streamed, no tools, no retries.

Verified against Sarvam's documentation on 2026-11-01:

- Endpoint: ``POST https://api.sarvam.ai/v1/chat/completions``, OpenAI-compatible, ``stream: true`` sends
  server-sent events. Authentication uses the ``api-subscription-key`` header; the documented Bearer form is
  sent too, with the same key.
- Model: ``sarvam-105b`` (128K context). Per-call ``max_tokens`` limits by plan: Starter 4096, Pro 16384,
  Business 128000.
- ``reasoning_effort`` was documented as ``none``, ``low``, ``high`` and ``max``. Live (2026-11-03) this
  account rejected ``none`` with HTTP 400 ("Input should be 'low', 'medium' or 'high'"), and omitting it still
  reasons. Live (S0, 2026-11-04) JSON ``null`` is accepted and uses **0 reasoning tokens**: continuations and
  the structured JSON steps send ``null``; a refusal falls back to ``low``. Reasoning tokens are billed as
  output tokens and count toward ``max_tokens``. The finish reason ``length`` means ``max_tokens`` was
  reached.
- Structured output (S0 live): V1 with ``response_format: {"type": "json_schema", ...}`` and reasoning ``null``
  returned schema-conforming JSON about 6× cheaper than with reasoning (``complete``).
- Price: ₹15 per million input tokens and ₹60 per million output tokens. Cached input is ₹5, but it is
  charged here at the full input rate.
- Privacy: workspace retention is indefinite until an Owner sets it. "No retention" is supported for
  Model APIs (Settings → Workspace → Data retention). Learn refuses to send until the owner records in the
  key file that this is done. Sarvam's privacy policy (2026-07-29) may use content for training "unless you
  explicitly opt-out": the owner opted out (D-77 O7) and records it as ``SARVAM_TRAINING=opted_out``; without
  that line nothing is sent (plan S3).

Nothing here runs at import. The key is read from the existing Git-ignored ``.env.chitragupta-ai-local``
(only ``SARVAM_API_KEY``, ``SARVAM_DATA_RETENTION``, ``SARVAM_TRAINING`` and ``SARVAM_PLAN``), held in a ``Secret`` and never logged or returned.
Any non-2xx status or broken stream yields a fixed reason code, never provider text.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import stat
import threading
import time
from typing import Iterator

from ..contracts import SafeError
from ..learning.openrouter import AI_ENV, MAX_ENV_BYTES
from ..learning.providers import Secret

NAME = "sarvam"
BASE_URL = "https://api.sarvam.ai/v1"
MODEL = "sarvam-105b"
# Integer micro-rupees per token (₹15 and ₹60 per million tokens).
PRICE_IN_MICROS = 15
PRICE_OUT_MICROS = 60
# Documented per-call `max_tokens` limits by plan (reasoning tokens count toward them). The plan is not visible
# through the API, so the owner may state it as SARVAM_PLAN; without it the smallest (Starter) limit applies.
PLAN_LIMITS = {"starter": 4096, "pro": 16384, "business": 128000}
MAX_CALL_TOKENS = 16384           # never ask for more per call than this, whatever the plan allows
DEFAULT_PLAN = "starter"
# Normal explanations: light reasoning keeps answers considered while leaving most of each call's tokens for
# visible text. Continuations only extend text already written, so they spend nothing on reasoning.
REASONING_EFFORT = "low"
CONTINUATION_EFFORT = None            # JSON null: no reasoning (S0 live: 0 reasoning tokens)
EFFORTS = (None, "low", "medium", "high")
KEY, RETENTION, PLAN, TRAINING = "SARVAM_API_KEY", "SARVAM_DATA_RETENTION", "SARVAM_PLAN", "SARVAM_TRAINING"
# Other keys the shared local key file may hold. They are tolerated and never read into a Secret here.
OTHER_KEYS = frozenset({"OPENROUTER_API_KEY", "GROQ_API_KEY"})
# Runaway-stream guard. Sarvam sends one SSE line per token, reasoning included: measured live at ~380 bytes per
# token (largest line 537), so the bound scales with the call's max_tokens and never drops below 2 MB.
MAX_STREAM_BYTES = 2 * 1024 * 1024
STREAM_BYTES_PER_TOKEN = 1024
# Refused before any model execution, so nothing was charged. 429 is Sarvam's documented quota/rate refusal.
NOT_EXECUTED = {400: "provider_rejected", 401: "provider_auth_failed", 403: "provider_auth_failed",
                404: "provider_rejected", 413: "provider_rejected", 422: "provider_rejected",
                429: "provider_rate_limited"}
# A refusal is logged with fixed words only: its status, an error code of this shape and the parameter path Sarvam
# names (``body.messages.0.system.content``), never the message, the request id or any echoed input.
_SAFE_CODE = re.compile(r"[a-z_]{1,40}")
_FIELD = re.compile(r"\s*body\.([A-Za-z0-9_.]{1,80})\s*:")
_CATEGORIES = (("unicode", "invalid text encoding"), ("max_tokens", "output limit"), ("reasoning", "reasoning setting"),
               ("context", "context too long"), ("token", "token limit"), ("model", "model"), ("role", "message roles"))


def valid_text(text: str) -> str:
    """Text Sarvam can parse: halves of an emoji that arrived separately are joined, and any lone surrogate (an
    emoji cut in half) becomes U+FFFD. Sarvam refuses lone surrogates with HTTP 400 (confirmed live 2026-11-12)."""
    if not any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _valid_messages(messages: list[dict]) -> list[dict]:
    return [{**m, "content": valid_text(m["content"])} if isinstance(m.get("content"), str) else m for m in messages]


def _log_refusal(status: int, raw: bytes) -> None:
    detail = []
    try:
        error = json.loads(raw[:8192]).get("error")
    except (ValueError, AttributeError):
        error = None
    if isinstance(error, dict):
        code, message = error.get("code"), error.get("message")
        if isinstance(code, str) and _SAFE_CODE.fullmatch(code):
            detail.append(code)
        if isinstance(message, str):
            field = _FIELD.match(message)
            if field:
                detail.append("at " + field.group(1))
            lowered = message.lower()
            detail.extend(next(([label] for word, label in _CATEGORIES if word in lowered), []))
    code = NOT_EXECUTED.get(status)
    print(f"Sarvam refused a request: HTTP {status}{' ' + ', '.join(detail) if detail else ''}"
          f"{' (nothing charged)' if code and code != 'provider_rate_limited' else ''}.", flush=True)


def _values(path: Path) -> dict[str, str]:
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise SafeError("learn_key_missing") from None
    except OSError:
        raise SafeError("learn_key_file_invalid") from None
    if (not stat.S_ISREG(info.st_mode) or path.is_symlink() or info.st_size > MAX_ENV_BYTES
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise SafeError("learn_key_file_invalid")
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        raise SafeError("learn_key_file_invalid") from None
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or key not in OTHER_KEYS | {KEY, RETENTION, PLAN, TRAINING} or key in values:
            raise SafeError("learn_key_file_invalid")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key in (KEY, RETENTION, PLAN, TRAINING):
            values[key] = value
    return values


def call_limit(path: Path = AI_ENV) -> int:
    """Per-call output tokens for the owner's stated plan (Starter's 4096 when unstated)."""
    plan = _values(path).get(PLAN, DEFAULT_PLAN).strip().lower() or DEFAULT_PLAN
    if plan not in PLAN_LIMITS:
        raise SafeError("learn_key_file_invalid")
    return min(PLAN_LIMITS[plan], MAX_CALL_TOKENS)


def load_secret(path: Path = AI_ENV) -> Secret:
    """The Sarvam key, only after the owner has recorded zero retention and the training opt-out."""
    values = _values(path)
    key = values.pop(KEY, "")
    retention = values.pop(RETENTION, "")
    if not key:
        raise SafeError("learn_key_missing")
    if retention.lower() != "none":
        raise SafeError("learn_retention_unconfirmed")
    if values.pop(TRAINING, "").strip().lower() != "opted_out":
        raise SafeError("learn_training_unconfirmed")
    if not (key.isascii() and key.isprintable()):
        raise SafeError("learn_key_file_invalid")    # an HTTP header cannot carry it
    try:
        return Secret(key)
    except SafeError:
        raise SafeError("learn_key_file_invalid") from None


def setup_issue(path: Path = AI_ENV) -> str | None:
    try:
        load_secret(path)
        call_limit(path)
    except SafeError as error:
        return error.code
    return None


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int          # includes reasoning tokens (billed as output)
    reasoning_tokens: int | None


class ProviderFailure(Exception):
    """``executed`` is False when the request provably did not run (nothing charged), None when unknown."""

    def __init__(self, code: str, executed: bool | None):
        super().__init__(code)
        self.code, self.executed = code, executed


def cost_micros(input_tokens: int, output_tokens: int) -> int:
    return input_tokens * PRICE_IN_MICROS + output_tokens * PRICE_OUT_MICROS


def _usage(value) -> Usage | None:
    if not isinstance(value, dict):
        return None
    prompt, completion = value.get("prompt_tokens"), value.get("completion_tokens")
    if type(prompt) is not int or type(completion) is not int or not (0 <= prompt <= 10**7 and 0 <= completion <= 10**7):
        return None
    details = value.get("completion_tokens_details")
    reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else None
    return Usage(prompt, completion, reasoning if type(reasoning) is int and reasoning >= 0 else None)


class SarvamChat:
    """Streams one answer. Yields ``("delta", text)``, ``("usage", Usage)`` and ``("finish", reason)``."""
    name, model = NAME, MODEL

    def __init__(self, secret: Secret, *, transport=None, connect_seconds: float = 10.0, read_seconds: float = 60.0):
        import httpx
        if not isinstance(secret, Secret):
            raise SafeError("learn_key_missing")
        # Fixed endpoint; only the test-only integrated harness replaces the module constant with a loopback mock.
        self._secret, self._httpx, self.base_url = secret, httpx, BASE_URL
        self._client = httpx.Client(
            transport=transport or httpx.HTTPTransport(retries=0, trust_env=False),
            timeout=httpx.Timeout(read_seconds, connect=connect_seconds), follow_redirects=False, trust_env=False,
            headers={"Accept": "text/event-stream", "Accept-Encoding": "identity"})

    def close(self):
        self._client.close()

    def stream(self, messages: list[dict], *, max_tokens: int, cancel: threading.Event, deadline: float,
               reasoning_effort: str | None = REASONING_EFFORT) -> Iterator[tuple[str, object]]:
        httpx = self._httpx
        if reasoning_effort not in EFFORTS:      # the values this account accepts
            raise ProviderFailure("provider_rejected", False)
        body = {"model": MODEL, "messages": _valid_messages(messages), "stream": True, "max_tokens": max_tokens,
                "reasoning_effort": reasoning_effort}
        headers = {"Content-Type": "application/json", "api-subscription-key": self._secret.reveal(),
                   "Authorization": "Bearer " + self._secret.reveal()}
        try:
            request = self._client.build_request("POST", self.base_url.rstrip("/") + "/chat/completions",
                                                 headers=headers, content=json.dumps(body).encode())
            response = self._client.send(request, stream=True)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise ProviderFailure("provider_unreachable", False) from None
        except (UnicodeError, ValueError):
            raise ProviderFailure("provider_rejected", False) from None   # the request could not even be built
        except httpx.HTTPError:
            raise ProviderFailure("provider_connection_lost", None) from None
        try:
            if response.status_code != 200:
                code = NOT_EXECUTED.get(response.status_code)
                if 400 <= response.status_code < 500:
                    _log_refusal(response.status_code, _bounded(response))
                raise ProviderFailure(code or "provider_error", False if code else None)
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise ProviderFailure("provider_bad_response", None)
            received, limit = 0, max(MAX_STREAM_BYTES, max_tokens * STREAM_BYTES_PER_TOKEN)
            for line in response.iter_lines():
                received += len(line) + 1
                if received > limit:
                    raise ProviderFailure("provider_bad_response", None)
                if cancel.is_set():
                    yield "finish", "stopped"
                    return
                if time.monotonic() > deadline:
                    yield "finish", "timed_out"
                    return
                if not line.startswith("data:"):
                    continue            # SSE comments, event names and keep-alives
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    chunk = json.loads(data)
                except ValueError:
                    raise ProviderFailure("provider_bad_response", None) from None
                if not isinstance(chunk, dict) or "error" in chunk:
                    raise ProviderFailure("provider_error", None)
                for choice in chunk.get("choices") or ():
                    if not isinstance(choice, dict) or choice.get("index", 0) != 0:
                        continue
                    delta = choice.get("delta")
                    if isinstance(delta, dict) and isinstance(delta.get("content"), str) and delta["content"]:
                        yield "delta", delta["content"]
                    if isinstance(choice.get("finish_reason"), str):
                        yield "finish", choice["finish_reason"]
                # After the choices, so usage in the same chunk as the finish reason counts as final usage.
                usage = _usage(chunk.get("usage"))
                if usage is not None:
                    yield "usage", usage
        except httpx.HTTPError:
            raise ProviderFailure("provider_connection_lost", None) from None
        finally:
            response.close()


def _bounded(response, limit: int = 8192) -> bytes:
    """At most ``limit`` bytes of a streamed error body (a refusal body is small; never read an unbounded one)."""
    out = b""
    try:
        for chunk in response.iter_bytes():
            out += chunk
            if len(out) >= limit:
                break
    except Exception:  # noqa: BLE001 - only for the refusal log line; the refusal itself is already known
        pass
    return out[:limit]


@dataclass(frozen=True)
class Reply:
    text: str
    finish: str | None
    usage: Usage | None


def complete(chat: SarvamChat, messages: list[dict], *, max_tokens: int, deadline: float,
             schema: dict | None = None, name: str = "reply", reasoning_effort: str | None = None) -> Reply:
    """One non-streamed call, optionally constrained to a JSON schema (``strict``), reasoning off by default.
    Raises ``ProviderFailure`` like ``stream``; a 200 reply without usage is returned with ``usage=None`` (the
    caller then charges the full reservation)."""
    httpx = chat._httpx
    if reasoning_effort not in EFFORTS:
        raise ProviderFailure("provider_rejected", False)
    body = {"model": MODEL, "messages": _valid_messages(messages), "max_tokens": max_tokens,
            "reasoning_effort": reasoning_effort}
    if schema is not None:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}
    headers = {"Content-Type": "application/json", "Accept": "application/json",
               "api-subscription-key": chat._secret.reveal(), "Authorization": "Bearer " + chat._secret.reveal()}
    timeout = max(1.0, deadline - time.monotonic())
    try:
        response = chat._client.post(chat.base_url.rstrip("/") + "/chat/completions", headers=headers,
                                     content=json.dumps(body).encode(), timeout=httpx.Timeout(timeout, connect=10.0))
    except (httpx.ConnectError, httpx.ConnectTimeout):
        raise ProviderFailure("provider_unreachable", False) from None
    except (UnicodeError, ValueError):
        raise ProviderFailure("provider_rejected", False) from None
    except httpx.HTTPError:
        raise ProviderFailure("provider_connection_lost", None) from None
    if response.status_code != 200:
        code = NOT_EXECUTED.get(response.status_code)
        if 400 <= response.status_code < 500:
            _log_refusal(response.status_code, response.content[:8192])
        raise ProviderFailure(code or "provider_error", False if code else None)
    if len(response.content) > MAX_STREAM_BYTES:
        raise ProviderFailure("provider_bad_response", None)
    try:
        data = response.json()
        choice = data["choices"][0]
        text = choice["message"].get("content") or ""
        finish = choice.get("finish_reason")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise ProviderFailure("provider_bad_response", None) from None
    if not isinstance(text, str):
        raise ProviderFailure("provider_bad_response", None)
    return Reply(text, finish if isinstance(finish, str) else None, _usage(data.get("usage")))
