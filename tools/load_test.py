"""Measures the speed targets Q1 to Q3 in docs/PLAN.md against a real service on this computer.

Run from the backend folder:  uv run python ../tools/load_test.py
It uses its own temporary database and never touches yours.
"""

import http.client
import json
import os
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import insert

from breachgrid.alerts.service import Alerts
from breachgrid.alerts.tables import alerts as alert_table
from breachgrid.identity.access import COOKIE
from breachgrid.identity.rules import Role
from breachgrid.identity.service import Identity
from breachgrid.platform.clock import new_id, to_text
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.twin import service as twin

PORT = 8498
DEVICES, STORED, SCREENS = 500, 50_000, 5
failures = 0


def check(name: str, value: float, limit: float, unit: str) -> None:
    global failures
    passed = value <= limit
    failures += not passed
    print(f"{'ok  ' if passed else 'FAIL'}  {name}: {value:.0f} {unit} (limit {limit:.0f})")


def p95(values: list[float]) -> float:
    return statistics.quantiles(values, n=20)[-1]


def prepare(folder: Path) -> tuple[str, str]:
    database = Database(folder / "breachgrid.db")
    database.migrate()
    password = "a quiet night shift"
    Identity(database).add_user("load@example.com", "Load", Role.VIEWER, password)
    source, key = Alerts(database, EventBus()).add_source("Load test")
    with database.write() as connection:
        building = twin.add_space(connection, "building", "Load", None, (0, 0, 0), (60, 20, 40))
        floors = [
            twin.add_space(connection, "floor", f"Floor {i}", building, (0, i * 4, 0), (60, 3, 40))
            for i in range(5)
        ]
        rooms = [
            twin.add_space(connection, "room", f"Room {i}", floor, (i * 6, 0, 0), (6, 3, 40))
            for floor in floors
            for i in range(10)
        ]
        devices = [
            twin.add_asset(connection, f"host-{i}", None, "workstation", 2, "Load", rooms[i % len(rooms)])
            for i in range(DEVICES)
        ]
        now = datetime.now(UTC)
        rows = []
        for i in range(STORED):
            seen = to_text(now - timedelta(minutes=i))
            closed = i >= 200
            rows.append(
                {
                    "id": new_id(),
                    "source_id": source.id,
                    "asset_id": random.choice(devices),
                    "reported_host": f"old-{i}",
                    "rule": "old",
                    "title": "An older alert",
                    "severity": random.choice(["low", "medium", "high"]),
                    "evidence": "{}",
                    "status": "resolved" if closed else "open",
                    "count": 1,
                    "first_seen_at": seen,
                    "last_seen_at": seen,
                    "closed_at": seen if closed else None,
                    "version": 1,
                }
            )
        connection.execute(insert(alert_table), rows)
    database.close()
    return password, key


def call(
    connection: http.client.HTTPConnection,
    method: str,
    path: str,
    headers: dict[str, str],
    body: object = None,
):
    data = json.dumps(body) if body is not None else None
    connection.request(method, path, data, headers | ({"Content-Type": "application/json"} if data else {}))
    response = connection.getresponse()
    return response, response.read()


def new_alert(name: str, number: int) -> dict[str, object]:
    return {
        "external_id": f"{name}-{number}",
        "host": f"host-{number % DEVICES}",
        "rule": name,
        "title": "Load",
        "severity": "high",
        "occurred_at": datetime.now(UTC).isoformat(),
    }


def main() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        password, key = prepare(Path(name))
        environment = os.environ | {"BREACHGRID_DATA_DIR": name, "BREACHGRID_PORT": str(PORT)}
        service = subprocess.Popen(
            [sys.executable, "-m", "breachgrid", "serve"],
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            measure(password, key)
        finally:
            service.terminate()
            service.wait(10)
    return bool(failures)


def measure(password: str, key: str) -> None:
    connect = lambda: http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)  # noqa: E731
    for _ in range(100):
        try:
            if call(connect(), "GET", "/health/ready", {})[0].status == 200:
                break
        except OSError:
            time.sleep(0.1)
    response, _ = call(
        connect(), "POST", "/api/v1/session", {}, {"email": "load@example.com", "password": password}
    )
    session = {"Cookie": f"{COOKIE}={response.getheader('Set-Cookie').split('=', 1)[1].split(';')[0]}"}
    source = {"Authorization": f"Bearer {key}"}

    connection = connect()
    for path in ("/api/v1/state", "/api/v1/alerts?limit=50", "/api/v1/alerts?status=resolved&severity=high"):
        times = []
        for _ in range(60):
            started = time.perf_counter()
            assert call(connection, "GET", path, session)[0].status == 200
            times.append((time.perf_counter() - started) * 1000)
        check(f"Q2 {path}, 95th percentile", p95(times), 200, "ms")

    cursor = json.loads(call(connection, "GET", "/api/v1/state", session)[1])["cursor"]
    sent: dict[str, float] = {}
    delays: list[float] = []
    burst_seen: list[int] = [0] * SCREENS

    def screen(index: int) -> None:
        stream = connect()
        stream.request("GET", f"/api/v1/stream?after={cursor}", headers=session)
        for line in stream.getresponse():
            if not line.startswith(b"data: ") or len(line) < 20:
                continue
            alert = json.loads(line[6:])
            if alert["rule"].startswith("steady"):
                delays.append((time.perf_counter() - sent[alert["rule"]]) * 1000)
            elif alert["rule"] == "burst":
                burst_seen[index] += 1

    for index in range(SCREENS):
        threading.Thread(target=screen, args=(index,), daemon=True).start()
    time.sleep(1)
    for number in range(50):
        rule = f"steady-{number}"
        sent[rule] = time.perf_counter()
        assert (
            call(connection, "POST", "/api/v1/ingest/alerts", source, new_alert(rule, number))[0].status
            == 202
        )
        time.sleep(0.6)
    time.sleep(1)
    assert len(delays) == 50 * SCREENS, len(delays)
    check(f"Q1 sent to shown on {SCREENS} screens at 100 a minute, 95th percentile", p95(delays), 1000, "ms")

    local = threading.local()

    def post(number: int) -> int:
        if not hasattr(local, "connection"):
            local.connection = connect()
        return call(local.connection, "POST", "/api/v1/ingest/alerts", source, new_alert("burst", number))[
            0
        ].status

    started = time.perf_counter()
    with ThreadPoolExecutor(20) as pool:
        answers = list(pool.map(post, range(1000)))
    check("Q3 a burst of 1,000 alerts", time.perf_counter() - started, 10, "s")
    check("Q3 alerts not accepted", sum(answer != 202 for answer in answers), 0, "alerts")
    time.sleep(3)
    check("Q3 changes missing on a screen", 1000 - min(burst_seen), 0, "changes")


if __name__ == "__main__":
    raise SystemExit(main())
