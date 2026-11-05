"""AI platform routes under `/api/v1`: the spending view and owner-set limits (local backend only)."""
from fastapi import APIRouter, Request

from . import ai_schemas as ai
from .learning_routes import IF_MATCH, version
from .routes import CSRF, READ_ERRORS, errors, service

router = APIRouter(prefix="/api/v1")


@router.get("/ai/spending", response_model=ai.Spending, responses=READ_ERRORS, operation_id="getAiSpending")
def get_spending(request: Request) -> ai.Spending:
    return service(request).call("ai_spending")


@router.put("/ai/spending/{feature}", response_model=ai.FeatureSpending,
            responses=errors(400, 401, 403, 404, 409, 412, 429, 503), operation_id="setAiLimits")
def set_limits(request: Request, feature: ai.Feature, body: ai.LimitsUpdate, _csrf: CSRF,
               if_match: IF_MATCH) -> ai.FeatureSpending:
    return service(request).call("set_ai_limits", feature=feature, body=body, expected_version=version(if_match))
