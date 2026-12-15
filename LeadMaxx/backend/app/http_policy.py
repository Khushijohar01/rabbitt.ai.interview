"""Safe HTTP errors and correlation IDs for REST and the local health surface."""

import logging
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)

STATUS_CODES = {
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    422: "invalid_request",
    429: "rate_limited",
    502: "provider_error",
    503: "unavailable",
}


async def request_policy(request: Request, call_next):
    request.state.request_id = uuid4().hex
    try:
        response = await call_next(request)
    except Exception as error:
        logger.error(
            "request_failed request_id=%s error_type=%s",
            request.state.request_id,
            type(error).__name__,
        )
        status = 503 if isinstance(error, (OperationalError, InterfaceError)) else 500
        response = JSONResponse(
            error_body(request, status, "The service could not complete this request."),
            status_code=status,
        )
    response.headers["X-Request-ID"] = request.state.request_id
    if request.url.path.startswith(("/api/v1/", "/agent/v1/")):
        response.headers["Cache-Control"] = "no-store"
    return response


def error_body(
    request: Request, status: int, message: str, details: list | None = None
) -> dict:
    return {
        "code": STATUS_CODES.get(status, "request_failed"),
        "message": message,
        "detail": message,
        "request_id": request.state.request_id,
        "details": details or [],
    }


async def http_error(request: Request, error: HTTPException):
    message = (
        error.detail
        if isinstance(error.detail, str)
        else "The request could not be completed."
    )
    return JSONResponse(
        error_body(request, error.status_code, message),
        status_code=error.status_code,
        headers=error.headers,
    )


async def validation_error(request: Request, error: RequestValidationError):
    violations = [
        {
            "field": ".".join(
                str(part)
                for part in issue["loc"]
                if isinstance(part, str) and part.isidentifier()
            )[:80]
            if issue["type"] != "extra_forbidden"
            else "request",
            "type": issue["type"],
        }
        for issue in error.errors()[:20]
    ]
    return JSONResponse(
        error_body(request, 422, "Some request fields are invalid.", violations),
        status_code=422,
    )
