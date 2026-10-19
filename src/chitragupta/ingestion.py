"""Bounded XUtil v1 parsing and loss-aware normalization; never performs I/O beyond input reads."""
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .contracts import ImportEnvelope, Limits, NORMALIZER_VERSION, NormalizedItemV1, SafeError, SourceRecord, canonical

STRING_FIELDS = frozenset(("id", "url", "author", "authorName", "authorAvatar", "createdAt", "text",
    "source", "authorId", "lang", "conversationId", "inReplyToId", "inReplyToUser", "quotedUrl", "retweetedUrl"))
METRICS = ("replies", "retweets", "likes", "bookmarks", "views", "quotes")
BOOL_FIELDS = frozenset(("isRetweet", "isReply", "promoted", "enriched", "isQuote", "offscreen"))
ARRAY_FIELDS = frozenset(("media", "mediaTypes", "hashtags", "mentions", "links"))
KNOWN_FIELDS = STRING_FIELDS | BOOL_FIELDS | ARRAY_FIELDS | set(METRICS)
EXTENDED_FIELDS = frozenset(("authorId", "lang", "quotes", "isQuote", "conversationId",
    "mediaTypes", "hashtags", "mentions", "links"))
X_HOSTS = frozenset(("x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"))
STATUS_PATH = re.compile(r"/(?:[A-Za-z0-9_]+/|i/web/)?status/([0-9]+)(?:/(?:photo|video)/[0-9]+)?/?\Z")
INLINE_URL = re.compile(r"https?://[^\s<>]+")


def local_path(value: str | Path) -> Path:
    text = str(value)
    if not text or "://" in text or text.startswith("file:") or "\x00" in text:
        raise SafeError("local_path_required")
    return Path(text)


def timestamp(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            return None
        return result.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError):
        return None


def safe_url(value: object) -> str | None:
    if not isinstance(value, str) or not value or "\\" in value:
        return None
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
        return None
    try:
        parsed = urlsplit(value)
        if (parsed.scheme.lower() not in ("http", "https") or not parsed.hostname
                or parsed.username is not None or parsed.password is not None):
            return None
        _ = parsed.port
        return value
    except ValueError:
        return None


def _check_depth(text: str, limit: int) -> None:
    """Lexical bound before json.loads; quoted brackets and escapes are ignored."""
    depth, quoted, escaped = 0, False, False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > limit:
                raise SafeError("input_too_deep")
        elif char in "]}":
            depth -= 1


def _unique_object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise SafeError("duplicate_json_key")
        result[key] = value
    return result


def _nonfinite(_value: str):
    raise SafeError("nonfinite_number")


def read_export(path: str | Path, *, limits: Limits = Limits()) -> ImportEnvelope:
    try:
        source = local_path(path)
        if not source.is_file():
            raise SafeError("input_not_regular")
        with source.open("rb") as stream:
            raw = stream.read(limits.max_bytes + 1)
    except OSError:
        raise SafeError("input_unreadable") from None
    return parse_export_bytes(raw, limits=limits)


def parse_export_bytes(raw: bytes, *, limits: Limits = Limits()) -> ImportEnvelope:
    """The same bounded parser for file imports and in-memory HTTP uploads."""
    if not isinstance(raw, bytes):
        raise SafeError("invalid_json")
    if len(raw) > limits.max_bytes:
        raise SafeError("input_too_large")
    try:
        text = raw.decode("utf-8-sig")
        _check_depth(text, limits.max_depth)
        payload = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_nonfinite, parse_float=Decimal)
        # Reject escaped lone surrogates as well as invalid UTF-8, without exposing excerpts.
        canonical(payload).encode("utf-8")
    except (UnicodeError, ValueError, RecursionError, OverflowError):
        raise SafeError("invalid_json") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("tweets"), list):
        raise SafeError("invalid_envelope")
    rows = payload["tweets"]
    if len(rows) > limits.max_records:
        raise SafeError("too_many_records")
    if type(payload.get("count")) is not int or payload["count"] < 0 or payload["count"] != len(rows):
        raise SafeError("count_mismatch")
    if any(not isinstance(row, dict) for row in rows):
        raise SafeError("invalid_record_container")
    for key in ("owner", "folder"):
        if payload.get(key) is not None and not isinstance(payload[key], str):
            raise SafeError("invalid_envelope_type")
    exported = timestamp(payload.get("generatedAt"))
    if "generatedAt" in payload and exported is None:
        raise SafeError("invalid_export_timestamp")
    return ImportEnvelope(
        metadata={k: v for k, v in payload.items() if k != "tweets"},
        records=tuple(normalize(row, i, limits) for i, row in enumerate(rows)),
        file_digest=hashlib.sha256(raw).hexdigest(), exported_at=exported,
    )


def _field_state(row: dict, key: str) -> str:
    if key not in row:
        return "missing"
    if row[key] is None:
        return "null"
    if row[key] == "" or row[key] == []:
        return "empty"
    return "value"


def normalize(row: dict, ordinal: int, limits: Limits = Limits()) -> SourceRecord:
    issues = set()
    for key, value in row.items():
        if key not in KNOWN_FIELDS:
            issues.add("unknown_field")
        elif value is not None:
            expected = str if key in STRING_FIELDS else bool if key in BOOL_FIELDS else list if key in ARRAY_FIELDS else int
            if type(value) is not expected:
                issues.add("wrong_field_type")
            elif key in ARRAY_FIELDS:
                if len(value) > limits.max_array_items:
                    issues.add("array_too_large")
                elif any(type(element) is not str for element in value):
                    issues.add("wrong_array_element_type")
    external_id = row.get("id")
    if not isinstance(external_id, str) or not re.fullmatch(r"[0-9]+", external_id):
        issues.add("invalid_identity")
    if issues & {"wrong_field_type", "wrong_array_element_type", "invalid_identity", "array_too_large"}:
        return SourceRecord(ordinal, row, None, tuple(sorted(issues)))
    body = row.get("text") or ""
    if len(body.encode("utf-8")) > limits.max_body_bytes:
        return SourceRecord(ordinal, row, None, ("body_too_large",))
    original_url = safe_url(row.get("url"))
    parsed = urlsplit(original_url) if original_url else None
    match = STATUS_PATH.fullmatch(parsed.path) if parsed and parsed.hostname.lower() in X_HOSTS else None
    if match and match.group(1) != external_id:
        return SourceRecord(ordinal, row, None, ("identity_url_conflict",))
    if not match:
        issues.add("derived_source_url")
    source_url = f"https://x.com/i/web/status/{external_id}"
    if not EXTENDED_FIELDS.issubset(row):
        issues.add("missing_extended_metadata")
    if not body.strip():
        issues.add("missing_body")
    published = timestamp(row.get("createdAt"))
    if published is None:
        issues.add("invalid_timestamp")
    metrics = {}
    for key in METRICS:
        value = row.get(key)
        if value is not None and value < 0:
            issues.add("negative_metric")
            value = None
        metrics[key] = value
    author = {key: row.get(key) for key in ("author", "authorName", "authorAvatar", "authorId")}
    if author["authorAvatar"] is not None and not safe_url(author["authorAvatar"]):
        author["authorAvatar"] = None
        issues.add("unsafe_url")
    if author["authorId"] is not None and not re.fullmatch(r"[0-9]+", author["authorId"]):
        author["authorId"] = None
        issues.add("invalid_optional_identity")
    relationships = {key: row.get(key) for key in ("isReply", "isQuote", "isRetweet", "conversationId",
                                                     "inReplyToId", "inReplyToUser", "quotedUrl", "retweetedUrl")}
    for key in ("conversationId", "inReplyToId"):
        if relationships[key] is not None and not re.fullmatch(r"[0-9]+", relationships[key]):
            relationships[key] = None
            issues.add("invalid_optional_identity")
    for key in ("quotedUrl", "retweetedUrl"):
        if relationships[key] is not None and not safe_url(relationships[key]):
            relationships[key] = None
            issues.add("unsafe_url")
    # A target identifier/URL supplies a pointer, never its body or thread context.
    if row.get("isReply") or row.get("inReplyToId") or row.get("inReplyToUser"):
        issues.add("missing_relationship_context")
        issues.add("missing_reply_context")
    if row.get("isQuote") or row.get("quotedUrl"):
        issues.add("missing_relationship_context")
        issues.add("missing_quote_context")
    links, seen = [], set()
    candidates = [(u, "structured") for u in row.get("links") or []]
    for candidate in INLINE_URL.findall(body):
        trimmed = candidate.rstrip(".,;:!?")
        while trimmed.endswith(")") and trimmed.count(")") > trimmed.count("("):
            trimmed = trimmed[:-1]
        if trimmed != candidate:
            issues.add("ambiguous_inline_url")
        candidates.append((trimmed, "text_extracted"))
    candidates.extend((u, "relationship") for key in ("quotedUrl", "retweetedUrl")
                      if (u := relationships[key]))
    for url, origin in candidates:
        if not safe_url(url):
            issues.add("unsafe_url")
            continue
        parts = urlsplit(url)
        # Conservative key: normalize only scheme; preserve path/query/fragment and authority.
        key = urlunsplit((parts.scheme.lower(), parts.netloc, parts.path, parts.query, parts.fragment))
        if key not in seen:
            links.append({"url": url, "comparison_key": key, "origin": origin})
            seen.add(key)
    media = []
    urls, kinds = row.get("media") or [], row.get("mediaTypes")
    aligned = isinstance(kinds, list) and len(urls) == len(kinds)
    if kinds is not None and not aligned:
        issues.add("media_type_mismatch")
    for i, url in enumerate(urls):
        if safe_url(url):
            media.append({"url": url, "kind": kinds[i] if aligned else None})
        else:
            issues.add("unsafe_url")
    quality = {"body_state": "text_present" if body.strip() else "metadata_only",
               "extended_fields_present": len(EXTENDED_FIELDS & row.keys()),
               "enriched_reported": row.get("enriched"),
               "possible_truncation": body.rstrip().endswith(("…", "...")),
               "field_states": {key: _field_state(row, key) for key in sorted(KNOWN_FIELDS)},
               "issues": sorted(issues), "normalizer_version": NORMALIZER_VERSION}
    content = {"canonical_url": source_url, "original_text": body, "author": author,
               "published_at": published, "language": row.get("lang"), "relationships": relationships,
               "links": links, "media": media,
               "hashtags": row.get("hashtags") or [], "mentions": row.get("mentions") or []}
    item = NormalizedItemV1("x", external_id, source_url, body, content, metrics, quality)
    return SourceRecord(ordinal, row, item, tuple(sorted(issues)))
