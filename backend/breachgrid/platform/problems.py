"""Errors as RFC 9457 problem details. Responses never repeat what the caller sent."""

import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError
from starlette.exceptions import HTTPException

from breachgrid.platform.logs import request_id

log = logging.getLogger("breachgrid.errors")


class Problem(Exception):
    def __init__(self, status: int, detail: str = "", headers: Mapping[str, str] | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.headers = headers


def problem_response(status: int, detail: str = "", headers: Mapping[str, str] | None = None) -> JSONResponse:
    body: dict[str, object] = {
        "type": "about:blank",
        "title": HTTPStatus(status).phrase,
        "status": status,
        "request_id": request_id.get(),
    }
    if detail:
        body["detail"] = detail
    return JSONResponse(body, status, dict(headers or {}), media_type="application/problem+json")


def install(app: FastAPI) -> None:
    @app.exception_handler(Problem)
    async def on_problem(_: Request, error: Problem) -> JSONResponse:
        return problem_response(error.status, error.detail, error.headers)

    @app.exception_handler(HTTPException)
    async def on_http(_: Request, error: HTTPException) -> JSONResponse:
        return problem_response(error.status_code, headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def on_invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # Pydantic errors contain the rejected input, which can be a password. Report the place and rule only.
        parts = [f"{'.'.join(str(step) for step in item['loc'])}: {item['type']}" for item in error.errors()]
        return problem_response(422, "; ".join(parts[:10]))

    @app.exception_handler(DataError)
    async def on_unstorable(_: Request, error: DataError) -> JSONResponse:
        log.warning("value refused by the database", extra={"fields": {"cause": type(error.orig).__name__}})
        return problem_response(422, "A value cannot be stored.")

    @app.exception_handler(OperationalError)
    async def on_database(_: Request, error: OperationalError) -> JSONResponse:
        log.error("database unavailable", extra={"fields": {"cause": type(error.orig).__name__}})
        return problem_response(
            503, "The database is not available. Try again shortly.", {"Retry-After": "5"}
        )
