"""The building and the devices in it."""

from collections.abc import Iterable
from ipaddress import ip_address
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, insert, select, update

from sentinel.audit import service as audit
from sentinel.platform.clock import new_id, now, to_text
from sentinel.platform.database import Database
from sentinel.platform.events import EventBus
from sentinel.platform.problems import Problem
from sentinel.twin.rules import free_spot
from sentinel.twin.tables import assets, spaces

SpaceKind = Literal["building", "floor", "room"]
AssetKind = Literal["workstation", "server", "network", "printer", "camera", "iot"]


class Vector(BaseModel):
    x: float
    y: float
    z: float


class Space(BaseModel):
    id: str
    parent_id: str | None
    kind: SpaceKind
    name: str
    position: Vector
    size: Vector


class Asset(BaseModel):
    id: str
    room_id: str | None
    hostname: str
    ip: str | None
    kind: AssetKind
    criticality: int
    owner: str | None
    position: Vector
    version: int


class AssetChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    room_id: str | None = None
    owner: str | None = Field(default=None, max_length=80)
    criticality: int = Field(default=2, ge=1, le=4)


def list_spaces(connection: Connection) -> list[Space]:
    return [
        Space(
            id=row.id,
            parent_id=row.parent_id,
            kind=row.kind,
            name=row.name,
            position=Vector(x=row.x, y=row.y, z=row.z),
            size=Vector(x=row.width, y=row.height, z=row.depth),
        )
        for row in connection.execute(select(spaces).order_by(spaces.c.y, spaces.c.id))
    ]


def list_assets(connection: Connection) -> list[Asset]:
    return [_asset(row) for row in connection.execute(select(assets).order_by(assets.c.hostname))]


def find_asset(connection: Connection, host: str) -> str | None:
    """The device with this host name, otherwise the one with this IP address."""
    found = connection.execute(select(assets.c.id).where(assets.c.hostname == host)).scalar_one_or_none()
    if found is None:
        try:
            address = str(ip_address(host))
        except ValueError:
            return None
        found = connection.execute(select(assets.c.id).where(assets.c.ip == address)).scalar_one_or_none()
    return found


def assets_in(connection: Connection, room_id: str) -> list[str]:
    return list(connection.execute(select(assets.c.id).where(assets.c.room_id == room_id)).scalars())


def add_space(
    connection: Connection,
    kind: SpaceKind,
    name: str,
    parent: str | None,
    position: tuple[float, float, float],
    size: tuple[float, float, float],
    space_id: str | None = None,
) -> str:
    identifier = space_id or new_id()
    (x, y, z), (width, height, depth) = position, size
    values = {"x": x, "y": y, "z": z, "width": width, "height": height, "depth": depth}
    connection.execute(insert(spaces).values(id=identifier, parent_id=parent, kind=kind, name=name, **values))
    return identifier


def add_asset(
    connection: Connection,
    hostname: str,
    ip: str | None,
    kind: AssetKind,
    criticality: int,
    owner: str,
    room_id: str,
) -> str:
    identifier = new_id()
    x, z = _spot(connection, room_id)
    connection.execute(
        insert(assets).values(
            id=identifier,
            room_id=room_id,
            hostname=hostname,
            ip=str(ip_address(ip)) if ip else None,
            kind=kind,
            criticality=criticality,
            owner=owner,
            x=x,
            z=z,
            version=1,
            updated_at=to_text(now()),
        )
    )
    return identifier


class Twin:
    def __init__(self, database: Database, bus: EventBus) -> None:
        self._database = database
        self._bus = bus

    def update_asset(self, asset_id: str, change: AssetChange, actor: str) -> Asset:
        sent = change.model_dump(include=change.model_fields_set - {"version"})
        if not sent:
            raise Problem(422, "Nothing to change.")
        with self._bus.after_commit() as events, self._database.write() as connection:
            row = connection.execute(select(assets).where(assets.c.id == asset_id)).one_or_none()
            if row is None:
                raise Problem(404, "This device does not exist.")
            if row.version != change.version:
                raise Problem(409, "Someone else changed this device first. Check it and try again.")
            values: dict[str, Any] = dict(sent)
            if sent.get("room_id") and sent["room_id"] != row.room_id:
                values["x"], values["z"] = _spot(connection, sent["room_id"])
            values |= {"version": row.version + 1, "updated_at": to_text(now())}
            connection.execute(update(assets).where(assets.c.id == asset_id).values(**values))
            audit.record(connection, actor, "asset.changed", asset_id, sent)
            changed = _asset(connection.execute(select(assets).where(assets.c.id == asset_id)).one())
            events.append(("asset.changed", changed.model_dump_json()))
        return changed


def _spot(connection: Connection, room_id: str) -> tuple[float, float]:
    room = connection.execute(
        select(spaces).where(spaces.c.id == room_id, spaces.c.kind == "room")
    ).one_or_none()
    if room is None:
        raise Problem(422, "This room does not exist.")
    others: Iterable[Any] = connection.execute(
        select(assets.c.x, assets.c.z).where(assets.c.room_id == room_id)
    )
    return free_spot(room.width, room.depth, [(other.x, other.z) for other in others])


def _asset(row: Any) -> Asset:
    return Asset(
        id=row.id,
        room_id=row.room_id,
        hostname=row.hostname,
        ip=row.ip,
        kind=row.kind,
        criticality=row.criticality,
        owner=row.owner,
        position=Vector(x=row.x, y=0, z=row.z),
        version=row.version,
    )
