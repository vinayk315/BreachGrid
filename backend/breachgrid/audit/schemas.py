"""Audit entries as they appear in contracts/openapi.yaml."""

import json
from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel

from breachgrid.audit.rules import Entry


class AuditEntryOut(BaseModel):
    seq: int
    at: datetime
    actor: str
    action: str
    subject: str
    detail: dict[str, Any]

    @classmethod
    def of(cls, entry: Entry) -> Self:
        return cls(
            seq=entry.seq,
            at=datetime.fromisoformat(entry.at),
            actor=entry.actor,
            action=entry.action,
            subject=entry.subject,
            detail=json.loads(entry.detail),
        )
