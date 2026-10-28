"""Routine learning routes under `/api/v1` (Phase 3 M1; plan section 4 "APIs", section 9.2).

Handlers stay thin and delegate to the session-bound service; the owner always
comes from the authenticated session, never from a body. Mutations only record
policy versions and queue deterministic work: HTTP never runs the worker or
contacts a provider.
"""
from typing import Annotated

from fastapi import APIRouter, Header, Request

from . import learning_schemas as ls
from .routes import CSRF, ID, errors, READ_ERRORS, service

# Optimistic policy version: the ETag-style `"N"` (or bare `N`, like the annotation route); 0 when none exists.
IF_MATCH = Annotated[str, Header(alias="If-Match", pattern=r'^(?:"(?:0|[1-9][0-9]{0,8})"|(?:0|[1-9][0-9]{0,8}))$')]
POLICY_ERRORS = errors(400, 401, 403, 409, 412, 429, 503)
QUEUE_ERRORS = errors(400, 401, 403, 404, 409, 429, 503)

router = APIRouter(prefix="/api/v1")


def version(value: str) -> int:
    return int(value.strip('"'))


@router.get("/learning", response_model=ls.Coverage, responses=READ_ERRORS, operation_id="getLearningCoverage")
def get_learning_coverage(request: Request) -> ls.Coverage:
    return service(request).call("learning_coverage")


@router.get("/learning/policy", response_model=ls.PolicyState, responses=READ_ERRORS, operation_id="getLearningPolicy")
def get_learning_policy(request: Request) -> ls.PolicyState:
    return service(request).call("get_learning_policy")


@router.put("/learning/policy", response_model=ls.Policy, responses=POLICY_ERRORS, operation_id="setLearningPolicy")
def set_learning_policy(request: Request, body: ls.PolicyUpdate, _csrf: CSRF, if_match: IF_MATCH) -> ls.Policy:
    return service(request).call("set_learning_policy", body=body, expected_version=version(if_match))


@router.delete("/learning/policy", response_model=ls.Policy, responses=POLICY_ERRORS,
               operation_id="revokeLearningPolicy")
def revoke_learning_policy(request: Request, _csrf: CSRF, if_match: IF_MATCH) -> ls.Policy:
    return service(request).call("revoke_learning_policy", expected_version=version(if_match))


@router.post("/learning/reconcile", response_model=ls.ReconcileResult, responses=QUEUE_ERRORS,
             operation_id="reconcileLearning")
def reconcile_learning(request: Request, body: ls.ReconcileRequest, _csrf: CSRF) -> ls.ReconcileResult:
    return service(request).call("reconcile_learning", body=body)


@router.get("/learning/batches", response_model=ls.BatchList, responses=READ_ERRORS, operation_id="listLearningBatches")
def list_learning_batches(request: Request) -> ls.BatchList:
    return service(request).call("list_learning_batches")


@router.post("/learning/batches", response_model=ls.Batch, responses=QUEUE_ERRORS, operation_id="createLearningBatch")
def create_learning_batch(request: Request, body: ls.BatchRequest, _csrf: CSRF) -> ls.Batch:
    return service(request).call("create_learning_batch", body=body)


@router.get("/learning/batches/{batch_id}", response_model=ls.Batch, responses=READ_ERRORS,
            operation_id="getLearningBatch")
def get_learning_batch(request: Request, batch_id: ID) -> ls.Batch:
    return service(request).call("get_learning_batch", batch_id=batch_id)


@router.post("/learning/batches/{batch_id}/control", response_model=ls.Batch, responses=QUEUE_ERRORS,
             operation_id="controlLearningBatch")
def control_learning_batch(request: Request, batch_id: ID, body: ls.BatchControl, _csrf: CSRF) -> ls.Batch:
    return service(request).call("control_learning_batch", batch_id=batch_id, body=body)


@router.get("/items/{item_id}/cards", response_model=ls.CardList, responses=READ_ERRORS, operation_id="listCards")
def list_cards(request: Request, item_id: ID) -> ls.CardList:
    return service(request).call("list_cards", item_id=item_id)


@router.get("/items/{item_id}/cards/{card_id}", response_model=ls.Card, responses=READ_ERRORS, operation_id="getCard")
def get_card(request: Request, item_id: ID, card_id: ID) -> ls.Card:
    return service(request).call("get_card", item_id=item_id, card_id=card_id)


@router.post("/items/{item_id}/learning", status_code=202, response_model=ls.Run, responses=QUEUE_ERRORS,
             operation_id="regenerateCard")
def regenerate_card(request: Request, item_id: ID, body: ls.RegenerateRequest, _csrf: CSRF) -> ls.Run:
    return service(request).call("regenerate_card", item_id=item_id, body=body)
