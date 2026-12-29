"""A sample office and a scripted intrusion. Names are invented and addresses are reserved for examples."""

import logging
import threading
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import Connection

from breachgrid.alerts.rules import Severity
from breachgrid.alerts.schemas import NewAlert
from breachgrid.alerts.service import Alerts, Source, SourceError
from breachgrid.audit import service as audit
from breachgrid.identity.access import requires
from breachgrid.identity.rules import Permission
from breachgrid.identity.service import Session
from breachgrid.platform.clock import new_id, now
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.platform.problems import Problem
from breachgrid.twin import service as twin
from breachgrid.twin.service import AssetKind

log = logging.getLogger("breachgrid.demo")
router = APIRouter(prefix="/api/v1/demo")

SAMPLE_BUILDING = "019b0000-0000-7000-8000-0000000000de"
SOURCE_NAME = "Demo player"

# name, x, z, width, depth in metres
FLOORS: tuple[tuple[str, tuple[tuple[str, float, float, float, float], ...]], ...] = (
    (
        "Floor 1",
        (
            ("Server room", 0, 0, 6, 5),
            ("Open office", 6, 0, 10, 5),
            ("Reception", 0, 5, 7, 5),
            ("Meeting room", 7, 5, 9, 5),
        ),
    ),
    (
        "Floor 2",
        (
            ("Finance", 0, 0, 6, 5),
            ("Engineering", 6, 0, 10, 5),
            ("People team", 0, 5, 7, 5),
            ("Boardroom", 7, 5, 9, 5),
        ),
    ),
)
DEVICES: tuple[tuple[str, str, AssetKind, int, str, str], ...] = (
    ("srv-files-01", "192.0.2.14", "server", 4, "IT operations", "Server room"),
    ("srv-db-01", "192.0.2.15", "server", 4, "IT operations", "Server room"),
    ("sw-core-01", "192.0.2.1", "network", 3, "IT operations", "Server room"),
    ("ws-office-01", "192.0.2.41", "workstation", 2, "Sales", "Open office"),
    ("ws-office-02", "192.0.2.42", "workstation", 2, "Sales", "Open office"),
    ("prn-office-01", "192.0.2.60", "printer", 1, "Facilities", "Open office"),
    ("cam-lobby-01", "192.0.2.71", "camera", 2, "Facilities", "Reception"),
    ("tv-meeting-01", "192.0.2.80", "iot", 1, "Facilities", "Meeting room"),
    ("ws-finance-01", "192.0.2.51", "workstation", 3, "Finance", "Finance"),
    ("ws-eng-01", "192.0.2.52", "workstation", 3, "Engineering", "Engineering"),
)


@dataclass(frozen=True)
class Step:
    wait: float  # seconds after the step before
    host: str
    rule: str
    title: str
    severity: Severity
    technique: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


_GUESS = Step(
    wait=0.5,
    host="srv-files-01",
    rule="login-guessing",
    title="Repeated failed logins",
    severity=Severity.MEDIUM,
    technique="T1110.001",
    evidence={"from": "ws-finance-01 (192.0.2.51)", "account": "svc-backup", "service": "SSH"},
)
SCRIPT: tuple[Step, ...] = (
    Step(
        1.0,
        "ws-finance-01",
        "office-macro-shell",
        "Document started a command shell",
        Severity.HIGH,
        "T1566.001",
        {
            "file": "invoice-4471.docm",
            "process": "WINWORD.EXE started powershell.exe",
            "user": "finance.clerk",
        },
    ),
    Step(
        4.0,
        "192.0.2.199",
        "unknown-device",
        "Unknown device joined the network",
        Severity.MEDIUM,
        None,
        {"hardware address": "00:00:5E:00:53:AF", "switch port": "sw-core-01, port 18"},
    ),
    Step(
        4.0,
        "sw-core-01",
        "port-scan",
        "Port scan from inside the office",
        Severity.MEDIUM,
        "T1046",
        {"from": "ws-finance-01 (192.0.2.51)", "ports tried": 214, "seconds": 9},
    ),
    Step(**{**_GUESS.__dict__, "wait": 4.0}),
    *(_GUESS for _ in range(13)),
    Step(
        2.0,
        "srv-files-01",
        "login-after-guessing",
        "Login succeeded after password guessing",
        Severity.CRITICAL,
        "T1078",
        {"from": "ws-finance-01 (192.0.2.51)", "account": "svc-backup", "failed attempts before": 14},
    ),
    Step(
        6.0,
        "srv-db-01",
        "remote-session",
        "Unusual remote session between servers",
        Severity.HIGH,
        "T1021.004",
        {"from": "srv-files-01 (192.0.2.14)", "account": "svc-backup"},
    ),
    Step(
        6.0,
        "srv-files-01",
        "large-upload",
        "Large upload to an outside address",
        Severity.CRITICAL,
        "T1048",
        {"to": "203.0.113.77", "size": "2.3 GB", "files": "/srv/finance/2026"},
    ),
)


class Demo:
    """Plays the script through the normal intake, so it exercises the same path as real alerts."""

    def __init__(self, database: Database, bus: EventBus, alerts: Alerts, speed: float = 1.0) -> None:
        self._database = database
        self._bus = bus
        self._alerts = alerts
        self._speed = speed
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._player: threading.Thread | None = None

    def start(self, actor: str) -> None:
        with self._lock:
            if self._player and self._player.is_alive():
                raise Problem(409, "The simulation is already running.")
            self._load_office(actor)
            source = self._source()
            self._alerts.close_all_from(source, "Closed because the simulation started again.")
            self._player = threading.Thread(target=self._play, args=(source,), name="demo", daemon=True)
            self._player.start()

    def stop(self) -> None:
        self._stop.set()
        if self._player:
            self._player.join(timeout=5)

    def end(self) -> None:
        """Stop a running simulation and close what it left behind."""
        with self._lock:
            self.stop()
            self._stop.clear()
            self._alerts.close_all_from(self._source(), "Closed because the sample office was removed.")

    def _load_office(self, actor: str) -> None:
        with self._bus.after_commit() as events, self._database.write() as connection:
            buildings = [space.id for space in twin.list_spaces(connection) if space.parent_id is None]
            if any(building != SAMPLE_BUILDING for building in buildings):
                raise Problem(
                    409, "This installation has a real building, so the simulation is not available."
                )
            if not buildings:
                load_sample_office(connection)
                events.append(("reset", "{}"))
            audit.record(connection, actor, "demo.started", SAMPLE_BUILDING)

    def _source(self) -> Source:
        for source in self._alerts.list_sources():
            if source.name == SOURCE_NAME:
                return source
        try:
            return self._alerts.add_source(SOURCE_NAME)[
                0
            ]  # the key is dropped, so nobody can post as the demo
        except SourceError as error:
            raise Problem(409, str(error)) from error

    def _play(self, source: Source) -> None:
        try:
            for step in SCRIPT:
                if self._stop.wait(step.wait / self._speed):
                    return
                new = NewAlert(
                    external_id=new_id(),
                    host=step.host,
                    rule=step.rule,
                    title=step.title,
                    severity=step.severity,
                    technique=step.technique,
                    occurred_at=now(),
                    evidence=step.evidence,
                )
                self._alerts.accept(source, new)
        except Exception:
            log.exception("the simulation stopped early")


def load_sample_office(connection: Connection) -> None:
    building = twin.add_space(
        connection, "building", "Sample office", None, (0, 0, 0), (16, 7, 10), SAMPLE_BUILDING
    )
    rooms: dict[str, str] = {}
    for level, (floor_name, floor_rooms) in enumerate(FLOORS):
        floor = twin.add_space(connection, "floor", floor_name, building, (0, level * 3.5, 0), (16, 3, 10))
        for name, x, z, width, depth in floor_rooms:
            rooms[name] = twin.add_space(connection, "room", name, floor, (x, 0, z), (width, 3, depth))
    for hostname, ip, kind, criticality, owner, room in DEVICES:
        twin.add_asset(connection, hostname, ip, kind, criticality, owner, rooms[room])


@router.post("", status_code=202)
def play_demo(
    request: Request, session: Annotated[Session, Depends(requires(Permission.EDIT_ASSETS))]
) -> None:
    demo: Demo = request.app.state.demo
    demo.start(session.user.id)
