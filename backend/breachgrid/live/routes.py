"""The snapshot a screen starts from, and the stream that keeps it current."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from breachgrid.alerts.schemas import Alert
from breachgrid.alerts.service import active_alerts
from breachgrid.identity import service as identity
from breachgrid.identity.access import requires
from breachgrid.identity.rules import Permission, Role
from breachgrid.identity.service import Identity, Session
from breachgrid.incidents.service import Incident, open_incidents
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.twin import service as twin
from breachgrid.twin.service import Asset, Space

router = APIRouter(prefix="/api/v1")

HEARTBEAT = 5.0


class Person(BaseModel):
    id: str
    name: str
    role: Role


class State(BaseModel):
    cursor: str
    spaces: list[Space]
    assets: list[Asset]
    alerts: list[Alert]
    incidents: list[Incident]
    people: list[Person]


@router.get("/state", dependencies=[Depends(requires(Permission.VIEW))])
def get_state(request: Request) -> State:
    bus: EventBus = request.app.state.bus
    database: Database = request.app.state.database
    # The cursor is read first. A change saved in between arrives twice, which is harmless.
    cursor = bus.cursor
    with database.read() as connection:
        return State(
            cursor=cursor,
            spaces=twin.list_spaces(connection),
            assets=twin.list_assets(connection),
            alerts=active_alerts(connection),
            incidents=open_incidents(connection),
            people=[
                Person(id=user.id, name=user.name, role=user.role) for user in identity.people(connection)
            ],
        )


@router.get("/stream")
async def stream(
    request: Request,
    session: Annotated[Session, Depends(requires(Permission.VIEW))],
    after: Annotated[str, Query(max_length=64)],
) -> StreamingResponse:
    follow = follow_changes(request.app.state.bus, request.app.state.identity, session.token, after)
    return StreamingResponse(follow, media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


async def follow_changes(
    bus: EventBus, sessions: Identity, token: str, cursor: str, heartbeat: float = HEARTBEAT
) -> AsyncIterator[str]:
    with bus.listening() as published:
        while True:
            published.clear()
            events = bus.since(cursor)
            if events is None:
                yield "event: reset\ndata: {}\n\n"
                return
            for event in events:
                cursor = event.cursor
                yield f"id: {event.cursor}\nevent: {event.name}\ndata: {event.data}\n\n"
            if not events:
                yield "event: heartbeat\ndata: {}\n\n"
            try:
                await asyncio.wait_for(published.wait(), heartbeat)
            except TimeoutError:
                # An open screen is not activity, and signing out must also end its stream.
                if await run_in_threadpool(sessions.find_session, token, False) is None:
                    return
