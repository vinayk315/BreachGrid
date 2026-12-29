from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from breachgrid.alerts.rules import Severity, Status
from breachgrid.alerts.schemas import Accepted, Alert, AlertChange, AlertDetail, AlertPage, NewAlert
from breachgrid.alerts.service import AlertFilter, Alerts, Source
from breachgrid.identity.access import requires
from breachgrid.identity.rules import Permission
from breachgrid.identity.service import Session
from breachgrid.platform.metrics import Metrics
from breachgrid.platform.problems import Problem

router = APIRouter(prefix="/api/v1")


def get_alerts(request: Request) -> Alerts:
    alerts: Alerts = request.app.state.alerts
    return alerts


def from_source(request: Request, alerts: Annotated[Alerts, Depends(get_alerts)]) -> Source:
    """Checks the source key, then the limit for that source."""
    metrics: Metrics = request.app.state.metrics
    scheme, _, key = request.headers.get("Authorization", "").partition(" ")
    source = alerts.find_source(key.strip()) if scheme.lower() == "bearer" and key.strip() else None
    if source is None:
        metrics.add("alerts_rejected_total", reason="key")
        raise Problem(401, "The source key is missing or wrong.", {"WWW-Authenticate": "Bearer"})
    wait = request.app.state.intake_limit.take(source.id)
    if wait:
        metrics.add("alerts_rejected_total", reason="limit")
        raise Problem(429, "Too many alerts from this source.", {"Retry-After": str(wait)})
    return source


@router.post("/ingest/alerts", status_code=202)
def ingest(
    new: NewAlert,
    request: Request,
    source: Annotated[Source, Depends(from_source)],
    alerts: Annotated[Alerts, Depends(get_alerts)],
) -> Accepted:
    metrics: Metrics = request.app.state.metrics
    with metrics.time("alert_intake_seconds"):
        accepted = alerts.accept(source, new)
    metrics.add("alerts_accepted_total")
    if not accepted.placed:
        metrics.add("alerts_unplaced_total")
    return accepted


@router.get("/alerts", dependencies=[Depends(requires(Permission.VIEW))])
def list_alerts(
    alerts: Annotated[Alerts, Depends(get_alerts)],
    status: Annotated[list[Status] | None, Query()] = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    room_id: UUID | None = None,
    unplaced: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    page: Annotated[str | None, Query(max_length=200)] = None,
) -> AlertPage:
    wanted = AlertFilter(status or (), severity or (), str(room_id) if room_id else None, unplaced)
    return alerts.search(wanted, limit, page)


@router.get("/alerts/{id}", dependencies=[Depends(requires(Permission.VIEW))])
def get_alert(id: UUID, alerts: Annotated[Alerts, Depends(get_alerts)]) -> AlertDetail:
    return alerts.detail(str(id))


@router.patch("/alerts/{id}")
def update_alert(
    id: UUID,
    change: AlertChange,
    session: Annotated[Session, Depends(requires(Permission.HANDLE_ALERTS))],
    alerts: Annotated[Alerts, Depends(get_alerts)],
) -> Alert:
    return alerts.change(str(id), change, session.user.id)
