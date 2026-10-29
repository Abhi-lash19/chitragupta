"""Strict, versioned provider boundary contracts (plan M0, section 2.2).

Model output is untrusted data: every object forbids unknown keys, every string
and list is bounded, labels are closed enums and nothing a model returns can
claim verification. Citations carry code-point spans plus the exact quoted text;
the trusted application resolves them against the one input revision (see
``cards.py``), so a model never names owners, revisions or digests itself.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

CONTRACT_VERSION = 1
Intent = Literal["learn", "research", "try", "opportunity", "reference"]
CategoryId = Literal["technology", "science", "business_economics", "politics_policy", "career_learning", "other"]
ClaimLabel = Literal["source_report", "inference", "recommendation", "unknown"]
Limitation = Literal["metadata_only", "truncated_source", "ambiguous_source", "non_english", "insufficient_context"]
Text = lambda limit: Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=limit)]
Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
ClaimId = Annotated[str, StringConstraints(pattern=r"^c[1-4]$")]

SUMMARY_LIMIT = 600
EXPLANATION_LIMIT = 1000


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Citation(Strict):
    start: int = Field(ge=0, le=1_000_000)
    end: int = Field(ge=1, le=1_000_000)
    quote: Text(300)

    @model_validator(mode="after")
    def _ordered(self):
        if self.end <= self.start or self.end - self.start != len(self.quote):
            raise ValueError("citation span does not match quote length")
        return self


class Claim(Strict):
    id: ClaimId
    label: ClaimLabel
    text: Text(300)
    citations: list[Citation] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def _source_reports_cite(self):
        if self.label == "source_report" and not self.citations:
            raise ValueError("source_report claims need a citation")
        return self


class Block(Strict):
    kind: Literal["summary", "explanation"]
    text: Text(EXPLANATION_LIMIT)
    claim_ids: list[ClaimId] = Field(default_factory=list, max_length=4)


class Categorization(Strict):
    intent: Intent | None
    topics: list[Topic] = Field(max_length=5)
    categories: list[CategoryId] = Field(max_length=3)

    @model_validator(mode="after")
    def _unique(self):
        if len({t.casefold() for t in self.topics}) != len(self.topics) or len(set(self.categories)) != len(
                self.categories):
            raise ValueError("duplicate topic or category")
        return self


class Card(Strict):
    title: Text(120)
    blocks: list[Block] = Field(max_length=4)
    claims: list[Claim] = Field(max_length=4)
    limitations: list[Limitation] = Field(max_length=5)
    abstained: bool

    @model_validator(mode="after")
    def _consistent(self):
        ids = [c.id for c in self.claims]
        if len(set(ids)) != len(ids) or len(set(self.limitations)) != len(self.limitations):
            raise ValueError("duplicate claim or limitation")
        for kind, limit in (("summary", SUMMARY_LIMIT), ("explanation", EXPLANATION_LIMIT)):
            if sum(len(b.text) for b in self.blocks if b.kind == kind) > limit:
                raise ValueError(f"{kind} text exceeds its combined limit")
        if any(cid not in ids for b in self.blocks for cid in b.claim_ids):
            raise ValueError("block references an unknown claim")
        if self.abstained and any(c.label == "source_report" for c in self.claims):
            raise ValueError("an abstaining card cannot report source claims")
        if not self.abstained and not any(b.kind == "summary" for b in self.blocks):
            raise ValueError("a non-abstaining card needs a summary")
        return self


class CardOutput(Strict):
    """The one combined routine output: categorization suggestion plus short card."""
    version: Literal[1]
    categorization: Categorization
    card: Card

    @model_validator(mode="before")
    @classmethod
    def _integer_version(cls, value):
        # Literal[1] also accepts JSON true (bool is an int); the contract version is an integer only.
        if isinstance(value, dict) and type(value.get("version")) is not int:
            raise ValueError("version must be the integer 1")
        return value


class SourceCitation(Strict):
    """A span of one *explicitly selected* source (1-based ``source`` index into the lesson manifest)."""
    source: int = Field(ge=1, le=8)
    start: int = Field(ge=0, le=1_000_000)
    end: int = Field(ge=1, le=1_000_000)
    quote: Text(300)

    @model_validator(mode="after")
    def _ordered(self):
        if self.end <= self.start or self.end - self.start != len(self.quote):
            raise ValueError("citation span does not match quote length")
        return self


class LessonSection(Strict):
    kind: Literal["overview", "explanation", "example", "analogy", "exercise", "summary"]
    title: Text(120)
    body: Text(4000)
    # source_supported restates selected sources (must cite); explanatory is general explanation/analogy.
    label: Literal["source_supported", "explanatory"]
    citations: list[SourceCitation] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def _supported_cites(self):
        if self.label == "source_supported" and not self.citations:
            raise ValueError("source_supported sections need a citation")
        if self.kind == "analogy" and self.label != "explanatory":
            raise ValueError("an analogy is explanatory, never a source claim")
        return self


class LessonOutput(Strict):
    version: Literal[1]
    title: Text(120)
    sections: list[LessonSection] = Field(min_length=1, max_length=12)

    @model_validator(mode="before")
    @classmethod
    def _integer_version(cls, value):
        if isinstance(value, dict) and type(value.get("version")) is not int:
            raise ValueError("version must be the integer 1")
        return value


class TutorOutput(Strict):
    version: Literal[1]
    text: Text(4000)
    label: Literal["source_supported", "explanatory"]
    citations: list[SourceCitation] = Field(default_factory=list, max_length=6)

    @model_validator(mode="before")
    @classmethod
    def _integer_version(cls, value):
        if isinstance(value, dict) and type(value.get("version")) is not int:
            raise ValueError("version must be the integer 1")
        return value

    @model_validator(mode="after")
    def _supported_cites(self):
        if self.label == "source_supported" and not self.citations:
            raise ValueError("source_supported answers need a citation")
        return self


MAX_OUTPUT_CHARS = 32 * 1024


class ContractError(ValueError):
    """Fixed-code rejection of untrusted model output; never carries the output."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _reject_constant(_name):
    raise ValueError("non-finite JSON number")


def _strict_object(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def strict_json(text: str):
    """Parse JSON rejecting duplicate keys and NaN/Infinity."""
    return json.loads(text, object_pairs_hook=_strict_object, parse_constant=_reject_constant)


def decode(content: str, model):
    """Untrusted provider text -> validated contract object, or a fixed ContractError code."""
    if not isinstance(content, str) or len(content) > MAX_OUTPUT_CHARS:
        raise ContractError("output_too_large")
    try:
        value = strict_json(content)
    except ValueError:
        raise ContractError("invalid_json") from None
    try:
        return model.model_validate(value)
    except ValidationError:
        raise ContractError("schema_violation") from None


def decode_card(content: str) -> CardOutput:
    return decode(content, CardOutput)


# --- Dispatch outcome vocabulary (shared by every provider adapter) ----------

Outcome = Literal[
    "completed",        # well-formed response with known usage; content still needs validation
    "invalid_output",   # provider answered (billable) but content broke the contract
    "refused",          # explicit model refusal (billable)
    "rejected",         # provider refused the request before execution (4xx other than 429)
    "not_sent",         # provably never left this process/connection; may retry with backoff
    "rate_limited",     # 429; execution is unproven unless the provider profile proves otherwise
    "uncertain",        # may have executed: timeout after send, lost response, missing usage, 5xx
    "cancelled",        # cancelled before dispatch; nothing sent
]
CHARGED_OUTCOMES = frozenset({"completed", "invalid_output", "refused"})
UNCERTAIN_OUTCOMES = frozenset({"uncertain", "rate_limited"})


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int

    def __post_init__(self):
        if any(type(v) is not int or not 0 <= v <= 10_000_000 for v in (self.input_tokens, self.output_tokens)):
            raise ValueError("invalid usage")


@dataclass(frozen=True)
class DispatchResult:
    """Normalized adapter result. ``content`` is raw untrusted text, never logged."""
    outcome: Outcome
    reason: str
    usage: Usage | None = None
    content: str | None = field(default=None, repr=False)
    provider_request_id: str | None = None
    served_model: str | None = None
    # Non-200 only: {"status", "code", "upstream"} from a fixed allowlist; never message text (see providers).
    diagnostic: dict | None = None

    def __post_init__(self):
        if self.outcome == "completed" and (self.usage is None or self.content is None):
            raise ValueError("completed results need usage and content")


def card_outcome(result: DispatchResult) -> tuple[str, CardOutput | None, str]:
    """Final routine-card disposition: transport outcome first, then the strict contract."""
    if result.outcome != "completed":
        return result.outcome, None, result.reason
    try:
        return "completed", decode_card(result.content), "ok"
    except ContractError as error:
        return "invalid_output", None, error.code
