"""Explains one alert. Reads only, and stores nothing except an audit entry."""

import logging
import threading
from collections import OrderedDict
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Connection

from breachgrid.alerts.schemas import AlertDetail
from breachgrid.alerts.service import Alerts, active_alerts
from breachgrid.assistant.providers import ModelUnavailable, Provider, host_of, leaves_computer
from breachgrid.assistant.rules import Fact, has_withheld, number_facts, question, read_answer
from breachgrid.audit import service as audit
from breachgrid.platform.clock import now
from breachgrid.platform.database import Database
from breachgrid.platform.limits import AttemptLimiter
from breachgrid.platform.problems import Problem
from breachgrid.twin import service as twin

log = logging.getLogger("breachgrid.assistant")
IMPORTANCE = ("", "minor", "normal", "important", "essential")
KEEP = 200
RELATED = 10


class Settings(BaseModel):
    enabled: bool
    model: str
    destination: str
    leaves_computer: bool


class FactOut(BaseModel):
    id: str
    label: str
    value: str


class StatementOut(BaseModel):
    text: str
    facts: list[str]


class Explanation(BaseModel):
    model: str
    created_at: datetime
    facts: list[FactOut]
    findings: list[StatementOut]
    checks: list[StatementOut]
    removed: int
    suspicious: bool


class Assistant:
    def __init__(self, database: Database, alerts: Alerts, provider: Provider | None) -> None:
        self._database = database
        self._alerts = alerts
        self._provider = provider
        self._limit = AttemptLimiter(limit=20, window=10 * 60)
        self._busy = threading.BoundedSemaphore(2)
        self._lock = threading.Lock()
        self._known: OrderedDict[str, Explanation] = OrderedDict()

    @property
    def settings(self) -> Settings:
        if self._provider is None:
            return Settings(enabled=False, model="", destination="", leaves_computer=False)
        return Settings(
            enabled=True,
            model=self._provider.model,
            destination=host_of(self._provider),
            leaves_computer=leaves_computer(self._provider),
        )

    def explain(self, alert_id: str, actor: str) -> Explanation:
        if self._provider is None:
            raise Problem(409, "The AI analyst is turned off.")
        alert = self._alerts.detail(alert_id)
        with self._database.read() as connection:
            facts = collect_facts(connection, alert)
        asked = question(facts)
        with self._lock:
            if known := self._known.get(asked):
                return known
        if wait := self._limit.take(actor):
            raise Problem(429, "Too many questions. Wait and try again.", {"Retry-After": str(wait)})
        if not self._busy.acquire(blocking=False):
            raise Problem(429, "The AI analyst is busy. Try again shortly.", {"Retry-After": "15"})
        try:
            with self._database.write() as connection:
                detail = {"model": self._provider.model, "destination": host_of(self._provider)}
                audit.record(connection, actor, "assistant.asked", alert_id, detail)
            answer = read_answer(self._provider.ask(asked), facts)
        except ModelUnavailable as error:
            log.warning("the model did not answer", extra={"fields": {"cause": str(error)}})
            raise Problem(503, "The AI model did not answer. Nothing else is affected.") from None
        finally:
            self._busy.release()
        if answer is None:
            raise Problem(503, "The AI model gave no usable answer. Look at the evidence yourself.")
        explanation = Explanation(
            model=self._provider.model,
            created_at=now(),
            facts=[FactOut(id=fact.id, label=fact.label, value=fact.value) for fact in facts],
            findings=[StatementOut(text=item.text, facts=list(item.facts)) for item in answer.findings],
            checks=[StatementOut(text=item.text, facts=list(item.facts)) for item in answer.checks],
            removed=answer.removed,
            suspicious=has_withheld(facts),
        )
        with self._lock:
            self._known[asked] = explanation
            while len(self._known) > KEEP:
                self._known.popitem(last=False)
        return explanation


def collect_facts(connection: Connection, alert: AlertDetail) -> list[Fact]:
    """Only what the person asking can already see. No names of people in BreachGrid are included."""
    rooms = {space.id: space.name for space in twin.list_spaces(connection)}
    assets = {asset.id: asset for asset in twin.list_assets(connection)}

    def place(asset_id: str | None) -> str:
        asset = assets.get(asset_id or "")
        return rooms.get(asset.room_id or "", "not in a room") if asset else "unknown place"

    asset = assets.get(alert.asset_id or "")
    pairs: list[tuple[str, object]] = [
        ("alert title", alert.title),
        ("severity", alert.severity),
        ("reported device", alert.reported_host),
        ("room", place(alert.asset_id)),
        ("times seen", str(alert.count)),
        ("first seen", alert.first_seen_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
        ("last seen", alert.last_seen_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
    ]
    if asset:
        pairs.append(("device details", f"{asset.kind}, importance: {IMPORTANCE[asset.criticality]}"))
    if alert.technique:
        pairs.append(("MITRE ATT&CK technique", alert.technique))
    pairs += [(f"evidence: {name}", value) for name, value in alert.evidence.items()][:20]
    others = [other for other in active_alerts(connection) if other.id != alert.id]
    others.sort(key=lambda other: abs(other.last_seen_at - alert.last_seen_at))
    for other in others[:RELATED]:
        when = other.last_seen_at.strftime("%H:%M:%S UTC")
        pairs.append(
            (
                "other active alert",
                f"{other.title}, on {other.reported_host}, {place(other.asset_id)}, {when}",
            )
        )
    return number_facts(pairs)
