"""Spending view and owner-set limits for every Sarvam feature (shared allowance, per-feature and per-run caps)."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from .learn_schemas import LearnBudget
from .schemas import Request, Response

Feature = Literal["learn", "ask", "research", "organize", "connections"]
Micros = Field(default=None, ge=0, le=100_000_000)


class FeatureSpending(Response):
    feature: Feature
    committed_micros: int = Field(description="Settled charges plus open reservations for this feature")
    requests: int
    cap_micros: int | None = Field(description="Owner's limit for this feature; null: only the shared allowance")
    request_cap: int | None
    run_cap_micros: int | None = Field(description="Limit for one run (a research run, an Ask answer)")
    version: int


class Spending(Response):
    shared: LearnBudget
    features: list[FeatureSpending]
    other_micros: int = Field(description="Older charges recorded before features were tagged")
    other_requests: int


class LimitsUpdate(Request):
    cap_micros: int | None = Micros
    request_cap: int | None = Field(default=None, ge=0, le=400)
    run_cap_micros: int | None = Micros
