"""Knowledge graph, discoveries, learning path, citation checks and web-search status under `/api/v1` (D-78).

Local backend only. Reading never calls a provider or changes anything. Feedback, progress and corrections are
owner writes. Generating suggestions or an explanation (D-80) are the only provider calls here (one Sarvam request each,
charged to the shared allowance: feature "learn", or "connections" for a pair explanation).
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from . import knowledge_schemas as k
from .routes import CSRF, ID, READ_ERRORS, errors, service

router = APIRouter(prefix="/api/v1")
WRITE = errors(400, 401, 403, 404, 409, 422, 429, 503)
ACTION = errors(400, 401, 403, 404, 409, 422, 429, 502, 503)
MAP_MAX = 400                     # the Knowledge drawing's concept cap (D-81); measured in docs/knowledge-graph.md


@router.get("/items/{item_id}/brief", response_model=k.ItemBrief, responses=READ_ERRORS,
            operation_id="getItemBrief")
def item_brief(request: Request, item_id: ID) -> k.ItemBrief:
    return service(request).call("item_brief", item_id=item_id)


@router.post("/items/{item_id}/brief", response_model=k.ItemBrief, responses=ACTION, operation_id="generateItemBrief")
def generate_item_brief(request: Request, item_id: ID, _csrf: CSRF) -> k.ItemBrief:
    return service(request).call("generate_item_brief", item_id=item_id)


@router.get("/knowledge/neighborhood", response_model=k.Neighborhood, responses=READ_ERRORS,
            operation_id="getKnowledgeNeighborhood")
def neighborhood(request: Request, item_id: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None,
                 limit: Annotated[int, Query(ge=1, le=12)] = 5) -> k.Neighborhood:
    return service(request).call("knowledge_neighborhood", item_id=item_id, limit=limit)


@router.post("/knowledge/relations/{a_id}/{b_id}", response_model=k.EvidenceRelation, responses=ACTION,
             operation_id="checkKnowledgeRelation")
def check_relation(request: Request, a_id: ID, b_id: ID, _csrf: CSRF) -> k.EvidenceRelation:
    return service(request).call("check_knowledge_relation", a_id=a_id, b_id=b_id)


@router.get("/knowledge", response_model=k.GraphOverview, responses=READ_ERRORS, operation_id="getKnowledgeGraph")
def knowledge_overview(request: Request,
                       limit: Annotated[int, Query(ge=1, le=MAP_MAX)] = 40) -> k.GraphOverview:
    """The most mentioned concepts (`limit`, at most 400) and the links between them; Home keeps the default."""
    return service(request).call("knowledge_overview", limit=limit)


@router.get("/knowledge/concepts/{concept_id}", response_model=k.Concept, responses=READ_ERRORS,
            operation_id="getConcept")
def knowledge_concept(request: Request, concept_id: ID) -> k.Concept:
    return service(request).call("knowledge_concept", concept_id=concept_id)


@router.get("/knowledge/concepts/{a_id}/shared/{b_id}", response_model=k.ConceptPairEvidence, responses=READ_ERRORS,
            operation_id="getConceptPairEvidence")
def concept_pair_evidence(request: Request, a_id: ID, b_id: ID) -> k.ConceptPairEvidence:
    """The saved sources behind one line of the concept map, with the exact text of both concepts (no provider)."""
    return service(request).call("concept_pair_evidence", a_id=a_id, b_id=b_id)


@router.get("/items/{item_id}/concepts",response_model=k.ItemConcepts, responses=READ_ERRORS,
            operation_id="getItemConcepts")
def item_concepts(request: Request, item_id: ID) -> k.ItemConcepts:
    return service(request).call("item_concepts", item_id=item_id)


@router.post("/knowledge/feedback", response_model=k.FeedbackOut, responses=WRITE, operation_id="setGraphFeedback")
def graph_feedback(request: Request, body: k.FeedbackIn, _csrf: CSRF) -> k.FeedbackOut:
    """Confirm, reject or correct a connection, a concept, or one item's mention of a concept (None clears)."""
    return service(request).call("graph_feedback", body=body)


@router.get("/knowledge/discoveries", response_model=k.DiscoveryList, responses=READ_ERRORS,
            operation_id="listDiscoveries")
def list_discoveries(request: Request) -> k.DiscoveryList:
    return service(request).call("list_discoveries")


@router.post("/knowledge/discoveries/{discovery_id}", response_model=k.Discovery, responses=WRITE,
             operation_id="updateDiscovery")
def update_discovery(request: Request, discovery_id: ID, body: k.DiscoveryUpdate, _csrf: CSRF) -> k.Discovery:
    """Useful confirms the connection; not useful rejects it for good; dismissed only hides it."""
    return service(request).call("update_discovery", discovery_id=discovery_id, body=body)


@router.get("/learning-path", response_model=k.LearningPath, responses=READ_ERRORS, operation_id="getLearningPath")
def learning_path(request: Request) -> k.LearningPath:
    return service(request).call("learning_path")


@router.put("/learning-path/concepts/{concept_id}", response_model=k.LearningPath, responses=WRITE,
            operation_id="setConceptProgress")
def set_progress(request: Request, concept_id: ID, body: k.ProgressIn, _csrf: CSRF) -> k.LearningPath:
    """Your explicit mark; nothing else ever sets it."""
    return service(request).call("set_concept_progress", concept_id=concept_id, body=body)


@router.post("/learning-path/concepts/{concept_id}/correction", response_model=k.LearningPath, responses=WRITE,
             operation_id="correctRecommendation")
def correct(request: Request, concept_id: ID, body: k.CorrectionIn, _csrf: CSRF) -> k.LearningPath:
    return service(request).call("correct_recommendation", concept_id=concept_id, body=body)


@router.get("/learning-path/concepts/{concept_id}/suggestions", response_model=k.SuggestionList,
            responses=READ_ERRORS, operation_id="listSuggestions")
def list_suggestions(request: Request, concept_id: ID) -> k.SuggestionList:
    return service(request).call("list_suggestions", concept_id=concept_id)


@router.post("/learning-path/concepts/{concept_id}/suggestions", response_model=k.Suggestion, responses=ACTION,
             operation_id="generateSuggestions")
def generate(request: Request, concept_id: ID, _csrf: CSRF) -> k.Suggestion:
    """One Sarvam request: experiments and applications grounded in saved excerpts (generated text)."""
    return service(request).call("generate_suggestions", concept_id=concept_id)


@router.get("/answers/{feature}/{message_id}/citation-checks", response_model=k.CitationChecks,
            responses=READ_ERRORS, operation_id="getCitationChecks")
def citation_checks(request: Request, feature: Literal["learn", "ask"], message_id: ID) -> k.CitationChecks:
    return service(request).call("citation_checks", feature=feature, message_id=message_id)


@router.get("/web-search", response_model=k.WebSearchStatus, responses=READ_ERRORS,
            operation_id="getWebSearchStatus")
def web_search(request: Request) -> k.WebSearchStatus:
    return service(request).call("web_search_status")


# --- explanations (D-80): reading is free; asking is one Sarvam call only when nothing current is stored ---------

@router.get("/knowledge/concepts/{concept_id}/explanation", response_model=k.ConceptExplanationView,
            responses=READ_ERRORS, operation_id="getConceptExplanation")
def concept_explanation(request: Request, concept_id: ID) -> k.ConceptExplanationView:
    return service(request).call("concept_explanation", concept_id=concept_id)


@router.post("/knowledge/concepts/{concept_id}/explanation", response_model=k.ConceptExplanation, responses=ACTION,
             operation_id="explainConcept")
def explain_concept(request: Request, concept_id: ID, _csrf: CSRF) -> k.ConceptExplanation:
    """What the concept means, what your saved items say about it, why it matters and a next step (cached)."""
    return service(request).call("explain_concept", concept_id=concept_id)


@router.get("/knowledge/pairs/{a_id}/{b_id}/explanation", response_model=k.PairExplanationView,
            responses=READ_ERRORS, operation_id="getPairExplanation")
def pair_explanation(request: Request, a_id: ID, b_id: ID) -> k.PairExplanationView:
    return service(request).call("pair_explanation", a_id=a_id, b_id=b_id)


@router.post("/knowledge/pairs/{a_id}/{b_id}/explanation", response_model=k.PairExplanation, responses=ACTION,
             operation_id="explainPair")
def explain_pair(request: Request, a_id: ID, b_id: ID, _csrf: CSRF) -> k.PairExplanation:
    """How two saved items relate, grounded in both texts, why it matters and what to explore next (cached)."""
    return service(request).call("explain_pair", a_id=a_id, b_id=b_id)
