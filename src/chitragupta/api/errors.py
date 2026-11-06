"""Fixed error envelope: `{"error": {"code": "<fixed_code>"}}`, never request input."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

STATUS = {
    "invalid_request": 400, "invalid_search_query": 400, "unauthenticated": 401, "csrf_failed": 403,
    "origin_rejected": 403, "not_found": 404, "revision_changed": 409, "upload_changed": 409,
    "import_in_progress": 409, "version_mismatch": 412, "payload_too_large": 413,
    "unsupported_media_type": 415, "host_rejected": 421, "confirmation_mismatch": 422, "invalid_json": 422,
    "invalid_envelope": 422, "count_mismatch": 422, "input_too_large": 422, "too_many_records": 422,
    "invalid_record_container": 422, "invalid_envelope_type": 422, "invalid_export_timestamp": 422,
    "rate_limited": 429, "internal_error": 500, "migration_required": 503, "database_unavailable": 503,
    # Phase 3 learning: fixed codes only, never echoing request input.
    "policy_required": 409, "provider_not_verified": 409, "budget_exhausted": 409, "idempotency_conflict": 409,
    "invalid_state": 409, "operation_uncertain": 409, "stale_input": 409, "context_too_large": 422,
    "permission_required": 403,
    # Phase 3 organization.
    "topic_exists": 409,
    # Phase 3C research.
    "session_closed": 409, "research_fetch_disabled": 409, "too_many_resources": 409,
    "resource_not_in_item": 422, "url_invalid": 422, "url_port_refused": 422, "citation_mismatch": 422,
    # Research with Sarvam (D-75): one step per session at a time; reports need shareable evidence.
    "research_ai_unavailable": 409, "run_in_progress": 409, "too_many_runs": 429, "no_shareable_evidence": 409,
    # Learn: setup problems name the fix; nothing is sent while any of them applies.
    "learn_disabled": 409, "learn_key_missing": 409, "learn_retention_unconfirmed": 409,
    "learn_key_file_invalid": 409, "answer_in_progress": 409,
    # Library map: local embedding setup problems name the fix.
    "library_map_unavailable": 409, "embeddings_unavailable": 409, "embedding_model_missing": 409,
    "embedding_model_mismatch": 409,
    # GitHub Stars: setup problems name the fix; nothing is requested from GitHub while any applies.
    "github_unavailable": 409, "github_token_missing": 409, "github_token_file_invalid": 409,
    # Learn/Research/Ask platform (S3–S6): the training opt-out must be recorded; owner-set limits refuse first.
    # A Sarvam/Prism failure during a synchronous owner action (typing or explaining a connection).
    "ai_provider_failed": 502,
    "learn_training_unconfirmed": 409, "feature_budget_exhausted": 409, "run_budget_exhausted": 409,
    "nothing_relevant": 409, "search_unavailable": 409,
    # D-78 web search (Tavily, free tier only): setup problems name the fix; the local cap stops searches.
    "web_search_not_configured": 409, "web_search_key_invalid": 409,
}


class ApiError(Exception):
    def __init__(self, code: str):
        if code not in STATUS:
            code = "internal_error"
        self.code = code
        self.status = STATUS[code]
        super().__init__(code)


def error_response(code: str) -> JSONResponse:
    error = ApiError(code)
    return JSONResponse({"error": {"code": error.code}}, status_code=error.status)


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_request: Request, error: ApiError) -> JSONResponse:
        return error_response(error.code)

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, _error: RequestValidationError) -> JSONResponse:
        # FastAPI's default 422 body echoes request input; replace it with a fixed code.
        return error_response("invalid_request")

    @app.exception_handler(StarletteHTTPException)
    async def _http(_request: Request, error: StarletteHTTPException) -> JSONResponse:
        return error_response({404: "not_found", 405: "invalid_request"}.get(error.status_code, "invalid_request"))

    @app.exception_handler(Exception)
    async def _unexpected(_request: Request, _error: Exception) -> JSONResponse:
        return error_response("internal_error")
