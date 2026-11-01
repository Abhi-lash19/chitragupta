"""Learn routes under `/api/v1`: a conversation per saved post, answered by a real model in this process.

Asking returns an `application/x-ndjson` stream: `started` (the accepted question and empty answer),
`delta` pieces, `ping` keep-alives and one final `done` with the settled answer and allowance. The answer
is produced by the in-process runner, so a closed or refreshed page can reattach with
`GET /learn/messages/{id}/stream`. Every refusal (setup, budget, busy) happens before anything is sent
or written and uses the fixed error envelope.
"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import Response as RawResponse, StreamingResponse

from . import learn_schemas as ls
from .routes import CSRF, ID, READ_ERRORS, errors, service

router = APIRouter(prefix="/api/v1")
STREAM = {200: {"description": "Newline-delimited JSON; one LearnEvent per line",
                "content": {"application/x-ndjson": {"schema": {"$ref": "#/components/schemas/LearnEvent"}}}}}
EVENT_FIELDS = ("text", "question", "answer", "budget")


def _line(kind: str, **fields) -> bytes:
    event = {"type": kind} | {name: fields.get(name) for name in EVENT_FIELDS}
    return (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def _follow(first: bytes, live, start: int):
    yield first
    if live is None:
        return
    for kind, value in live.follow(start):
        if kind == "delta":
            yield _line("delta", text=value)
        elif kind == "ping":
            yield _line("ping")
        else:
            yield _line("done", answer=value.get("answer"), budget=value.get("budget"))


def _stream(body) -> StreamingResponse:
    return StreamingResponse(body, media_type="application/x-ndjson")


@router.get("/items/{item_id}/learn", response_model=ls.LearnConversation, responses=READ_ERRORS,
            operation_id="getLearn")
def get_learn(request: Request, item_id: ID) -> ls.LearnConversation:
    return service(request).call("learn_state", item_id=item_id)


@router.post("/items/{item_id}/learn/messages", response_class=StreamingResponse,
             responses=STREAM | errors(400, 401, 403, 404, 409, 422, 429, 503), operation_id="askLearn")
def ask_learn(request: Request, item_id: ID, body: ls.LearnQuestion, _csrf: CSRF) -> StreamingResponse:
    """A new question, or (for a short "continue" while the last answer is unfinished) that answer, extended."""
    return _started(service(request).call("learn_send", item_id=item_id, body=body))


@router.post("/learn/messages/{answer_id}/continue", response_class=StreamingResponse,
             responses=STREAM | errors(400, 401, 403, 404, 409, 422, 429, 503), operation_id="continueLearnAnswer")
def continue_learn_answer(request: Request, answer_id: ID, _csrf: CSRF) -> StreamingResponse:
    """Extend the conversation's last unfinished answer in place (same message, no repeated text)."""
    return _started(service(request).call("learn_continue", answer_id=answer_id))


def _started(live) -> StreamingResponse:
    question, answer = live.turn.views()
    content, start = live.mark()
    return _stream(_follow(_line("started", question=question, answer=answer | {"content": content}), live, start))


@router.get("/learn/messages/{answer_id}/stream", response_class=StreamingResponse, responses=STREAM | READ_ERRORS,
            operation_id="followLearnAnswer")
def follow_learn_answer(request: Request, answer_id: ID) -> StreamingResponse:
    found = service(request).call("learn_attach", answer_id=answer_id)
    answer, live = found["answer"], found["live"]
    if live is None:
        return _stream(_follow(_line("done", answer=answer), None, 0))
    content, start = live.mark()
    return _stream(_follow(_line("started", answer=answer | {"content": content}), live, start))


@router.post("/learn/messages/{answer_id}/stop", status_code=204, response_class=RawResponse,
             responses=errors(400, 401, 403, 404, 429, 503), operation_id="stopLearnAnswer")
def stop_learn_answer(request: Request, answer_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("learn_stop", answer_id=answer_id)
    return RawResponse(status_code=204)


@router.delete("/items/{item_id}/learn", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 409, 429, 503), operation_id="clearLearn")
def clear_learn(request: Request, item_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("learn_clear", item_id=item_id)
    return RawResponse(status_code=204)


def add_event_schema(schema: dict) -> None:
    """Streamed lines are not a response_model, so the contract registers LearnEvent explicitly."""
    event = ls.LearnEvent.model_json_schema(ref_template="#/components/schemas/{model}", mode="serialization")
    components = schema.setdefault("components", {}).setdefault("schemas", {})
    for name, definition in event.pop("$defs", {}).items():
        components.setdefault(name, definition)
    components["LearnEvent"] = event
