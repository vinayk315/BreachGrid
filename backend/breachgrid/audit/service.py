"""Append-only record of who changed what."""

import json
from collections.abc import Collection, Mapping

from sqlalchemy import Connection, insert, select

from breachgrid.audit.rules import GENESIS, Entry, entry_hash, first_broken
from breachgrid.audit.tables import audit_log
from breachgrid.platform.clock import now, to_text


def record(
    connection: Connection, actor: str, action: str, subject: str, detail: Mapping[str, object] | None = None
) -> None:
    """Add an entry in the caller's write transaction, so the change and its record are saved together."""
    last = select(audit_log.c.hash).order_by(audit_log.c.seq.desc()).limit(1)
    previous = connection.execute(last).scalar_one_or_none() or GENESIS
    at = to_text(now())
    content = json.dumps(detail or {}, sort_keys=True)
    connection.execute(
        insert(audit_log).values(
            at=at,
            actor=actor,
            action=action,
            subject=subject,
            detail=content,
            prev_hash=previous,
            hash=entry_hash(previous, at, actor, action, subject, content),
        )
    )


def recent(connection: Connection, limit: int, before: int | None = None) -> list[Entry]:
    query = select(audit_log).order_by(audit_log.c.seq.desc()).limit(limit)
    if before is not None:
        query = query.where(audit_log.c.seq < before)
    return [Entry(**row._mapping) for row in connection.execute(query)]


def history(
    connection: Connection, subjects: Collection[str], leave_out: str, limit: int = 100
) -> list[Entry]:
    """What happened to these things, newest first, without the given noisy action."""
    query = select(audit_log).where(audit_log.c.subject.in_(subjects), audit_log.c.action != leave_out)
    return [
        Entry(**row._mapping)
        for row in connection.execute(query.order_by(audit_log.c.seq.desc()).limit(limit))
    ]


def verify(connection: Connection) -> int | None:
    rows = connection.execute(select(audit_log).order_by(audit_log.c.seq))
    return first_broken(Entry(**row._mapping) for row in rows)
