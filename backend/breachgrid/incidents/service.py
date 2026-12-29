"""Incidents: alerts that belong to one case."""

from collections import defaultdict
from collections.abc import Collection
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, delete, insert, select, update

from breachgrid.alerts.rules import CLOSED
from breachgrid.alerts.schemas import Alert
from breachgrid.alerts.service import REPEATED, get_many, require_handler
from breachgrid.audit import service as audit
from breachgrid.audit.schemas import AuditEntryOut
from breachgrid.incidents.tables import incident_alerts, incidents
from breachgrid.platform.clock import new_id, now, to_text
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.platform.problems import Problem

IncidentStatus = Literal["open", "closed"]


class Incident(BaseModel):
    id: str
    title: str
    status: IncidentStatus
    owner_id: str | None
    alert_ids: list[str]
    created_at: datetime
    closed_at: datetime | None
    version: int


class IncidentDetail(Incident):
    alerts: list[Alert]
    history: list[AuditEntryOut]


class NewIncident(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=120)
    alert_ids: list[str] = Field(min_length=1, max_length=100)


class IncidentChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    owner_id: str | None = None
    status: IncidentStatus | None = None
    note: str = Field(default="", max_length=2000)
    add_alerts: list[str] = Field(default=[], max_length=100)
    remove_alerts: list[str] = Field(default=[], max_length=100)


def open_incidents(connection: Connection) -> list[Incident]:
    return _find(connection, incidents.c.status == "open")


class Incidents:
    def __init__(self, database: Database, bus: EventBus) -> None:
        self._database = database
        self._bus = bus

    def recent(self, status: IncidentStatus | None) -> list[Incident]:
        with self._database.read() as connection:
            return _find(connection, *([incidents.c.status == status] if status else []))

    def detail(self, incident_id: str) -> IncidentDetail:
        with self._database.read() as connection:
            incident = _get(connection, incident_id)
            history = audit.history(connection, [incident_id, *incident.alert_ids], leave_out=REPEATED)
            alerts = get_many(connection, incident.alert_ids)
        entries = [AuditEntryOut.of(entry) for entry in history]
        return IncidentDetail(**incident.model_dump(), alerts=alerts, history=entries)

    def open(self, new: NewIncident, actor: str) -> Incident:
        incident_id = new_id()
        with self._bus.after_commit() as events, self._database.write() as connection:
            connection.execute(
                insert(incidents).values(
                    id=incident_id,
                    title=new.title,
                    status="open",
                    owner_id=actor,
                    created_at=to_text(now()),
                    version=1,
                )
            )
            self._add(connection, incident_id, new.alert_ids)
            detail = {"title": new.title, "alerts": len(set(new.alert_ids))}
            audit.record(connection, actor, "incident.opened", incident_id, detail)
            incident = _get(connection, incident_id)
            events.append(("incident.changed", incident.model_dump_json()))
        return incident

    def change(self, incident_id: str, change: IncidentChange, actor: str) -> Incident:
        sent = change.model_dump(include=change.model_fields_set - {"version"}, exclude_defaults=False)
        if not any(value or name == "owner_id" for name, value in sent.items()):
            raise Problem(422, "Nothing to change.")
        with self._bus.after_commit() as events, self._database.write() as connection:
            current = _get(connection, incident_id)
            if current.version != change.version:
                raise Problem(409, "Someone else changed this incident first. Check it and try again.")
            if current.status == "closed" and change.status != "open" and set(sent) != {"note"}:
                raise Problem(409, "Reopen the incident before changing it.")
            values: dict[str, Any] = {"version": current.version + 1}
            if change.title:
                values["title"] = change.title
            if "owner_id" in sent:
                if change.owner_id is not None:
                    require_handler(connection, change.owner_id)
                values["owner_id"] = change.owner_id
            if change.remove_alerts:
                self._remove(connection, incident_id, change.remove_alerts)
            self._add(connection, incident_id, change.add_alerts)
            if change.status and change.status != current.status:
                values |= self._move(connection, incident_id, change)
            connection.execute(update(incidents).where(incidents.c.id == incident_id).values(**values))
            audit.record(
                connection, actor, "incident.changed", incident_id, {k: v for k, v in sent.items() if v}
            )
            incident = _get(connection, incident_id)
            events.append(("incident.changed", incident.model_dump_json()))
        return incident

    def _move(self, connection: Connection, incident_id: str, change: IncidentChange) -> dict[str, Any]:
        if not change.note:
            raise Problem(422, "Add a note that explains why.")
        if change.status == "open":
            return {"status": "open", "closed_at": None}
        alerts = get_many(connection, _get(connection, incident_id).alert_ids)
        active = sum(alert.status not in CLOSED for alert in alerts)
        if active:
            raise Problem(409, f"Close its alerts first: {active} still active.")
        return {"status": "closed", "closed_at": to_text(now())}

    def _add(self, connection: Connection, incident_id: str, alert_ids: Collection[str]) -> None:
        wanted = set(alert_ids)
        if not wanted:
            return
        if len(get_many(connection, wanted)) != len(wanted):
            raise Problem(422, "One of these alerts does not exist.")
        taken = select(incident_alerts.c.alert_id).where(incident_alerts.c.alert_id.in_(wanted))
        if connection.execute(taken).first():
            raise Problem(409, "One of these alerts already belongs to an incident.")
        rows = [{"alert_id": alert_id, "incident_id": incident_id} for alert_id in wanted]
        connection.execute(insert(incident_alerts), rows)

    def _remove(self, connection: Connection, incident_id: str, alert_ids: Collection[str]) -> None:
        mine = incident_alerts.c.incident_id == incident_id
        connection.execute(delete(incident_alerts).where(mine, incident_alerts.c.alert_id.in_(alert_ids)))


def _find(connection: Connection, *conditions: Any) -> list[Incident]:
    rows = connection.execute(
        select(incidents).where(*conditions).order_by(incidents.c.id.desc()).limit(100)
    ).all()
    members: defaultdict[str, list[str]] = defaultdict(list)
    query = select(incident_alerts).where(incident_alerts.c.incident_id.in_([row.id for row in rows]))
    for link in connection.execute(query.order_by(incident_alerts.c.alert_id)):
        members[link.incident_id].append(link.alert_id)
    return [Incident.model_validate({**row._mapping, "alert_ids": members[row.id]}) for row in rows]


def _get(connection: Connection, incident_id: str) -> Incident:
    found = _find(connection, incidents.c.id == incident_id)
    if not found:
        raise Problem(404, "This incident does not exist.")
    return found[0]
