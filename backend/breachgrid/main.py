"""Builds the application from its modules."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from breachgrid.alerts import routes as alert_routes
from breachgrid.alerts.service import Alerts
from breachgrid.assistant import routes as assistant_routes
from breachgrid.assistant.providers import provider_from
from breachgrid.assistant.service import Assistant
from breachgrid.audit import service as audit
from breachgrid.audit.schemas import AuditEntryOut
from breachgrid.demo import Demo
from breachgrid.demo import router as demo_router
from breachgrid.editor import router as editor_router
from breachgrid.identity import routes as identity_routes
from breachgrid.identity.access import public, requires
from breachgrid.identity.rules import Permission
from breachgrid.identity.service import Identity
from breachgrid.identity.sso import CompanySignIn
from breachgrid.incidents import routes as incident_routes
from breachgrid.incidents.service import Incidents
from breachgrid.live import routes as live_routes
from breachgrid.platform import problems
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.platform.limits import AttemptLimiter
from breachgrid.platform.metrics import Metrics
from breachgrid.platform.middleware import RequestGuard
from breachgrid.platform.settings import Settings
from breachgrid.twin import routes as twin_routes
from breachgrid.twin.service import Twin

log = logging.getLogger("breachgrid.main")


async def keep_clean(alerts: Alerts, stopping: asyncio.Event) -> None:
    while not stopping.is_set():
        try:
            await run_in_threadpool(alerts.clean_up)
        except SQLAlchemyError:
            log.exception("clean-up failed and will be tried again in an hour")
        with suppress(TimeoutError):
            await asyncio.wait_for(stopping.wait(), 60 * 60)


def open_database(settings: Settings) -> Database:
    return Database(settings.database_path, settings.database_url.get_secret_value())


def create_app(settings: Settings, identity: Identity | None = None) -> FastAPI:
    database = open_database(settings)
    bus = EventBus()
    alerts = Alerts(database, bus)
    demo = Demo(database, bus, alerts)
    metrics = Metrics()
    metrics.gauge("open_streams", lambda: bus.listeners)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        stopping = asyncio.Event()
        cleaning = asyncio.create_task(keep_clean(alerts, stopping))
        yield
        stopping.set()
        await cleaning
        await run_in_threadpool(demo.stop)
        database.close()

    # The contract in contracts/openapi.yaml is the documentation, so the generated pages are off.
    app = FastAPI(title="BreachGrid", openapi_url=None, lifespan=lifespan)
    app.state.identity = identity or Identity(database)
    app.state.database = database
    app.state.bus = bus
    app.state.alerts = alerts
    app.state.twin = Twin(database, bus)
    app.state.password_sign_in = settings.password_sign_in
    app.state.sso = CompanySignIn(settings) if settings.sso_issuer else None
    app.state.incidents = Incidents(database, bus)
    app.state.assistant = Assistant(database, alerts, provider_from(settings))
    app.state.demo = demo
    app.state.metrics = metrics
    app.state.intake_limit = AttemptLimiter(limit=3000, window=10)  # per source: three times the Q3 burst
    problems.install(app)
    for module in (
        identity_routes,
        live_routes,
        twin_routes,
        alert_routes,
        incident_routes,
        assistant_routes,
    ):
        app.include_router(module.router)
    app.include_router(demo_router)
    app.include_router(editor_router)

    @app.get("/api/v1/audit", dependencies=[Depends(requires(Permission.READ_AUDIT))])
    def list_audit(
        before: Annotated[int | None, Query(ge=1)] = None, limit: Annotated[int, Query(ge=1, le=200)] = 50
    ) -> list[AuditEntryOut]:
        with database.read() as connection:
            entries = audit.recent(connection, limit, before)
        return [AuditEntryOut.of(entry) for entry in entries]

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
    app.add_middleware(RequestGuard, https_only=settings.behind_tls)
    return app
