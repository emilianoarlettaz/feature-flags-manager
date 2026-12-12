"""Maps domain and validation errors to one consistent JSON error envelope."""

from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.adapters.http.schemas import ErrorBody, ErrorDetail, FlagRead
from app.domain.errors import (
    DomainError,
    EnvironmentNotFound,
    FlagAlreadyExists,
    FlagNotFound,
    VersionConflict,
)
from app.observability import request_id_var

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    FlagNotFound: status.HTTP_404_NOT_FOUND,
    EnvironmentNotFound: status.HTTP_404_NOT_FOUND,
    FlagAlreadyExists: status.HTTP_409_CONFLICT,
    VersionConflict: status.HTTP_409_CONFLICT,
}


def error_response(
    status_code: int, code: str, message: str, details: dict[str, Any] | None = None
) -> JSONResponse:
    body = ErrorBody(
        error=ErrorDetail(
            code=code, message=message, details=details or {}, request_id=request_id_var.get()
        )
    )
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


async def _domain_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)  # noqa: S101
    details: dict[str, Any] = {}
    if isinstance(exc, VersionConflict):
        details["current"] = FlagRead.from_domain(exc.current).model_dump(mode="json")
    status_code = _STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
    return error_response(status_code, exc.code, str(exc), details)


_LOCATIONS = {"body", "path", "query", "header", "cookie"}


def _field_name(loc: Sequence[Any]) -> str:
    """("body", "key") -> "key"; ("body", 0) for malformed JSON, or ("body",) -> "body"."""
    last = loc[-1] if loc else "body"
    return last if isinstance(last, str) and last not in _LOCATIONS else "body"


async def _validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    fields: dict[str, str] = {}
    for err in exc.errors():
        fields.setdefault(_field_name(err.get("loc", ())), err.get("msg", "Invalid value"))
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "validation_error",
        "The request is invalid.",
        {"fields": fields},
    )


async def _http_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    code = "not_found" if exc.status_code == 404 else "http_error"
    return error_response(exc.status_code, code, str(exc.detail))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
