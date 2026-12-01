"""Error codes, the error body and the central handler. See docs/reference/api.md."""

from enum import StrEnum
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger


class ErrorCode(StrEnum):
    INVALID_REPOSITORY_URL = "invalid_repository_url"
    REPOSITORY_UNAVAILABLE = "repository_unavailable"
    REF_NOT_FOUND = "ref_not_found"
    SOURCE_FETCH_FAILED = "source_fetch_failed"
    SOURCE_RATE_LIMITED = "source_rate_limited"
    INVALID_ARCHIVE = "invalid_archive"
    UNSAFE_ARCHIVE = "unsafe_archive"
    LIMIT_EXCEEDED = "limit_exceeded"
    NO_INDEXABLE_FILES = "no_indexable_files"
    INDEXING_FAILED = "indexing_failed"
    INDEXING_INTERRUPTED = "indexing_interrupted"
    DUPLICATE_REPOSITORY = "duplicate_repository"
    ANSWER_SERVICE_UNAVAILABLE = "answer_service_unavailable"
    SEARCH_SERVICE_UNAVAILABLE = "search_service_unavailable"
    NOT_CONFIGURED = "not_configured"
    QUESTION_INVALID = "question_invalid"
    INVALID_RETRY = "invalid_retry"
    UNKNOWN_ENDPOINT = "unknown_endpoint"
    REPOSITORY_NOT_READY = "repository_not_ready"
    NOT_FOUND = "not_found"
    JOB_IN_PROGRESS = "job_in_progress"
    MODEL_REFUSED = "model_refused"
    REPOSITORY_CHANGED = "repository_changed"
    INVALID_REQUEST = "invalid_request"
    FORBIDDEN_REQUEST = "forbidden_request"
    INTERNAL_ERROR = "internal_error"


# HTTP status and default message. Job and stream errors keep a status for completeness.
_ERRORS: dict[ErrorCode, tuple[int, str]] = {
    ErrorCode.INVALID_REPOSITORY_URL: (422, "That is not a supported GitHub repository link."),
    ErrorCode.REPOSITORY_UNAVAILABLE: (404, "The repository was not found or is not public."),
    ErrorCode.REF_NOT_FOUND: (404, "That branch, tag or commit was not found."),
    ErrorCode.SOURCE_FETCH_FAILED: (502, "The repository could not be downloaded. Try again."),
    ErrorCode.SOURCE_RATE_LIMITED: (429, "GitHub is limiting requests. Try again later."),
    ErrorCode.INVALID_ARCHIVE: (400, "The file is not a readable ZIP archive."),
    ErrorCode.UNSAFE_ARCHIVE: (400, "The archive contains unsafe entries and was rejected."),
    ErrorCode.LIMIT_EXCEEDED: (413, "The repository exceeds a size or file limit."),
    ErrorCode.NO_INDEXABLE_FILES: (422, "No files could be indexed."),
    ErrorCode.INDEXING_FAILED: (500, "Indexing failed. You can try again."),
    ErrorCode.INDEXING_INTERRUPTED: (500, "Indexing was interrupted. You can try again."),
    ErrorCode.DUPLICATE_REPOSITORY: (409, "This repository has already been added."),
    ErrorCode.ANSWER_SERVICE_UNAVAILABLE: (503, "The answer service is unavailable."),
    ErrorCode.SEARCH_SERVICE_UNAVAILABLE: (503, "The search service is unavailable."),
    ErrorCode.NOT_CONFIGURED: (503, "A required setting is missing or not signed in."),
    ErrorCode.QUESTION_INVALID: (422, "The question is empty or too long."),
    ErrorCode.INVALID_RETRY: (422, "Only a stopped or failed question can be retried."),
    ErrorCode.UNKNOWN_ENDPOINT: (422, "That endpoint is not in this repository."),
    ErrorCode.REPOSITORY_NOT_READY: (409, "The repository is not ready yet."),
    ErrorCode.NOT_FOUND: (404, "Not found."),
    ErrorCode.JOB_IN_PROGRESS: (409, "Indexing is already running for this repository."),
    ErrorCode.MODEL_REFUSED: (502, "The model declined to answer."),
    ErrorCode.REPOSITORY_CHANGED: (409, "The repository changed while answering."),
    ErrorCode.INVALID_REQUEST: (422, "The request is not valid."),
    ErrorCode.FORBIDDEN_REQUEST: (403, "The request was refused."),
    ErrorCode.INTERNAL_ERROR: (500, "Something went wrong. Quote the reference when reporting."),
}


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str
    details: dict[str, str | int] = Field(default_factory=dict)
    trace_id: str


class AppError(Exception):
    """An expected failure that is safe to show to the user."""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        *,
        details: dict[str, str | int] | None = None,
        status: int | None = None,
    ) -> None:
        default_status, default_message = _ERRORS[code]
        self.code = code
        self.message = message or default_message
        self.details = details or {}
        self.status = status or default_status
        super().__init__(self.message)


def ensure_trace_id(scope: Scope) -> str:
    """Return the request's trace id, creating it on first use."""

    state: dict[str, object] = scope.setdefault("state", {})
    trace_id = state.get("trace_id")
    if not isinstance(trace_id, str):
        trace_id = uuid4().hex
        state["trace_id"] = trace_id
    return trace_id


def error_response(
    error: AppError, trace_id: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = ErrorBody(
        code=error.code, message=error.message, details=error.details, trace_id=trace_id
    )
    return JSONResponse(body.model_dump(mode="json"), status_code=error.status, headers=headers)


class TraceMiddleware:
    """Give each request a trace id and turn unexpected errors into `internal_error`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        trace_id = ensure_trace_id(scope)
        started = False

        async def track(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        with structlog.contextvars.bound_contextvars(trace_id=trace_id):
            try:
                await self.app(scope, receive, track)
            except Exception:
                get_logger(__name__).error("request.failed", path=scope["path"], exc_info=True)
                if started:
                    raise
                response = error_response(AppError(ErrorCode.INTERNAL_ERROR), trace_id)
                await response(scope, receive, send)


async def _handle_app_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, AppError)  # noqa: S101 - narrows the type for the checker
    return error_response(error, ensure_trace_id(request.scope))


async def _handle_validation_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)  # noqa: S101 - narrows the type
    # Only the location is returned: the rejected input may be private.
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    failure = AppError(ErrorCode.INVALID_REQUEST, details={"field": field})
    return error_response(failure, ensure_trace_id(request.scope))


async def _handle_http_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # noqa: S101 - narrows the type
    if error.status_code == 404:
        code = ErrorCode.NOT_FOUND
    elif error.status_code < 500:
        code = ErrorCode.INVALID_REQUEST
    else:
        code = ErrorCode.INTERNAL_ERROR
    failure = AppError(code, status=error.status_code)
    headers = dict(error.headers) if error.headers else None
    return error_response(failure, ensure_trace_id(request.scope), headers)


def install_error_handling(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(HTTPException, _handle_http_error)
    app.add_middleware(TraceMiddleware)
