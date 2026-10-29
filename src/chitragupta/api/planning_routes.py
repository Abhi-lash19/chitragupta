"""Connections, brainstorms and action plans under `/api/v1` (Phase 3D M7; plan section 7).

Thin handlers over the session-bound service. Every change to a plan needs If-Match and appends an
attributed version. There is deliberately no endpoint that performs a plan step.
"""
from fastapi import APIRouter, Request
from fastapi.responses import Response as RawResponse

from . import planning_schemas as ps
from .learning_routes import IF_MATCH, version
from .routes import CSRF, ID, errors, READ_ERRORS, service

CREATE_ERRORS = errors(400, 401, 403, 404, 409, 429, 503)
VERSIONED_ERRORS = errors(400, 401, 403, 404, 409, 412, 429, 503)
DELETE_ERRORS = errors(400, 401, 403, 404, 429, 503)

router = APIRouter(prefix="/api/v1")


@router.get("/connections", response_model=ps.ConnectionList, responses=READ_ERRORS, operation_id="listConnections")
def list_connections(request: Request) -> ps.ConnectionList:
    return service(request).call("list_connections")


@router.post("/connections/dismiss", status_code=204, response_class=RawResponse, responses=CREATE_ERRORS,
             operation_id="dismissConnection")
def dismiss_connection(request: Request, body: ps.Dismissal, _csrf: CSRF) -> RawResponse:
    service(request).call("dismiss_connection", body=body)
    return RawResponse(status_code=204)


@router.post("/brainstorms", response_model=ps.Brainstorm, responses=CREATE_ERRORS, operation_id="createBrainstorm")
def create_brainstorm(request: Request, body: ps.BrainstormCreate, _csrf: CSRF) -> ps.Brainstorm:
    return service(request).call("create_brainstorm", body=body)


@router.get("/brainstorms", response_model=ps.BrainstormList, responses=READ_ERRORS, operation_id="listBrainstorms")
def list_brainstorms(request: Request) -> ps.BrainstormList:
    return service(request).call("list_brainstorms")


@router.get("/brainstorms/{brainstorm_id}", response_model=ps.Brainstorm, responses=READ_ERRORS,
            operation_id="getBrainstorm")
def get_brainstorm(request: Request, brainstorm_id: ID) -> ps.Brainstorm:
    return service(request).call("get_brainstorm", brainstorm_id=brainstorm_id)


@router.post("/brainstorms/{brainstorm_id}/versions", response_model=ps.Brainstorm, responses=VERSIONED_ERRORS,
             operation_id="addBrainstormVersion")
def add_brainstorm_version(request: Request, brainstorm_id: ID, body: ps.BrainstormVersionCreate,
                           _csrf: CSRF) -> ps.Brainstorm:
    return service(request).call("add_brainstorm_version", brainstorm_id=brainstorm_id, body=body)


@router.delete("/brainstorms/{brainstorm_id}", status_code=204, response_class=RawResponse, responses=DELETE_ERRORS,
               operation_id="deleteBrainstorm")
def delete_brainstorm(request: Request, brainstorm_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("delete_brainstorm", brainstorm_id=brainstorm_id)
    return RawResponse(status_code=204)


@router.post("/plans", response_model=ps.Plan, responses=CREATE_ERRORS, operation_id="createPlan")
def create_plan(request: Request, body: ps.PlanCreate, _csrf: CSRF) -> ps.Plan:
    return service(request).call("create_plan", body=body)


@router.get("/plans", response_model=ps.PlanList, responses=READ_ERRORS, operation_id="listPlans")
def list_plans(request: Request) -> ps.PlanList:
    return service(request).call("list_plans")


@router.get("/plans/{plan_id}", response_model=ps.Plan, responses=READ_ERRORS, operation_id="getPlan")
def get_plan(request: Request, plan_id: ID) -> ps.Plan:
    return service(request).call("get_plan", plan_id=plan_id)


@router.put("/plans/{plan_id}", response_model=ps.Plan, responses=VERSIONED_ERRORS, operation_id="updatePlan")
def update_plan(request: Request, plan_id: ID, body: ps.PlanUpdate, _csrf: CSRF, if_match: IF_MATCH) -> ps.Plan:
    return service(request).call("update_plan", plan_id=plan_id, body=body, expected_version=version(if_match))


@router.get("/plans/{plan_id}/versions/{version_id}", response_model=ps.PlanVersion, responses=READ_ERRORS,
            operation_id="getPlanVersion")
def get_plan_version(request: Request, plan_id: ID, version_id: ID) -> ps.PlanVersion:
    return service(request).call("get_plan_version", plan_id=plan_id, version_id=version_id)


@router.put("/plans/{plan_id}/steps/{step_id}", response_model=ps.Plan, responses=VERSIONED_ERRORS,
            operation_id="setPlanStep")
def set_plan_step(request: Request, plan_id: ID, step_id: ID, body: ps.StepUpdate, _csrf: CSRF,
                  if_match: IF_MATCH) -> ps.Plan:
    return service(request).call("set_plan_step", plan_id=plan_id, step_id=step_id, body=body,
                                 expected_version=version(if_match))


@router.post("/plans/{plan_id}/control", response_model=ps.Plan, responses=VERSIONED_ERRORS,
             operation_id="controlPlan")
def control_plan(request: Request, plan_id: ID, body: ps.PlanControl, _csrf: CSRF, if_match: IF_MATCH) -> ps.Plan:
    return service(request).call("control_plan", plan_id=plan_id, body=body, expected_version=version(if_match))


@router.delete("/plans/{plan_id}", status_code=204, response_class=RawResponse, responses=DELETE_ERRORS,
               operation_id="deletePlan")
def delete_plan(request: Request, plan_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("delete_plan", plan_id=plan_id)
    return RawResponse(status_code=204)
