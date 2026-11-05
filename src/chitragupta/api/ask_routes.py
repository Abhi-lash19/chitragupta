"""Ask My Library and connections routes under `/api/v1` (plan S5; local backend only).

Asking returns `application/x-ndjson` like Learn: `started`, `delta`, `ping`, `done` (each line an AskEvent that
also carries the conversation id). Typing and explaining connections are explicit owner actions; nothing is
charged by reading connections.
"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import Response as RawResponse, StreamingResponse

from . import ask_schemas as a
from .routes import CSRF, ID, READ_ERRORS, errors, service

router = APIRouter(prefix="/api/v1")
STREAM = {200: {"description": "Newline-delimited JSON; one AskEvent per line",
                "content": {"application/x-ndjson": {"schema": {"$ref": "#/components/schemas/AskEvent"}}}}}
WRITE = errors(400, 401, 403, 404, 409, 422, 429, 503)
LINK_WRITE = errors(400, 401, 403, 404, 409, 422, 429, 502, 503)   # 502: the AI provider failed


def _line(kind, conversation_id, **fields) -> bytes:
    event = {"type": kind, "text": fields.get("text"), "question": fields.get("question"),
             "answer": fields.get("answer"), "budget": fields.get("budget"), "conversation_id": conversation_id}
    return (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def _follow(first: bytes, live, start: int, conversation_id):
    yield first
    if live is None:
        return
    for kind, value in live.follow(start):
        if kind == "delta":
            yield _line("delta", conversation_id, text=value)
        elif kind == "ping":
            yield _line("ping", conversation_id)
        else:
            yield _line("done", conversation_id, answer=value.get("answer"), budget=value.get("budget"))


def _started(live) -> StreamingResponse:
    from ..ask import store
    question, answer = store.turn_views(live.turn)
    content, start = live.mark()
    first = _line("started", live.turn.conversation_id, question=question, answer=answer | {"content": content})
    return StreamingResponse(_follow(first, live, start, live.turn.conversation_id), media_type="application/x-ndjson")


@router.get("/ask", response_model=a.AskHome, responses=READ_ERRORS, operation_id="getAsk")
def get_ask(request: Request) -> a.AskHome:
    return service(request).call("ask_home")


@router.get("/ask/conversations/{conversation_id}", response_model=a.AskConversation, responses=READ_ERRORS,
            operation_id="getAskConversation")
def get_conversation(request: Request, conversation_id: ID) -> a.AskConversation:
    return service(request).call("ask_conversation", conversation_id=conversation_id)


@router.post("/ask/messages", response_class=StreamingResponse, responses=STREAM | WRITE, operation_id="askLibrary")
def ask_library(request: Request, body: a.AskQuestion, _csrf: CSRF) -> StreamingResponse:
    return _started(service(request).call("ask_send", body=body))


@router.post("/ask/messages/{answer_id}/continue", response_class=StreamingResponse, responses=STREAM | WRITE,
             operation_id="continueAskAnswer")
def continue_answer(request: Request, answer_id: ID, _csrf: CSRF) -> StreamingResponse:
    return _started(service(request).call("ask_continue", answer_id=answer_id))


@router.get("/ask/messages/{answer_id}/stream", response_class=StreamingResponse, responses=STREAM | READ_ERRORS,
            operation_id="followAskAnswer")
def follow_answer(request: Request, answer_id: ID) -> StreamingResponse:
    found = service(request).call("ask_attach", answer_id=answer_id)
    answer, live, conversation_id = found["answer"], found["live"], found["conversation_id"]
    if live is None:
        return StreamingResponse(_follow(_line("done", conversation_id, answer=answer), None, 0, conversation_id),
                                 media_type="application/x-ndjson")
    content, start = live.mark()
    return StreamingResponse(_follow(_line("started", conversation_id, answer=answer | {"content": content}), live,
                                     start, conversation_id), media_type="application/x-ndjson")


@router.post("/ask/messages/{answer_id}/stop", status_code=204, response_class=RawResponse,
             responses=errors(400, 401, 403, 404, 429, 503), operation_id="stopAskAnswer")
def stop_answer(request: Request, answer_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("ask_stop", answer_id=answer_id)
    return RawResponse(status_code=204)


@router.delete("/ask/conversations/{conversation_id}", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 409, 429, 503), operation_id="deleteAskConversation")
def delete_conversation(request: Request, conversation_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("ask_delete", conversation_id=conversation_id)
    return RawResponse(status_code=204)


@router.get("/items/{item_id}/connections", response_model=a.Connections, responses=READ_ERRORS,
            operation_id="getConnections")
def get_connections(request: Request, item_id: ID) -> a.Connections:
    return service(request).call("item_connections", item_id=item_id)


@router.post("/items/{item_id}/connections/classify", response_model=a.Connections, responses=LINK_WRITE,
             operation_id="classifyConnections")
def classify_connections(request: Request, item_id: ID, _csrf: CSRF) -> a.Connections:
    """One Prism request types up to 8 connections (owner action, charged to the shared allowance)."""
    return service(request).call("classify_connections", item_id=item_id)


@router.post("/items/{item_id}/connections/{other_id}/explain", response_model=a.Connections, responses=LINK_WRITE,
             operation_id="explainConnection")
def explain_connection(request: Request, item_id: ID, other_id: ID, _csrf: CSRF) -> a.Connections:
    """One short Sarvam call explains how two saved items relate (owner action)."""
    return service(request).call("explain_connection", item_id=item_id, other_id=other_id)


def add_event_schema(schema: dict) -> None:
    event = a.AskEvent.model_json_schema(ref_template="#/components/schemas/{model}", mode="serialization")
    components = schema.setdefault("components", {}).setdefault("schemas", {})
    for name, definition in event.pop("$defs", {}).items():
        components.setdefault(name, definition)
    components["AskEvent"] = event
