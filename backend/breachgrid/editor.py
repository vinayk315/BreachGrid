"""Changing the building: spaces, devices and importing. Administrators only."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection

from breachgrid.alerts.service import place_unplaced
from breachgrid.audit import service as audit
from breachgrid.demo import DEVICES, SAMPLE_BUILDING, Demo
from breachgrid.identity.access import requires
from breachgrid.identity.rules import Permission
from breachgrid.identity.service import Session
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.platform.problems import Problem
from breachgrid.twin import service as twin
from breachgrid.twin.importing import read_devices
from breachgrid.twin.service import Asset, NewAsset, NewSpace, Space, SpaceChange

router = APIRouter(prefix="/api/v1")
Admin = Annotated[Session, Depends(requires(Permission.EDIT_ASSETS))]


class AssetImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv: str = Field(max_length=900_000)
    apply: bool


class ProblemOut(BaseModel):
    line: int
    problem: str


class ImportResult(BaseModel):
    added: int
    updated: int
    problems: list[ProblemOut]
    applied: bool


class CheckOnly(Exception):
    """Undoes the transaction of an import that must not be saved."""


@contextmanager
def editing(request: Request) -> Iterator[Connection]:
    """One change to the building. Open screens load it again afterwards."""
    bus: EventBus = request.app.state.bus
    database: Database = request.app.state.database
    with bus.after_commit() as events, database.write() as connection:
        yield connection
        events.append(("reset", "{}"))


@router.post("/spaces", status_code=201)
def add_space(new: NewSpace, request: Request, session: Admin) -> Space:
    with editing(request) as connection:
        space = twin.create_space(connection, new)
        audit.record(
            connection, session.user.id, "space.added", space.id, {"kind": space.kind, "name": space.name}
        )
    return space


@router.patch("/spaces/{id}")
def update_space(id: UUID, change: SpaceChange, request: Request, session: Admin) -> Space:
    sent = change.model_dump(exclude_none=True)
    if not sent:
        raise Problem(422, "Nothing to change.")
    with editing(request) as connection:
        space = twin.change_space(connection, str(id), change)
        audit.record(connection, session.user.id, "space.changed", space.id, sent)
    return space


@router.delete("/spaces/{id}", status_code=204)
def delete_space(id: UUID, request: Request, session: Admin) -> None:
    if str(id) == SAMPLE_BUILDING:
        demo: Demo = request.app.state.demo
        demo.end()
    with editing(request) as connection:
        space = twin.delete_space(connection, str(id))
        if space.id == SAMPLE_BUILDING:
            samples = {name for name, *_ in DEVICES}
            twin.delete_assets(
                connection, [a.id for a in twin.list_assets(connection) if a.hostname in samples]
            )
        audit.record(
            connection, session.user.id, "space.removed", space.id, {"kind": space.kind, "name": space.name}
        )


@router.post("/assets", status_code=201)
def add_asset(new: NewAsset, request: Request, session: Admin) -> Asset:
    with editing(request) as connection:
        asset = twin.create_asset(connection, new)
        audit.record(connection, session.user.id, "asset.added", asset.id, {"hostname": asset.hostname})
        place_unplaced(connection)
    return asset


@router.delete("/assets/{id}", status_code=204)
def delete_asset(id: UUID, request: Request, session: Admin) -> None:
    with editing(request) as connection:
        if not twin.delete_assets(connection, [str(id)]):
            raise Problem(404, "This device does not exist.")
        audit.record(connection, session.user.id, "asset.removed", str(id))


@router.post("/assets/import")
def import_assets(body: AssetImport, request: Request, session: Admin) -> ImportResult:
    rows, unreadable = read_devices(body.csv)
    result = ImportResult(added=0, updated=0, problems=[], applied=False)
    try:
        with editing(request) as connection:
            added, updated, unusable = twin.import_devices(connection, rows)
            problems = sorted([*unreadable, *unusable], key=lambda problem: problem.line)
            result.added, result.updated = added, updated
            result.problems = [ProblemOut(line=p.line, problem=p.problem) for p in problems[:200]]
            if problems or not body.apply:
                raise CheckOnly
            place_unplaced(connection)
            detail = {"added": added, "updated": updated}
            audit.record(connection, session.user.id, "asset.imported", "assets", detail)
            result.applied = True
    except CheckOnly:
        pass
    return result
