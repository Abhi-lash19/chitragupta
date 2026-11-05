"""Research routes under `/api/v1` (Phase 3C M5; plan section 6 "M5").

Thin handlers over the session-bound service. Discovery stays manual: there is no search endpoint
because no search adapter is configured. A fetch runs only for resources with a current permission and
only when the server was started with `--research-fetch enabled`.
"""
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response as RawResponse

from . import research_schemas as rs
from .learning_routes import IF_MATCH, version
from .routes import CSRF, ID, errors, READ_ERRORS, service

CREATE_ERRORS = errors(400, 401, 403, 404, 409, 422, 429, 503)
VERSIONED_ERRORS = errors(400, 401, 403, 404, 409, 412, 429, 503)

router = APIRouter(prefix="/api/v1")


@router.post("/research", response_model=rs.Session, responses=CREATE_ERRORS, operation_id="createResearch")
def create_research(request: Request, body: rs.ResearchCreate, _csrf: CSRF) -> rs.Session:
    return service(request).call("create_research", body=body)


@router.get("/research", response_model=rs.SessionList, responses=READ_ERRORS, operation_id="listResearch")
def list_research(request: Request,
                  anchor_item_id: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None) -> rs.SessionList:
    return service(request).call("list_research", anchor_item_id=anchor_item_id)


@router.post("/research/{session_id}/suggestions", response_model=rs.Session, responses=CREATE_ERRORS,
             operation_id="suggestResearchSources")
def suggest_research_sources(request: Request, session_id: ID, _csrf: CSRF) -> rs.Session:
    """Start a background step that proposes sources (saved links, repository files and, while sharing is
    granted, Sarvam's web suggestions). Nothing is fetched or approved by it."""
    return service(request).call("suggest_research_sources", session_id=session_id)


@router.post("/research/{session_id}/investigations", response_model=rs.Session, responses=CREATE_ERRORS,
             operation_id="startInvestigation")
def start_investigation(request: Request, session_id: ID, body: rs.InvestigationStart, _csrf: CSRF) -> rs.Session:
    """Research this: one approval for a bounded investigation (searches, pages, rounds, ₹ shown first). The app
    plans, searches scholarly sources, reads pages through the safe fetcher, and writes a cited report."""
    return service(request).call("start_investigation", session_id=session_id, body=body)


@router.post("/research/{session_id}/investigations/{run_id}/stop", response_model=rs.Session,
             responses=CREATE_ERRORS, operation_id="stopInvestigation")
def stop_investigation(request: Request, session_id: ID, run_id: ID, _csrf: CSRF) -> rs.Session:
    return service(request).call("stop_investigation", session_id=session_id, run_id=run_id)


@router.post("/research/{session_id}/investigations/{run_id}/review", response_model=rs.Session,
             responses=CREATE_ERRORS, operation_id="reviewInvestigation")
def review_investigation(request: Request, session_id: ID, run_id: ID, body: rs.InvestigationReview,
                         _csrf: CSRF) -> rs.Session:
    """While a run waits for review: exclude sources from the report, then write it."""
    return service(request).call("review_investigation", session_id=session_id, run_id=run_id, body=body)


@router.post("/research/{session_id}/report/sarvam", response_model=rs.Session, responses=CREATE_ERRORS,
             operation_id="writeResearchReport")
def write_research_report(request: Request, session_id: ID, _csrf: CSRF) -> rs.Session:
    """Start a background Sarvam step that writes a new report version from the evidence approved for sharing."""
    return service(request).call("write_research_report", session_id=session_id)


@router.get("/research/{session_id}", response_model=rs.Session, responses=READ_ERRORS, operation_id="getResearch")
def get_research(request: Request, session_id: ID) -> rs.Session:
    return service(request).call("get_research", session_id=session_id)


@router.put("/research/{session_id}", response_model=rs.Session, responses=VERSIONED_ERRORS,
            operation_id="updateResearchQuestion")
def update_research_question(request: Request, session_id: ID, body: rs.QuestionUpdate, _csrf: CSRF,
                             if_match: IF_MATCH) -> rs.Session:
    return service(request).call("update_research_question", session_id=session_id, body=body,
                                 expected_version=version(if_match))


@router.delete("/research/{session_id}", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 429, 503), operation_id="deleteResearch")
def delete_research(request: Request, session_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("delete_research", session_id=session_id)
    return RawResponse(status_code=204)


@router.post("/research/{session_id}/close", response_model=rs.Session, responses=CREATE_ERRORS,
             operation_id="closeResearch")
def close_research(request: Request, session_id: ID, _csrf: CSRF) -> rs.Session:
    return service(request).call("close_research", session_id=session_id)


@router.post("/research/{session_id}/resources", response_model=rs.Resource, responses=CREATE_ERRORS,
             operation_id="addResearchResource")
def add_research_resource(request: Request, session_id: ID, body: rs.ResourceCreate, _csrf: CSRF) -> rs.Resource:
    return service(request).call("add_research_resource", session_id=session_id, body=body)


@router.put("/research/{session_id}/permissions", response_model=rs.Session, responses=VERSIONED_ERRORS,
            operation_id="setResearchPermissions")
def set_research_permissions(request: Request, session_id: ID, body: rs.PermissionUpdate, _csrf: CSRF,
                             if_match: IF_MATCH) -> rs.Session:
    return service(request).call("set_research_permissions", session_id=session_id, body=body,
                                 expected_version=version(if_match))


@router.post("/research/{session_id}/fetches", response_model=rs.FetchResults, responses=CREATE_ERRORS,
             operation_id="fetchResearchResources")
def fetch_research_resources(request: Request, session_id: ID, body: rs.FetchRequest, _csrf: CSRF) -> rs.FetchResults:
    return service(request).call("fetch_research_resources", session_id=session_id, body=body)


@router.get("/research/{session_id}/fetches", response_model=rs.FetchResults, responses=READ_ERRORS,
            operation_id="listResearchFetches")
def list_research_fetches(request: Request, session_id: ID) -> rs.FetchResults:
    return service(request).call("list_research_fetches", session_id=session_id)


@router.get("/research/{session_id}/evidence/{evidence_id}", response_model=rs.Evidence, responses=READ_ERRORS,
            operation_id="getResearchEvidence")
def get_research_evidence(request: Request, session_id: ID, evidence_id: ID) -> rs.Evidence:
    return service(request).call("get_research_evidence", session_id=session_id, evidence_id=evidence_id)


@router.get("/research/{session_id}/assessments", response_model=rs.AssessmentList, responses=READ_ERRORS,
            operation_id="listResearchAssessments")
def list_research_assessments(request: Request, session_id: ID) -> rs.AssessmentList:
    return service(request).call("list_research_assessments", session_id=session_id)


@router.post("/research/{session_id}/assessments", response_model=rs.Assessment, responses=VERSIONED_ERRORS,
             operation_id="assessResearchClaim")
def assess_research_claim(request: Request, session_id: ID, body: rs.AssessmentCreate, _csrf: CSRF) -> rs.Assessment:
    return service(request).call("assess_research_claim", session_id=session_id, body=body)


@router.get("/research/{session_id}/report", response_model=rs.Report, responses=READ_ERRORS,
            operation_id="getResearchReport")
def get_research_report(request: Request, session_id: ID) -> rs.Report:
    return service(request).call("get_research_report", session_id=session_id)


@router.post("/research/{session_id}/report/versions", response_model=rs.Report, responses=VERSIONED_ERRORS,
             operation_id="saveResearchReport")
def save_research_report(request: Request, session_id: ID, body: rs.ReportVersionCreate, _csrf: CSRF) -> rs.Report:
    return service(request).call("save_research_report", session_id=session_id, body=body)


@router.post("/research/{session_id}/report/versions/{version_id}/review", response_model=rs.Report,
             responses=CREATE_ERRORS, operation_id="reviewResearchReport")
def review_research_report(request: Request, session_id: ID, version_id: ID, body: rs.ReportReviewIn,
                           _csrf: CSRF) -> rs.Report:
    return service(request).call("review_research_report", session_id=session_id, version_id=version_id, body=body)


@router.delete("/research/{session_id}/evidence/{evidence_id}", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 429, 503), operation_id="deleteResearchEvidence")
def delete_research_evidence(request: Request, session_id: ID, evidence_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("delete_research_evidence", session_id=session_id, evidence_id=evidence_id)
    return RawResponse(status_code=204)
