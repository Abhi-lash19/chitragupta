"""Lesson and tutor routes under `/api/v1` (Phase 3 M3; plan section 5 "M3", section 9.2).

Handlers stay thin and delegate to the session-bound service; the owner always comes from the
authenticated session. Generation and tutor answers are only queued here: HTTP never runs the worker or
contacts a provider. Versions are append-only, progress is explicit (If-Match) and tutor turns are
idempotent by turn key.
"""
from fastapi import APIRouter, Request
from fastapi.responses import Response as RawResponse

from . import lesson_schemas as ls
from .learning_routes import IF_MATCH, version
from .routes import CSRF, ID, errors, READ_ERRORS, service

CREATE_ERRORS = errors(400, 401, 403, 404, 409, 429, 503)
VERSIONED_ERRORS = errors(400, 401, 403, 404, 409, 412, 429, 503)

router = APIRouter(prefix="/api/v1")


@router.post("/lessons", response_model=ls.Lesson, responses=CREATE_ERRORS, operation_id="createLesson")
def create_lesson(request: Request, body: ls.LessonCreate, _csrf: CSRF) -> ls.Lesson:
    return service(request).call("create_lesson", body=body)


@router.get("/lessons", response_model=ls.LessonList, responses=READ_ERRORS, operation_id="listLessons")
def list_lessons(request: Request) -> ls.LessonList:
    return service(request).call("list_lessons")


@router.get("/lessons/{lesson_id}", response_model=ls.Lesson, responses=READ_ERRORS, operation_id="getLesson")
def get_lesson(request: Request, lesson_id: ID) -> ls.Lesson:
    return service(request).call("get_lesson", lesson_id=lesson_id)


@router.post("/lessons/{lesson_id}/versions", response_model=ls.VersionResult, responses=VERSIONED_ERRORS,
             operation_id="createLessonVersion")
def create_lesson_version(request: Request, lesson_id: ID, body: ls.VersionRequest, _csrf: CSRF) -> ls.VersionResult:
    return service(request).call("create_lesson_version", lesson_id=lesson_id, body=body)


@router.get("/lessons/{lesson_id}/versions/{version_id}", response_model=ls.Lesson, responses=READ_ERRORS,
            operation_id="getLessonVersion")
def get_lesson_version(request: Request, lesson_id: ID, version_id: ID) -> ls.Lesson:
    return service(request).call("get_lesson_version", lesson_id=lesson_id, version_id=version_id)


@router.put("/lessons/{lesson_id}/progress", response_model=ls.Lesson, responses=VERSIONED_ERRORS,
            operation_id="setLessonProgress")
def set_lesson_progress(request: Request, lesson_id: ID, body: ls.ProgressUpdate, _csrf: CSRF,
                        if_match: IF_MATCH) -> ls.Lesson:
    return service(request).call("set_lesson_progress", lesson_id=lesson_id, body=body,
                                 expected_version=version(if_match))


@router.get("/lessons/{lesson_id}/messages", response_model=ls.TutorMessageList, responses=READ_ERRORS,
            operation_id="listTutorMessages")
def list_tutor_messages(request: Request, lesson_id: ID) -> ls.TutorMessageList:
    return service(request).call("list_tutor_messages", lesson_id=lesson_id)


@router.post("/lessons/{lesson_id}/messages", response_model=ls.TurnAccepted, responses=CREATE_ERRORS,
             operation_id="askTutor")
def ask_tutor(request: Request, lesson_id: ID, body: ls.TutorTurn, _csrf: CSRF) -> ls.TurnAccepted:
    return service(request).call("ask_tutor", lesson_id=lesson_id, body=body)


@router.put("/lessons/{lesson_id}/messages/{message_id}", response_model=ls.TurnAccepted, responses=CREATE_ERRORS,
            operation_id="editTutorMessage")
def edit_tutor_message(request: Request, lesson_id: ID, message_id: ID, body: ls.TutorEdit,
                       _csrf: CSRF) -> ls.TurnAccepted:
    return service(request).call("edit_tutor_message", lesson_id=lesson_id, message_id=message_id, body=body)


@router.delete("/lessons/{lesson_id}/messages/{message_id}", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 409, 429, 503), operation_id="deleteTutorMessage")
def delete_tutor_message(request: Request, lesson_id: ID, message_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("delete_tutor_message", lesson_id=lesson_id, message_id=message_id)
    return RawResponse(status_code=204)


@router.delete("/lessons/{lesson_id}/history", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 429, 503), operation_id="clearLessonHistory")
def clear_lesson_history(request: Request, lesson_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("clear_lesson_history", lesson_id=lesson_id)
    return RawResponse(status_code=204)


@router.delete("/lessons/{lesson_id}", status_code=204, response_class=RawResponse,
               responses=errors(400, 401, 403, 404, 429, 503), operation_id="deleteLesson")
def delete_lesson(request: Request, lesson_id: ID, _csrf: CSRF) -> RawResponse:
    service(request).call("delete_lesson", lesson_id=lesson_id)
    return RawResponse(status_code=204)
