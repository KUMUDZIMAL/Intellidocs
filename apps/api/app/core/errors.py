"""RFC 7807 problem+json error handling."""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger(__name__)

PROBLEM_CONTENT_TYPE = "application/problem+json"


class ProblemDetail(BaseModel):
    """RFC 7807 problem detail body."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    code: str | None = None


class AppError(Exception):
    """Domain error that maps cleanly onto a problem response."""

    def __init__(
        self,
        *,
        status_code: int,
        title: str,
        detail: str | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(detail or title)
        self.status_code = status_code
        self.title = title
        self.detail = detail
        self.code = code


def _problem_response(
    request: Request,
    *,
    status_code: int,
    title: str,
    detail: str | None,
    code: str | None,
    problem_type: str = "about:blank",
) -> JSONResponse:
    body = ProblemDetail(
        type=problem_type,
        title=title,
        status=status_code,
        detail=detail,
        instance=str(request.url.path),
        code=code,
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(exclude_none=True),
        media_type=PROBLEM_CONTENT_TYPE,
    )


async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else None
    return _problem_response(
        request,
        status_code=exc.status_code,
        title="Request failed",
        detail=detail,
        code=None,
    )


async def _validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors: list[dict[str, Any]] = [
        {"loc": list(error.get("loc", ())), "msg": error.get("msg", ""), "type": error.get("type")}
        for error in exc.errors()
    ]
    return _problem_response_with_errors(request, errors)


def _problem_response_with_errors(request: Request, errors: list[dict[str, Any]]) -> JSONResponse:
    body = ProblemDetail(
        type="about:blank",
        title="Validation error",
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=f"{len(errors)} validation error(s)",
        instance=str(request.url.path),
        code="validation_error",
    ).model_dump(exclude_none=True)
    body["errors"] = errors
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=body,
        media_type=PROBLEM_CONTENT_TYPE,
    )


async def _app_exception_handler(request: Request, exc: AppError) -> JSONResponse:
    return _problem_response(
        request,
        status_code=exc.status_code,
        title=exc.title,
        detail=exc.detail,
        code=exc.code,
    )


async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_exception", path=request.url.path)
    return _problem_response(
        request,
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        title="Internal server error",
        detail=None,
        code="internal_error",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach problem+json handlers to the app."""
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(AppError, _app_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _unhandled_exception_handler)
