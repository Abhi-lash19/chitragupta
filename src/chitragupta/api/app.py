"""Application factory. No import-time or construction-time I/O; no auto-migration."""
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from .ai_routes import router as ai_router
from .ask_routes import router as ask_router
from .draft_routes import router as draft_router
from .errors import install_handlers
from .github_routes import router as github_router
from .knowledge_routes import router as knowledge_router
from .learn_routes import router as learn_router
from .learning_routes import router as learning_router
from .library_map_routes import router as library_map_router
from .lesson_routes import router as lesson_router
from .memory_routes import router as memory_router
from .research_routes import router as research_router
from .organization_routes import router as organization_router
from .routes import router

API_TITLE = "Chitragupta private library API"
API_VERSION = "0.1.0"


def create_app(service: Any = None, *, settings=None, start_background=False) -> FastAPI:
    """Build the app. `service` is the owner-scoped library implementation (M3/M4); None in M1.

    `start_background` (used by `chitragupta serve`): when the server starts, organizing resumes for new,
    changed or never-organized items and interrupted jobs, and GitHub Stars sync starts on its schedule (when a
    token is configured); both stop with the server. Building the app does nothing.
    """
    if settings is not None:
        from .service import LocalService
        if service is not None:
            raise ValueError("choose_settings_or_service")
        service = LocalService(settings)
    lifespan = None
    if start_background:
        @asynccontextmanager
        async def lifespan(_app):
            service.start_background()
            try:
                yield
            finally:
                service.github.stop_all()
                service.research_ai.stop_all()
    app = FastAPI(title=API_TITLE, version=API_VERSION, docs_url=None, redoc_url=None, openapi_url=None,
                  redirect_slashes=False, lifespan=lifespan)
    app.state.service = service
    install_handlers(app)
    app.include_router(router)
    app.include_router(learn_router)
    app.include_router(ai_router)
    app.include_router(ask_router)
    app.include_router(learning_router)
    app.include_router(library_map_router)
    app.include_router(organization_router)
    app.include_router(lesson_router)
    app.include_router(memory_router)
    app.include_router(research_router)
    app.include_router(draft_router)
    app.include_router(github_router)
    app.include_router(knowledge_router)
    from .security import SecurityMiddleware
    app.add_middleware(SecurityMiddleware, service=service)
    app.openapi = lambda: contract_schema(app)
    return app


def contract_schema(app: FastAPI) -> dict:
    """OpenAPI document that matches actual responses: validation failures are a fixed 400 envelope."""
    if app.openapi_schema is None:
        from fastapi.openapi.utils import get_openapi

        schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
        from .learn_routes import add_event_schema
        add_event_schema(schema)
        from .ask_routes import add_event_schema as add_ask_event_schema
        add_ask_event_schema(schema)
        for path in schema.get("paths", {}).values():
            for operation in path.values():
                if _is_default_422(operation):
                    del operation["responses"]["422"]
        components = schema.get("components", {}).get("schemas", {})
        if not _references(schema, "HTTPValidationError"):
            components.pop("HTTPValidationError", None)
            components.pop("ValidationError", None)
        app.openapi_schema = schema
    return app.openapi_schema


def _is_default_422(operation: dict) -> bool:
    response = operation.get("responses", {}).get("422", {})
    ref = response.get("content", {}).get("application/json", {}).get("schema", {}).get("$ref", "")
    return ref.endswith("/HTTPValidationError")


def _references(value: Any, name: str) -> bool:
    if isinstance(value, dict):
        if value.get("$ref", "").endswith("/" + name):
            return True
        return any(_references(v, name) for k, v in value.items() if k != "components")
    if isinstance(value, list):
        return any(_references(v, name) for v in value)
    return False
