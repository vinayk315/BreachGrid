"""Acceptance tests for the core loop. Names start with the requirement in docs/PLAN.md."""

import itertools
from datetime import timedelta

import pytest

from breachgrid.alerts import service
from breachgrid.alerts.rules import CLOSED, MOVES, Severity, Status, may_move, worst
from breachgrid.identity.rules import Role
from breachgrid.platform.clock import now

URL = "/api/v1/alerts"


@pytest.fixture
def state(client, sign_in):
    sign_in(Role.VIEWER)
    return lambda: client.get("/api/v1/state").json()


@pytest.fixture
def handle(client, sign_in):
    """Changes an alert as an analyst, using its current version."""
    headers = {"X-CSRF-Token": sign_in(Role.ANALYST)}

    def _handle(alert_id: str, **change):
        version = client.get(f"{URL}/{alert_id}").json()["version"]
        return client.patch(f"{URL}/{alert_id}", json={"version": version, **change}, headers=headers)

    return _handle


def test_r2_only_a_valid_key_is_accepted(client, send, state, app):
    assert send().status_code == 202
    for key in ("", "bg_wrong"):
        assert send(key=key).status_code == 401
    app.state.alerts.disable_source("Test source")
    assert send().status_code == 401
    assert state()["alerts"][0]["count"] == 1


def test_r2_a_session_is_not_a_source_key(client, sign_in):
    csrf = sign_in(Role.ADMIN)
    assert client.post("/api/v1/ingest/alerts", json={}, headers={"X-CSRF-Token": csrf}).status_code == 401


@pytest.mark.parametrize(
    "bad",
    [
        {"severity": "extreme"},
        {"technique": "T11"},
        {"technique": "T1110; DROP"},
        {"occurred_at": "2026-01-02T03:04:05"},
        {"occurred_at": "0001-01-01T00:00:00+14:00"},
        {"title": "x" * 201},
        {"title": "   "},
        {"title": "a\x00b"},
        {"host": "a\x00b"},
        {"external_id": "a\x00b"},
        {"evidence": {"log": "x" * 16_400}},
        {"evidence": []},
        {"surprise": 1},
    ],
)
def test_r2_bad_alerts_are_refused(send, state, bad):
    assert send(**bad).status_code == 422
    assert state()["alerts"] == []


def test_r3_a_repeated_delivery_changes_nothing(send, state):
    first, second = send(external_id="same").json(), send(external_id="same", severity="critical").json()
    assert (first["repeated"], second["repeated"]) == (False, True)
    assert first["alert_id"] == second["alert_id"]
    (alert,) = state()["alerts"]
    assert (alert["count"], alert["severity"]) == (1, "medium")


def test_r4_ten_matching_alerts_show_as_one(send, state):
    for number in range(10):
        send(severity="high" if number == 4 else "low", host="SRV-Files-01" if number % 2 else "srv-files-01")
    (alert,) = state()["alerts"]
    assert alert["count"] == 10
    assert alert["severity"] == "high", "a group keeps its worst severity"


def test_r4_different_rule_or_device_is_a_different_alert(send, state):
    send(), send(rule="other"), send(host="srv-db-01")
    assert len(state()["alerts"]) == 3


def test_r5_closing_removes_the_alert_and_a_repeat_opens_a_new_one(send, state, handle):
    first = send().json()["alert_id"]
    handle(first, status="acknowledged")
    assert handle(first, status="resolved", note="Account locked").status_code == 200
    assert state()["alerts"] == []
    second = send().json()["alert_id"]
    assert second != first
    refused = handle(first, status="open", note="Again")
    assert refused.status_code == 409, "the newer alert already covers this problem"


def test_r7_unknown_devices_are_kept_as_unplaced(office, client, send, state):
    assert send(host="cam-lobby-2").json()["placed"] is False
    assert send(host="srv-files-01").json()["placed"] is True
    assert send(host="192.0.2.15", rule="by-address").json()["placed"] is True
    alerts = {alert["reported_host"]: alert for alert in state()["alerts"]}
    assert alerts["cam-lobby-2"]["asset_id"] is None
    unplaced = client.get(URL, params={"unplaced": True}).json()["items"]
    assert [alert["reported_host"] for alert in unplaced] == ["cam-lobby-2"]


REACH = {
    Status.OPEN: [],
    Status.ACKNOWLEDGED: ["acknowledged"],
    Status.IN_PROGRESS: ["acknowledged", "in_progress"],
    Status.RESOLVED: ["acknowledged", "resolved"],
    Status.FALSE_POSITIVE: ["false_positive"],
}


@pytest.mark.parametrize(("current", "target"), list(itertools.product(Status, Status)))
def test_r8_only_the_documented_moves_are_possible(send, handle, current, target):
    alert_id = send().json()["alert_id"]
    for step in REACH[current]:
        assert handle(alert_id, status=step, note="step").status_code == 200
    response = handle(alert_id, status=target.value, note="try")
    documented = {
        ("open", "acknowledged"),
        ("open", "false_positive"),
        ("acknowledged", "in_progress"),
        ("acknowledged", "resolved"),
        ("acknowledged", "false_positive"),
        ("in_progress", "resolved"),
        ("in_progress", "false_positive"),
        ("resolved", "open"),
        ("false_positive", "open"),
    }
    assert response.status_code == (200 if (current, target) in documented else 409)
    assert may_move(current, target) == ((current, target) in documented)


def test_r8_closing_and_reopening_need_a_reason(send, handle):
    alert_id = send().json()["alert_id"]
    assert handle(alert_id, status="false_positive", note="  ").status_code == 422
    assert handle(alert_id, status="false_positive", note="Test account").status_code == 200
    assert handle(alert_id, status="open").status_code == 422
    assert handle(alert_id, status="open", note="Not a test after all").status_code == 200


def test_r8_an_outdated_screen_cannot_overwrite(client, sign_in, send):
    alert_id = send().json()["alert_id"]
    headers = {"X-CSRF-Token": sign_in(Role.ANALYST)}
    change = {"version": 1, "status": "acknowledged"}
    assert client.patch(f"{URL}/{alert_id}", json=change, headers=headers).status_code == 200
    change["status"] = "in_progress"
    assert client.patch(f"{URL}/{alert_id}", json=change, headers=headers).status_code == 409


def test_r9_changes_are_in_the_history(client, send, handle):
    alert_id = send().json()["alert_id"]
    send()
    handle(alert_id, status="acknowledged", note="On it")
    history = client.get(f"{URL}/{alert_id}").json()["history"]
    assert [entry["action"] for entry in history] == ["alert.changed", "alert.received"]
    assert history[0]["detail"] == {"from": "open", "to": "acknowledged", "note": "On it"}


def test_assigning(client, send, handle, identity):
    people = {user.role: user.id for user in identity.list_users()}
    alert_id = send().json()["alert_id"]
    assert handle(alert_id, assignee_id=people[Role.ANALYST]).json()["assignee_id"] == people[Role.ANALYST]
    assert handle(alert_id, assignee_id=people[Role.VIEWER]).status_code == 422
    assert handle(alert_id, assignee_id="nobody").status_code == 422
    assert handle(alert_id, assignee_id=None).json()["assignee_id"] is None
    assert handle(alert_id).status_code == 422
    handle(alert_id, status="false_positive", note="x")
    assert handle(alert_id, assignee_id=people[Role.ANALYST]).status_code == 409
    assert handle(alert_id, note="A late remark").status_code == 200


def test_searching_pages_through_everything_once(office, client, sign_in, send):
    sign_in(Role.VIEWER)
    for number in range(7):
        send(
            rule=f"rule-{number}",
            severity="high" if number % 2 else "low",
            occurred_at=f"2026-01-0{number % 3 + 1}T00:00:00Z",
        )
    seen, page = [], None
    while True:
        params = {"limit": 3} | ({"page": page} if page else {})
        body = client.get(URL, params=params).json()
        seen += body["items"]
        page = body["next_page"]
        if page is None:
            break
    assert len({alert["id"] for alert in seen}) == len(seen) == 7
    assert [alert["last_seen_at"] for alert in seen] == sorted(
        (a["last_seen_at"] for a in seen), reverse=True
    )
    assert len(client.get(URL, params={"severity": ["high"]}).json()["items"]) == 3
    assert client.get(URL, params={"status": ["resolved", "false_positive"]}).json()["items"] == []
    rooms = {space["name"]: space["id"] for space in client.get("/api/v1/state").json()["spaces"]}
    assert len(client.get(URL, params={"room_id": rooms["Server room"]}).json()["items"]) == 7
    assert client.get(URL, params={"room_id": rooms["Finance"]}).json()["items"] == []
    for bad in ("nonsense", "é", "bm9zcGFjZQ=="):
        assert client.get(URL, params={"page": bad}).status_code == 422


def test_times_from_the_future_are_corrected(send, state):
    send(occurred_at="2999-01-01T00:00:00Z")
    assert state()["alerts"][0]["last_seen_at"] <= now().isoformat()


def test_old_data_is_removed(send, handle, app, client, monkeypatch):
    closed, still_open = send().json()["alert_id"], send(rule="other").json()["alert_id"]
    handle(closed, status="false_positive", note="x")
    alerts = app.state.alerts
    alerts.clean_up()
    assert client.get(f"{URL}/{closed}").status_code == 200
    monkeypatch.setattr(service, "now", lambda: now() + timedelta(days=181))
    alerts.clean_up()
    assert client.get(f"{URL}/{closed}").status_code == 404
    assert client.get(f"{URL}/{still_open}").status_code == 200


@pytest.mark.sqlite_only
def test_active_alerts_are_found_through_an_index(database):
    active = str(service._IS_ACTIVE)
    listed = "'" + "','".join(status.value for status in Status if status not in CLOSED) + "'"
    assert active == f"alerts.status IN ({listed})"
    same_problem = f"source_id = 'a' AND rule = 'b' AND lower(reported_host) = 'c' AND {active}"
    with database.read() as connection:
        for condition in (same_problem, active):
            plan = connection.exec_driver_sql(
                f"EXPLAIN QUERY PLAN SELECT * FROM alerts WHERE {condition}"
            ).all()
            assert "USING INDEX alerts_" in plan[0][3]


def test_severity_order_and_closed_states():
    assert worst(Severity.LOW, Severity.CRITICAL) == Severity.CRITICAL
    assert worst(Severity.HIGH, Severity.MEDIUM) == Severity.HIGH
    assert set(MOVES) == set(Status)
    assert {Status.RESOLVED, Status.FALSE_POSITIVE} == CLOSED
