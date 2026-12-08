"""Every error leaves the API in one shape: {"code", "message", "errors", "requestId"}."""
import logging

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

logger = logging.getLogger("wiremit")


# Pydantic's own words ("Input should be a valid decimal") are for programmers. These are for whoever reads the message.
_PLAIN_WORDS = {
    "missing": "is required",
    "decimal_type": "must be a number",
    "decimal_parsing": "must be a number",
    "finite_number": "must be a number",
    "int_type": "must be a whole number",
    "int_parsing": "must be a whole number",
    "extra_forbidden": "is not a field you can set",
    "string_pattern_mismatch": "does not look right",
}


class ApiError(Exception):
    """Raise this to answer with a clear error."""

    def __init__(self, status: int, code: str, message: str, headers: dict | None = None):
        self.status, self.code, self.message, self.headers = status, code, message, headers


def respond(request: Request, status: int, code: str, message: str, errors: dict | None = None, headers=None) -> JSONResponse:
    body = {"code": code, "message": message, "errors": errors or {}, "requestId": request.state.request_id}
    return JSONResponse(body, status_code=status, headers=headers)


async def _api_error(request: Request, exc: ApiError):
    return respond(request, exc.status, exc.code, exc.message, headers=exc.headers)


async def _invalid_input(request: Request, exc: RequestValidationError):
    """FastAPI answers 422 for invalid input; the brief asks for 400 and a clear message."""
    errors = {}
    for error in exc.errors():
        if error["type"] == "json_invalid":
            errors["body"] = "The request body is not valid JSON"
            continue
        # loc is e.g. ("body", "amount"); a missing body is just ("body",)
        field = ".".join(str(part) for part in error["loc"][1:]) or "body"
        if error["type"] in ("string_too_short", "string_too_long"):
            most, limit = ("at least", "min_length") if error["type"] == "string_too_short" else ("at most", "max_length")
            errors[field] = f"must be {most} {error['ctx'][limit]} characters"
            continue
        errors[field] = _PLAIN_WORDS.get(error["type"], error["msg"].removeprefix("Value error, "))
    message = "; ".join(text if field == "body" else f"{field}: {text}" for field, text in errors.items())
    return respond(request, 400, "invalid_input", message, errors)


async def _http_error(request: Request, exc: HTTPException):
    codes = {404: "not_found", 405: "method_not_allowed"}
    # Starlette reports an unreadable body as a 400 HTTPException; everything else keeps its own status.
    return respond(request, exc.status_code, codes.get(exc.status_code, "error"), str(exc.detail), headers=exc.headers)


async def _database_down(request: Request, exc: psycopg.OperationalError):
    logger.error("database unavailable: %s", exc)
    return respond(request, 503, "unavailable", "The service is temporarily unavailable. Please try again.", headers={"Retry-After": "5"})


def unexpected(request: Request) -> JSONResponse:
    """For a bug in our code. The middleware logs the details; the caller never sees them."""
    return respond(request, 500, "server_error", "Something went wrong on our side. Please try again.")


def install(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _invalid_input)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(psycopg.OperationalError, _database_down)
