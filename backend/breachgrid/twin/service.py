"""The building and the devices in it."""

from collections.abc import Collection, Iterable, Sequence
from ipaddress import ip_address
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, delete, insert, select, update

from breachgrid.audit import service as audit
from breachgrid.platform.clock import new_id, now, to_text
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.platform.problems import Problem
from breachgrid.twin.importing import DeviceRow, RowProblem, hostname_problem
from breachgrid.twin.rules import Area, free_spot, layout_problem
from breachgrid.twin.tables import assets, spaces

SpaceKind = Literal["building", "floor", "room"]
AssetKind = Literal["workstation", "server", "network", "printer", "camera", "iot"]


class Vector(BaseModel):
    x: float
    y: float
    z: float


class Position(Vector):
    x: float = Field(ge=0, le=1000)
    y: float = Field(ge=0, le=1000)
    z: float = Field(ge=0, le=1000)


class Size(Vector):
    x: float = Field(ge=1, le=1000)
    y: float = Field(ge=1, le=100)
    z: float = Field(ge=1, le=1000)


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
    owner: str | None,
    room_id: str | None,
) -> str:
    identifier = new_id()
    x, z = _spot(connection, room_id) if room_id else (0.0, 0.0)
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


class SpaceChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=80)
    position: Position | None = None
    size: Size | None = None


class NewSpace(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: SpaceKind
    parent_id: str | None = None
    name: str = Field(min_length=1, max_length=80)
    position: Position = Field(default_factory=lambda: Position(x=0, y=0, z=0))
    size: Size


class NewAsset(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    hostname: str
    ip: str | None = None
    kind: AssetKind
    criticality: int = Field(default=2, ge=1, le=4)
    owner: str | None = Field(default=None, max_length=80)
    room_id: str | None = None


def create_space(connection: Connection, new: NewSpace) -> Space:
    parent = _space(connection, new.parent_id) if new.parent_id else None
    needed = {"building": None, "floor": "building", "room": "floor"}[new.kind]
    if (parent.kind if parent else None) != needed:
        raise Problem(422, f"A {new.kind} must be {f'in a {needed}' if needed else 'at the top'}.")
    everything = list_spaces(connection)
    if new.kind == "building" and any(space.kind == "building" for space in everything):
        raise Problem(409, "There is a building already. Remove it first.")
    siblings = [space for space in everything if space.parent_id == new.parent_id]
    _check_name(new.name, siblings)
    x, y, z = 0.0, 0.0, 0.0
    if new.kind == "floor":
        y = max((space.position.y + space.size.y + 0.5 for space in siblings), default=0.0)
    if new.kind == "room" and parent:
        x, z = new.position.x, new.position.z
        _check_layout(parent.size, [*siblings, _as_space("", new.name, new.position, new.size)])
    size = (new.size.x, new.size.y, new.size.z)
    return _space(connection, add_space(connection, new.kind, new.name, new.parent_id, (x, y, z), size))


def change_space(connection: Connection, space_id: str, change: SpaceChange) -> Space:
    space = _space(connection, space_id)
    everything = list_spaces(connection)
    siblings = [other for other in everything if other.parent_id == space.parent_id and other.id != space_id]
    if change.name and change.name != space.name:
        _check_name(change.name, siblings)
    size = change.size or space.size
    position = change.position if change.position and space.kind == "room" else space.position
    if space.kind == "room":
        floor = next(other for other in everything if other.id == space.parent_id)
        _check_layout(floor.size, [*siblings, _as_space(space_id, change.name or space.name, position, size)])
    if space.kind == "floor":
        _check_layout(size, [other for other in everything if other.parent_id == space_id])
    connection.execute(
        update(spaces)
        .where(spaces.c.id == space_id)
        .values(
            name=change.name or space.name,
            x=position.x,
            z=position.z,
            width=size.x,
            height=size.y,
            depth=size.z,
        )
    )
    if space.kind == "room" and change.size:
        _keep_inside(connection, space_id, size)
    return _space(connection, space_id)


def delete_space(connection: Connection, space_id: str) -> Space:
    """Remove a space and everything inside it. Devices are kept without a room."""
    space = _space(connection, space_id)
    everything = list_spaces(connection)
    floors = [other.id for other in everything if other.parent_id == space_id and other.kind == "floor"]
    rooms = [
        other.id for other in everything if other.parent_id in {space_id, *floors} and other.kind == "room"
    ]
    for group in (rooms, floors, [space_id]):
        connection.execute(delete(spaces).where(spaces.c.id.in_(group)))
    return space


def create_asset(connection: Connection, new: NewAsset) -> Asset:
    if problem := hostname_problem(new.hostname):
        raise Problem(422, f"{problem.capitalize()}.")
    if new.ip:
        try:
            ip_address(new.ip)
        except ValueError:
            raise Problem(422, "That is not an IP address.") from None
    for column, value in ((assets.c.hostname, new.hostname), (assets.c.ip, new.ip)):
        if value and connection.execute(select(assets.c.id).where(column == value)).first():
            raise Problem(409, f"A device with {value} exists already.")
    values = (new.hostname, new.ip, new.kind, new.criticality, new.owner or None, new.room_id)
    asset_id = add_asset(connection, *values)
    return _asset(connection.execute(select(assets).where(assets.c.id == asset_id)).one())


def delete_assets(connection: Connection, asset_ids: Collection[str]) -> int:
    return connection.execute(delete(assets).where(assets.c.id.in_(asset_ids))).rowcount


def import_devices(connection: Connection, rows: Sequence[DeviceRow]) -> tuple[int, int, list[RowProblem]]:
    """Add or update devices. Returns added, updated and problems. Keep nothing if there are problems."""
    everything = list_spaces(connection)
    floors = {space.id: space.name.lower() for space in everything if space.kind == "floor"}
    rooms: dict[tuple[str, str], str] = {}
    by_name: dict[str, list[str]] = {}
    for space in everything:
        if space.kind == "room" and space.parent_id:
            rooms[floors[space.parent_id], space.name.lower()] = space.id
            by_name.setdefault(space.name.lower(), []).append(space.id)
    known = {row.hostname.lower(): row for row in connection.execute(select(assets))}
    in_file = {row.hostname.lower() for row in rows}
    addresses = {row.ip: name for name, row in known.items() if row.ip and name not in in_file}
    # Free the addresses first, so that two devices can swap theirs in one file.
    changing = [known[name].id for name in in_file & known.keys()]
    connection.execute(update(assets).where(assets.c.id.in_(changing)).values(ip=None))

    added, problems = 0, []
    for row in rows:
        room_id = None
        if row.room:
            matches = by_name.get(row.room.lower(), [])
            if row.floor:
                matches = [rooms[key]] if (key := (row.floor.lower(), row.room.lower())) in rooms else []
            if len(matches) != 1:
                reason = "is on more than one floor, so add the floor" if matches else "does not exist"
                problems.append(RowProblem(row.line, f"room {row.room!r} {reason}"))
                continue
            room_id = matches[0]
        if row.ip in addresses:
            problems.append(RowProblem(row.line, f"{row.ip} belongs to {addresses[row.ip]}"))
            continue
        kind = cast(AssetKind, row.kind)
        existing = known.get(row.hostname.lower())
        if existing is None:
            add_asset(connection, row.hostname, row.ip, kind, row.criticality, row.owner, room_id)
            added += 1
            continue
        values: dict[str, Any] = {
            "ip": row.ip,
            "kind": kind,
            "criticality": row.criticality,
            "owner": row.owner,
        }
        if room_id and room_id != existing.room_id:
            x, z = _spot(connection, room_id)
            values |= {"room_id": room_id, "x": x, "z": z}
        values |= {"version": existing.version + 1, "updated_at": to_text(now())}
        connection.execute(update(assets).where(assets.c.id == existing.id).values(**values))
    return added, len(rows) - added - len(problems), problems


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


def _space(connection: Connection, space_id: str) -> Space:
    for space in list_spaces(connection):
        if space.id == space_id:
            return space
    raise Problem(404, "This part of the building does not exist.")


def _as_space(space_id: str, name: str, position: Vector, size: Vector) -> Space:
    return Space(id=space_id, parent_id=None, kind="room", name=name, position=position, size=size)


def _check_name(name: str, siblings: Collection[Space]) -> None:
    if any(name.lower() == other.name.lower() for other in siblings):
        raise Problem(409, f"The name {name} is used already.")


def _check_layout(floor: Vector, rooms: Sequence[Space]) -> None:
    areas = {room.name: Area(room.position.x, room.position.z, room.size.x, room.size.z) for room in rooms}
    problem = layout_problem((floor.x, floor.z), areas)
    if problem:
        raise Problem(409, problem)


def _keep_inside(connection: Connection, room_id: str, size: Vector) -> None:
    """Move devices that would stand outside a room that became smaller."""
    inside = connection.execute(select(assets).where(assets.c.room_id == room_id)).all()
    taken = [(row.x, row.z) for row in inside if row.x <= size.x - 0.4 and row.z <= size.z - 0.4]
    for row in inside:
        if (row.x, row.z) not in taken:
            spot = free_spot(size.x, size.z, taken)
            taken.append(spot)
            connection.execute(update(assets).where(assets.c.id == row.id).values(x=spot[0], z=spot[1]))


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
