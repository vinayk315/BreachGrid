from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from breachgrid.identity.access import requires
from breachgrid.identity.rules import Permission
from breachgrid.identity.service import Session
from breachgrid.incidents.service import (
    Incident,
    IncidentChange,
    IncidentDetail,
    Incidents,
    IncidentStatus,
    NewIncident,
)

router = APIRouter(prefix="/api/v1/incidents")


def get_incidents(request: Request) -> Incidents:
    incidents: Incidents = request.app.state.incidents
    return incidents


Service = Annotated[Incidents, Depends(get_incidents)]
Handler = Annotated[Session, Depends(requires(Permission.HANDLE_ALERTS))]


@router.get("", dependencies=[Depends(requires(Permission.VIEW))])
def list_incidents(incidents: Service, status: IncidentStatus | None = None) -> list[Incident]:
    return incidents.recent(status)


@router.get("/{id}", dependencies=[Depends(requires(Permission.VIEW))])
def get_incident(id: UUID, incidents: Service) -> IncidentDetail:
    return incidents.detail(str(id))


@router.post("", status_code=201)
def open_incident(new: NewIncident, incidents: Service, session: Handler) -> Incident:
    return incidents.open(new, session.user.id)


@router.patch("/{id}")
def update_incident(id: UUID, change: IncidentChange, incidents: Service, session: Handler) -> Incident:
    return incidents.change(str(id), change, session.user.id)
