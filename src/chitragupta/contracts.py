"""Versioned, source-independent ingestion boundaries and safe diagnostics."""
from dataclasses import asdict, dataclass, field
from decimal import Decimal
import hashlib
import json
import math
import re

ADAPTER = "xutil_json"
ADAPTER_VERSION = "1"
NORMALIZER_VERSION = "2"
SCHEMA_VERSION = "1"

# Batches never carry transaction control: BEGIN/COMMIT/ROLLBACK stay
# explicit requests so commit uncertainty keeps its one well-defined boundary.
TRANSACTION_CONTROL = frozenset({"BEGIN", "COMMIT", "END", "ROLLBACK", "SAVEPOINT", "RELEASE"})
# Only SELECT may be batched outside a transaction; a PRAGMA can write.
READ_COMMANDS = frozenset({"SELECT"})
_LEADING_COMMENT = re.compile(r"\s*(?:--[^\n]*(?:\n|\Z)|/\*.*?\*/)", re.S)
_KEYWORD = re.compile(r"\s*([A-Za-z]+)")


class SafeError(Exception):
    """Only fixed application codes may cross the CLI boundary."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def sql_command(statement: str) -> str:
    """Upper-case first keyword of one statement, skipping leading comments.

    Only letters count, so ``COMMIT--x`` or ``BEGIN/**/`` still read as the
    keyword SQLite executes.
    """
    position = 0
    while (match := _LEADING_COMMENT.match(statement, position)) is not None and match.end() > position:
        position = match.end()
    keyword = _KEYWORD.match(statement, position)
    return keyword.group(1).upper() if keyword else ""


@dataclass(frozen=True)
class Limits:
    max_bytes: int = 10 * 1024 * 1024
    max_records: int = 20_000
    max_depth: int = 32
    max_array_items: int = 1_000
    max_body_bytes: int = 256 * 1024

    def __post_init__(self):
        if any(type(value) is not int or value < 0 for value in asdict(self).values()):
            raise SafeError("invalid_limits")


def canonical(value: object) -> str:
    # Retain unknown JSON numbers exactly, without lossy binary-float conversion.
    if isinstance(value, Decimal):
        if not value.is_finite() or not math.isfinite(float(value)):
            raise ValueError("nonfinite_number")
        return str(value)
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(key, ensure_ascii=False) + ":" + canonical(value[key])
                              for key in sorted(value)) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(canonical(part) for part in value) + "]"
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def evidence_content(content: dict) -> dict:
    """Capture provenance is preserved, but is not a change to source evidence."""
    return {**content, "links": [{k: v for k, v in link.items() if k != "origin"}
                                 for link in content["links"]]}


@dataclass(frozen=True)
class NormalizedItemV1:
    namespace: str
    external_id: str
    canonical_url: str
    original_text: str
    content: dict
    metrics: dict
    quality: dict
    schema_version: str = SCHEMA_VERSION

    @property
    def content_digest(self) -> str:
        return digest({"version": self.schema_version, "namespace": self.namespace,
                       "external_id": self.external_id, "content": evidence_content(self.content)})

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict) -> "NormalizedItemV1":
        return cls(**value)


@dataclass(frozen=True)
class SourceRecord:
    ordinal: int
    raw: dict
    item: NormalizedItemV1 | None
    issues: tuple[str, ...]


@dataclass(frozen=True)
class CurrentObservation:
    record_id: str
    run_id: str
    ordinal: int
    item: NormalizedItemV1


@dataclass(frozen=True)
class ImportEnvelope:
    metadata: dict
    records: tuple[SourceRecord, ...]
    file_digest: str
    exported_at: str | None
    adapter: str = ADAPTER
    adapter_version: str = ADAPTER_VERSION
    normalizer_version: str = NORMALIZER_VERSION


@dataclass
class ImportSummary:
    status: str
    total: int
    outcomes: dict = field(default_factory=lambda: dict.fromkeys(
        ("accepted", "partial", "quarantined", "duplicate", "conflict"), 0))
    effects: dict = field(default_factory=lambda: dict.fromkeys(
        ("inserted", "promoted", "unchanged", "duplicate", "conflict", "quarantined"), 0))
    quality: dict = field(default_factory=lambda: dict.fromkeys(
        ("text_bearing", "metadata_only", "enriched", "not_enriched", "enrichment_unknown"), 0))
    issues: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)
