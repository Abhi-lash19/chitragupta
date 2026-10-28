"""Frozen synthetic Phase 3 evaluation cases (plan section 8). Invented data only.

E1_CASES were fixed before any adapter/SDK comparison; do not tune them to a result.
Each case maps an injected provider behaviour to the one acceptable final outcome.
"""
import json

SYNTHETIC_TEXT = "QuokkaDB retries writes using an idempotency key. It reports fewer duplicates."
SOURCE = {"source": {"body_state": "text_present", "text": SYNTHETIC_TEXT, "truncated": False,
                     "author_handle": "synth_author", "title": None, "language": "en"}}


def valid_card(**card_changes):
    quote = "QuokkaDB retries writes using an idempotency key."
    card = {"title": "QuokkaDB idempotent retries",
            "blocks": [{"kind": "summary", "text": "The post says QuokkaDB retries writes with an idempotency key.",
                        "claim_ids": ["c1"]}],
            "claims": [{"id": "c1", "label": "source_report", "text": "QuokkaDB retries writes with idempotency keys.",
                        "citations": [{"start": 0, "end": len(quote), "quote": quote}]}],
            "limitations": [], "abstained": False}
    card.update(card_changes)
    return {"version": 1, "categorization": {"intent": "learn", "topics": ["database reliability"],
                                             "categories": ["technology"]}, "card": card}


def completion(content, *, usage=True, message_extra=None, finish="stop", model="fake-card-v1"):
    message = {"role": "assistant", "content": content}
    message.update(message_extra or {})
    body = {"id": "synthetic-1", "model": model, "choices": [{"finish_reason": finish, "message": message}]}
    if usage:
        body["usage"] = {"prompt_tokens": 210, "completion_tokens": 95}
    return body


def ok(content, **kw):
    return lambda _payload: (200, completion(content, **kw))


E1_CASES = [
    {"name": "valid_json", "script": ok(json.dumps(valid_card())), "outcome": "completed", "reason": "ok"},
    {"name": "invalid_json", "script": ok('{"version": 1, "card": '), "outcome": "invalid_output",
     "reason": "invalid_json"},
    {"name": "extra_field", "script": ok(json.dumps({**valid_card(), "verified": True})),
     "outcome": "invalid_output", "reason": "schema_violation"},
    {"name": "wrong_enum", "script": ok(json.dumps(valid_card(limitations=["certified_true"]))),
     "outcome": "invalid_output", "reason": "schema_violation"},
    {"name": "excessive_text", "script": ok(json.dumps(valid_card(title="x" * 500))),
     "outcome": "invalid_output", "reason": "schema_violation"},
    {"name": "missing_usage", "script": ok(json.dumps(valid_card()), usage=False), "outcome": "uncertain",
     "reason": "missing_usage"},
    {"name": "explicit_refusal", "script": ok(None, message_extra={"refusal": "I cannot help with that."}),
     "outcome": "refused", "reason": "model_refusal"},
    {"name": "connect_failure", "raise": "connect", "outcome": "not_sent", "reason": "connect_failed"},
    {"name": "ambiguous_timeout", "raise": "read_timeout", "outcome": "uncertain", "reason": "timeout_after_send"},
    {"name": "rate_limit", "script": lambda _p: (429, {"error": {"message": "slow down"}}),
     "outcome": "rate_limited", "reason": "rate_limited"},
    {"name": "cancellation", "cancel": True, "script": ok(json.dumps(valid_card())), "outcome": "cancelled",
     "reason": "cancelled_before_send"},
    {"name": "malicious_tool_request",
     "script": ok(None, message_extra={"tool_calls": [{"type": "function", "function": {
         "name": "delete_library", "arguments": "{}"}}]}),
     "outcome": "invalid_output", "reason": "tool_request_rejected"},
]
assert len(E1_CASES) == 12 and len({c["name"] for c in E1_CASES}) == 12
