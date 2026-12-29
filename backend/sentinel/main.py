"""Builds the application from its modules."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from sentinel.audit import service as audit
from sentinel.identity import routes as identity_routes
from sentinel.identity.access import public, requires
from sentinel.identity.rules import Permission
from sentinel.identity.service import Identity
from sentinel.platform import problems
from sentinel.platform.database import Database
from sentinel.platform.middleware import RequestGuard
from sentinel.platform.settings import Settings


class AuditEntryOut(BaseModel):
    seq: int
    at: datetime
    actor: str
    action: str
    subject: str
    detail: dict[str, Any]


def create_app(settings: Settings, identity: Identity | None = None) -> FastAPI:
    database = Database(settings.database_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        database.close()

    # The contract in contracts/openapi.yaml is the documentation, so the generated pages are off.
    app = FastAPI(title="SENTINEL-X", openapi_url=None, lifespan=lifespan)
    app.state.identity = identity or Identity(database)
    problems.install(app)
    app.include_router(identity_routes.router)

    @app.get("/api/v1/audit", dependencies=[Depends(requires(Permission.READ_AUDIT))])
    def list_audit(
        before: Annotated[int | None, Query(ge=1)] = None, limit: Annotated[int, Query(ge=1, le=200)] = 50
    ) -> list[AuditEntryOut]:
        with database.read() as connection:
            entries = audit.recent(connection, limit, before)
        return [
            AuditEntryOut(
                seq=entry.seq,
                at=datetime.fromisoformat(entry.at),
                actor=entry.actor,
                action=entry.action,
                subject=entry.subject,
                detail=json.loads(entry.detail),
            )
            for entry in entries
        ]

    @app.get("/health/live", dependencies=[Depends(public)])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", dependencies=[Depends(public)])
    def ready(_: Request) -> JSONResponse:
        try:
            is_ready = database.is_ready()
        except SQLAlchemyError:
            is_ready = False
        return JSONResponse({"status": "ok" if is_ready else "unavailable"}, 200 if is_ready else 503)

    if (settings.web_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts, www_redirect=False)
    app.add_middleware(RequestGuard)
    return app
