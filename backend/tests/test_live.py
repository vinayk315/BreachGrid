"""R6 and R12: live changes, reconnecting, and ending a stream."""

import asyncio
import json
import threading
import urllib.request

import pytest

from breachgrid.identity.rules import Role
from breachgrid.live.routes import follow_changes
from breachgrid.platform.events import EventBus
from breachgrid.platform.metrics import Metrics, serve_metrics


def publish(bus: EventBus, *names: str) -> None:
    with bus.after_commit() as events:
        events.extend((name, "{}") for name in names)


def names(bus: EventBus, cursor: str) -> list[str]:
    return [event.name for event in bus.since(cursor)]


def test_a_cursor_returns_only_what_came_after():
    bus = EventBus()
    start = bus.cursor
    publish(bus, "a", "b")
    middle = bus.cursor
    publish(bus, "c")
    assert names(bus, start) == ["a", "b", "c"]
    assert names(bus, middle) == ["c"]
    assert names(bus, bus.cursor) == []


@pytest.mark.parametrize("bad", ["", "x", "x-1", "{epoch}-9", "{epoch}-", "{epoch}-²", "{epoch}--1"])
def test_unknown_cursors_ask_for_a_reset(bad):
    bus = EventBus()
    publish(bus, "a")
    assert bus.since(bad.format(epoch=bus.cursor.split("-")[0])) is None


def test_a_cursor_that_is_too_old_asks_for_a_reset():
    bus = EventBus(keep=2)
    start = bus.cursor
    publish(bus, "a", "b")
    assert names(bus, start) == ["a", "b"]
    publish(bus, "c")
    assert bus.since(start) is None


def test_nothing_is_published_when_saving_fails():
    bus = EventBus()
    start = bus.cursor

    def fail() -> None:
        with bus.after_commit() as events:
            events.append(("a", "{}"))
            raise RuntimeError

    with pytest.raises(RuntimeError):
        fail()
    assert names(bus, start) == []


def parse(chunk: str) -> tuple[str, dict]:
    fields = dict(line.split(": ", 1) for line in chunk.strip().splitlines())
    return fields["event"], json.loads(fields["data"])


def test_r6_changes_reach_an_open_stream(identity, passwords, app, office, client, send):
    session = identity.sign_in("viewer@example.com", passwords[Role.VIEWER], "a")

    async def watch():
        stream = follow_changes(app.state.bus, identity, session.token, app.state.bus.cursor, heartbeat=0.2)
        assert parse(await anext(stream))[0] == "heartbeat"
        threading.Thread(target=send).start()
        while (received := parse(await anext(stream)))[0] == "heartbeat":
            pass
        name, alert = received
        assert (name, alert["reported_host"]) == ("alert.changed", "srv-files-01")
        assert parse(await anext(stream))[0] == "heartbeat"

        await asyncio.to_thread(identity.sign_out, session)
        remaining = [parse(chunk)[0] async for chunk in stream]
        assert remaining in ([], ["heartbeat"]), "the stream ends after signing out"
        assert app.state.bus.listeners == 0

    asyncio.run(watch())


def test_watching_does_not_keep_a_session_alive(identity, passwords, database, monkeypatch):
    from datetime import timedelta

    from breachgrid.identity import service
    from breachgrid.platform.clock import now

    session = identity.sign_in("viewer@example.com", passwords[Role.VIEWER], "a")
    monkeypatch.setattr(service, "now", lambda: now() + timedelta(minutes=20))
    assert identity.find_session(session.token, active=False)
    monkeypatch.setattr(service, "now", lambda: now() + timedelta(minutes=31))
    assert identity.find_session(session.token, active=False) is None


def test_the_snapshot_cursor_continues_in_the_stream(client, sign_in, office, send, app):
    sign_in(Role.VIEWER)
    cursor = client.get("/api/v1/state").json()["cursor"]
    send()
    (event,) = app.state.bus.since(cursor)
    assert json.loads(event.data) == client.get("/api/v1/state").json()["alerts"][0]


def test_a_lost_cursor_gets_a_reset(client, sign_in):
    sign_in(Role.VIEWER)
    response = client.get("/api/v1/stream", params={"after": "old-1"})
    assert response.headers["Content-Type"].startswith("text/event-stream")
    assert response.text == "event: reset\ndata: {}\n\n"


def test_metrics_are_counted_and_served_locally(app, send, office):
    send(), send(host="nowhere"), send(key="wrong")
    text = app.state.metrics.text()
    for line in (
        "breachgrid_alerts_accepted_total 2",
        "breachgrid_alerts_unplaced_total 1",
        'breachgrid_alerts_rejected_total{reason="key"} 1',
        "breachgrid_alert_intake_seconds_count 2",
        "breachgrid_open_streams 0",
    ):
        assert line in text
    metrics = Metrics()
    metrics.add("x")
    server = serve_metrics(metrics, 0)
    host, port = server.server_address
    with urllib.request.urlopen(f"http://{host}:{port}/metrics") as response:
        assert response.read() == b"breachgrid_x 1\n"
    server.shutdown(), server.server_close()
    assert host == "127.0.0.1"
