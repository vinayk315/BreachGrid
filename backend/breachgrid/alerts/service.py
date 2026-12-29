"""Alert intake, grouping and lifecycle."""

import base64
import hashlib
import json
import secrets
from collections.abc import Collection
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import Connection, delete, func, insert, select, text, tuple_, update

from breachgrid.alerts.rules import CLOSED, Severity, Status, may_move, needs_note, worst
from breachgrid.alerts.schemas import (
    Accepted,
    Alert,
    AlertChange,
    AlertDetail,
    AlertPage,
    NewAlert,
)
from breachgrid.alerts.tables import alerts, deliveries, sources
from breachgrid.audit import service as audit
from breachgrid.audit.schemas import AuditEntryOut
from breachgrid.identity import service as identity
from breachgrid.identity.rules import Permission, allowed
from breachgrid.platform.clock import new_id, now, to_text
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.platform.problems import Problem
from breachgrid.twin import service as twin

KEEP_DELIVERIES = timedelta(days=7)
KEEP_CLOSED = timedelta(days=180)
REPEATED = "alert.repeated"
# Written out, not as parameters: SQLite uses its index of active alerts only when it sees this exact text.
_IS_ACTIVE = text("alerts.status IN ('open','acknowledged','in_progress')")
_PUBLIC = [column for column in alerts.c if column.name not in {"source_id", "evidence", "closed_at"}]


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    disabled: bool


class SourceError(Exception):
    """A source-management request that cannot be carried out."""


@dataclass(frozen=True)
class AlertFilter:
    status: Collection[Status] = ()
    severity: Collection[Severity] = ()
    room_id: str | None = None
    unplaced: bool | None = None


def active_alerts(connection: Connection) -> list[Alert]:
    rows = connection.execute(select(*_PUBLIC).where(_IS_ACTIVE).order_by(alerts.c.id))
    return [_alert(row) for row in rows]


def get_many(connection: Connection, alert_ids: Collection[str]) -> list[Alert]:
    query = select(*_PUBLIC).where(alerts.c.id.in_(alert_ids)).order_by(alerts.c.first_seen_at, alerts.c.id)
    return [_alert(row) for row in connection.execute(query)]


def place_unplaced(connection: Connection) -> int:
    """Match active alerts again, after devices were added. Returns how many found their device."""
    waiting = select(alerts.c.id, alerts.c.reported_host).where(alerts.c.asset_id.is_(None), _IS_ACTIVE)
    placed = 0
    for row in connection.execute(waiting).all():
        asset_id = twin.find_asset(connection, row.reported_host)
        if asset_id:
            change = {"asset_id": asset_id, "version": alerts.c.version + 1}
            connection.execute(update(alerts).where(alerts.c.id == row.id).values(change))
            audit.record(connection, "system", "alert.placed", row.id, {"asset": asset_id})
            placed += 1
    return placed


def require_handler(connection: Connection, user_id: str) -> None:
    user = identity.find_user(connection, user_id)
    if user is None or user.disabled or not allowed(user.role, Permission.HANDLE_ALERTS):
        raise Problem(422, "This person cannot handle alerts.")


class Alerts:
    def __init__(self, database: Database, bus: EventBus) -> None:
        self._database = database
        self._bus = bus

    # intake -----------------------------------------------------------------

    def find_source(self, key: str) -> Source | None:
        with self._database.read() as connection:
            row = connection.execute(select(sources).where(sources.c.key_hash == _hash(key))).one_or_none()
        return Source(row.id, row.name, False) if row and row.disabled_at is None else None

    def accept(self, source: Source, new: NewAlert) -> Accepted:
        with self._bus.after_commit() as events, self._database.write() as connection:
            sent_before = connection.execute(
                select(alerts.c.id, alerts.c.asset_id)
                .join(deliveries, deliveries.c.alert_id == alerts.c.id)
                .where(deliveries.c.source_id == source.id, deliveries.c.external_id == new.external_id)
            ).one_or_none()
            if sent_before:
                return Accepted(
                    alert_id=sent_before.id, placed=sent_before.asset_id is not None, repeated=True
                )

            moment = now()
            seen = to_text(min(new.occurred_at, moment))
            current = connection.execute(
                select(alerts).where(
                    alerts.c.source_id == source.id,
                    alerts.c.rule == new.rule,
                    func.lower(alerts.c.reported_host) == func.lower(new.host),
                    _IS_ACTIVE,
                )
            ).one_or_none()
            if current:
                alert_id = current.id
                connection.execute(
                    update(alerts)
                    .where(alerts.c.id == alert_id)
                    .values(
                        count=alerts.c.count + 1,
                        severity=worst(Severity(current.severity), new.severity).value,
                        evidence=json.dumps(new.evidence),
                        first_seen_at=min(current.first_seen_at, seen),
                        last_seen_at=max(current.last_seen_at, seen),
                        version=current.version + 1,
                    )
                )
            else:
                alert_id = new_id()
                connection.execute(
                    insert(alerts).values(
                        id=alert_id,
                        source_id=source.id,
                        asset_id=twin.find_asset(connection, new.host),
                        reported_host=new.host,
                        rule=new.rule,
                        title=new.title,
                        severity=new.severity.value,
                        technique=new.technique,
                        evidence=json.dumps(new.evidence),
                        status=Status.OPEN.value,
                        count=1,
                        first_seen_at=seen,
                        last_seen_at=seen,
                        version=1,
                    )
                )
            connection.execute(
                insert(deliveries).values(
                    source_id=source.id,
                    external_id=new.external_id,
                    alert_id=alert_id,
                    received_at=to_text(moment),
                )
            )
            action = REPEATED if current else "alert.received"
            audit.record(connection, source.id, action, alert_id, {"severity": new.severity.value})
            saved = _get(connection, alert_id)
            events.append(("alert.changed", saved.model_dump_json()))
        return Accepted(alert_id=alert_id, placed=saved.asset_id is not None, repeated=False)

    # handling ---------------------------------------------------------------

    def change(self, alert_id: str, change: AlertChange, actor: str) -> Alert:
        assigns = "assignee_id" in change.model_fields_set
        if change.status is None and not assigns and not change.note:
            raise Problem(422, "Nothing to change.")
        with self._bus.after_commit() as events, self._database.write() as connection:
            row = connection.execute(select(alerts).where(alerts.c.id == alert_id)).one_or_none()
            if row is None:
                raise Problem(404, "This alert does not exist.")
            if row.version != change.version:
                raise Problem(409, "This alert changed while you were looking at it. Check it and try again.")
            current = Status(row.status)
            values: dict[str, Any] = {"version": row.version + 1}
            detail: dict[str, object] = {"note": change.note} if change.note else {}

            if change.status is not None:
                target = change.status
                if not may_move(current, target):
                    raise Problem(409, f"An alert cannot move from {current} to {target}.")
                if needs_note(current, target) and not change.note:
                    raise Problem(422, "Add a note that explains why.")
                if current in CLOSED:
                    self._refuse_second_active(connection, row)
                closed_at = to_text(now()) if target in CLOSED else None
                values |= {"status": target.value, "closed_at": closed_at}
                detail |= {"from": current.value, "to": target.value}
            if assigns:
                if current in CLOSED and change.status is None:
                    raise Problem(409, "Reopen the alert before assigning it.")
                if change.assignee_id is not None:
                    require_handler(connection, change.assignee_id)
                values["assignee_id"] = change.assignee_id
                detail["assignee"] = change.assignee_id

            connection.execute(update(alerts).where(alerts.c.id == alert_id).values(**values))
            audit.record(connection, actor, "alert.changed", alert_id, detail)
            changed = _get(connection, alert_id)
            events.append(("alert.changed", changed.model_dump_json()))
        return changed

    def detail(self, alert_id: str) -> AlertDetail:
        with self._database.read() as connection:
            row = connection.execute(select(alerts).where(alerts.c.id == alert_id)).one_or_none()
            if row is None:
                raise Problem(404, "This alert does not exist.")
            entries = audit.history(connection, [alert_id], leave_out=REPEATED)
        return AlertDetail(
            **_alert(row).model_dump(),
            evidence=json.loads(row.evidence),
            history=[AuditEntryOut.of(entry) for entry in entries],
        )

    def search(self, wanted: AlertFilter, limit: int, page: str | None) -> AlertPage:
        query = select(*_PUBLIC).order_by(alerts.c.last_seen_at.desc(), alerts.c.id.desc()).limit(limit + 1)
        if wanted.status:
            query = query.where(alerts.c.status.in_([status.value for status in wanted.status]))
        if wanted.severity:
            query = query.where(alerts.c.severity.in_([severity.value for severity in wanted.severity]))
        if wanted.unplaced is not None:
            query = query.where(
                alerts.c.asset_id.is_(None) if wanted.unplaced else alerts.c.asset_id.is_not(None)
            )
        if page is not None:
            query = query.where(tuple_(alerts.c.last_seen_at, alerts.c.id) < tuple_(*_read_page(page)))
        with self._database.read() as connection:
            if wanted.room_id is not None:
                query = query.where(alerts.c.asset_id.in_(twin.assets_in(connection, wanted.room_id)))
            rows = connection.execute(query).all()
        more = len(rows) > limit
        return AlertPage(
            items=[_alert(row) for row in rows[:limit]], next_page=_page(rows[limit - 1]) if more else None
        )

    # housekeeping and sources -------------------------------------------------

    def clean_up(self) -> None:
        moment = now()
        with self._database.write() as connection:
            connection.execute(
                delete(deliveries).where(deliveries.c.received_at < to_text(moment - KEEP_DELIVERIES))
            )
            old = alerts.c.closed_at < to_text(moment - KEEP_CLOSED)
            removed = connection.execute(delete(alerts).where(old)).rowcount
            if removed:
                audit.record(connection, "system", "alert.expired", "alerts", {"count": removed})

    def close_all_from(self, source: Source, note: str) -> None:
        """Resolve what a source left behind, as the system. Used when a demo starts again."""
        with self._bus.after_commit() as events, self._database.write() as connection:
            open_now = select(alerts.c.id).where(alerts.c.source_id == source.id, _IS_ACTIVE)
            for alert_id in connection.execute(open_now).scalars().all():
                connection.execute(
                    update(alerts)
                    .where(alerts.c.id == alert_id)
                    .values(
                        status=Status.RESOLVED.value, closed_at=to_text(now()), version=alerts.c.version + 1
                    )
                )
                audit.record(
                    connection, "system", "alert.changed", alert_id, {"to": "resolved", "note": note}
                )
                events.append(("alert.changed", _get(connection, alert_id).model_dump_json()))

    def add_source(self, name: str) -> tuple[Source, str]:
        """Create a source and return its key. The key is not stored and cannot be shown again."""
        name = name.strip()
        if not 1 <= len(name) <= 80:
            raise SourceError("a name of 1 to 80 characters is required")
        source, key = Source(new_id(), name, False), "bg_" + secrets.token_urlsafe(32)
        with self._database.write() as connection:
            if connection.execute(select(sources.c.id).where(sources.c.name == name)).first():
                raise SourceError(f"a source named {name!r} already exists")
            connection.execute(insert(sources).values(id=source.id, name=name, key_hash=_hash(key)))
            audit.record(connection, "system", "source.created", source.id)
        return source, key

    def list_sources(self) -> list[Source]:
        with self._database.read() as connection:
            rows = connection.execute(select(sources).order_by(sources.c.name))
            return [Source(row.id, row.name, row.disabled_at is not None) for row in rows]

    def disable_source(self, name: str) -> None:
        with self._database.write() as connection:
            source_id = connection.execute(
                select(sources.c.id).where(sources.c.name == name)
            ).scalar_one_or_none()
            if source_id is None:
                raise SourceError(f"there is no source named {name!r}")
            connection.execute(
                update(sources).where(sources.c.id == source_id).values(disabled_at=to_text(now()))
            )
            audit.record(connection, "system", "source.disabled", source_id)

    def _refuse_second_active(self, connection: Connection, row: Any) -> None:
        newer = select(alerts.c.id).where(
            alerts.c.source_id == row.source_id,
            alerts.c.rule == row.rule,
            func.lower(alerts.c.reported_host) == func.lower(row.reported_host),
            _IS_ACTIVE,
        )
        if connection.execute(newer).first():
            raise Problem(409, "A newer alert already covers this problem.")


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _get(connection: Connection, alert_id: str) -> Alert:
    return _alert(connection.execute(select(*_PUBLIC).where(alerts.c.id == alert_id)).one())


def _alert(row: Any) -> Alert:
    values = row._mapping
    return Alert.model_validate({name: values[name] for name in Alert.model_fields})


def _page(row: Any) -> str:
    return base64.urlsafe_b64encode(f"{row.last_seen_at} {row.id}".encode()).decode()


def _read_page(page: str) -> tuple[str, str]:
    try:
        seen, _, alert_id = base64.b64decode(page, altchars=b"-_", validate=True).decode().partition(" ")
    except ValueError:  # not base64, or not text
        seen = alert_id = ""
    if not alert_id:
        raise Problem(422, "query.page: not a page from this list")
    return seen, alert_id
