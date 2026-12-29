"""Alert data as it appears in contracts/openapi.yaml."""

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from breachgrid.alerts.rules import Severity, Status
from breachgrid.audit.schemas import AuditEntryOut

MAX_EVIDENCE = 16_384


def _sensible_time(value: datetime) -> datetime:
    if not 2000 <= value.year < 9000:
        raise ValueError("out of range")
    return value.astimezone(UTC)


def _small_enough(value: dict[str, Any]) -> dict[str, Any]:
    if len(json.dumps(value)) > MAX_EVIDENCE:
        raise ValueError("too large")
    return value


def _without_nul(value: object) -> object:
    # PostgreSQL cannot store this character, and it has no place in a name or a title.
    if isinstance(value, str) and "\x00" in value:
        raise ValueError("contains a NUL character")
    return value


class NewAlert(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    external_id: str = Field(min_length=1, max_length=128)
    host: str = Field(min_length=1, max_length=253)
    rule: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    severity: Severity
    technique: str | None = Field(default=None, pattern=r"^T[0-9]{4}(\.[0-9]{3})?$")
    occurred_at: Annotated[AwareDatetime, AfterValidator(_sensible_time)]
    evidence: Annotated[dict[str, Any], AfterValidator(_small_enough)] = Field(default_factory=dict)

    _printable = field_validator("external_id", "host", "rule", "title")(_without_nul)


class Accepted(BaseModel):
    alert_id: str
    placed: bool
    repeated: bool


class AlertChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: int = Field(ge=1)
    status: Status | None = None
    assignee_id: str | None = None
    note: str = Field(default="", max_length=2000)


class Alert(BaseModel):
    id: str
    asset_id: str | None
    reported_host: str
    rule: str
    title: str
    severity: Severity
    technique: str | None
    status: Status
    assignee_id: str | None
    count: int
    first_seen_at: datetime
    last_seen_at: datetime
    version: int


class AlertDetail(Alert):
    evidence: dict[str, Any]
    history: list[AuditEntryOut]


class AlertPage(BaseModel):
    items: list[Alert]
    next_page: str | None
