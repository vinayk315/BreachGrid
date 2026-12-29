"""The building, moving devices, and demo mode."""

import time

import pytest

from breachgrid import demo as demo_module
from breachgrid.demo import DEVICES, FLOORS, SCRIPT, Demo
from breachgrid.identity.rules import Role
from breachgrid.twin import service as twin
from breachgrid.twin.rules import free_spot


@pytest.fixture
def admin(client, sign_in):
    return {"X-CSRF-Token": sign_in(Role.ADMIN)}


def state(client):
    return client.get("/api/v1/state").json()


def test_r1_the_sample_office_loads(client, admin, office):
    data = state(client)
    kinds = [space["kind"] for space in data["spaces"]]
    assert (kinds.count("building"), kinds.count("floor"), kinds.count("room")) == (1, 2, 8)
    assert len(data["assets"]) == 10
    places = {(asset["room_id"], asset["position"]["x"], asset["position"]["z"]) for asset in data["assets"]}
    assert len(places) == 10, "no two devices stand in the same place"
    assert [person["role"] for person in data["people"]] == ["admin", "analyst", "viewer"]


def test_moving_a_device(client, admin, office):
    data = state(client)
    device = next(asset for asset in data["assets"] if asset["hostname"] == "ws-office-01")
    room = next(space for space in data["spaces"] if space["name"] == "Server room")
    url = f"/api/v1/assets/{device['id']}"
    moved = client.patch(
        url, json={"version": 1, "room_id": room["id"], "criticality": 4}, headers=admin
    ).json()
    assert (moved["room_id"], moved["criticality"], moved["version"]) == (room["id"], 4, 2)
    assert client.patch(url, json={"version": 1, "owner": "x"}, headers=admin).status_code == 409
    assert client.patch(url, json={"version": 2}, headers=admin).status_code == 422
    assert client.patch(url, json={"version": 2, "criticality": None}, headers=admin).status_code == 422
    floor = room["parent_id"]
    assert client.patch(url, json={"version": 2, "room_id": floor}, headers=admin).status_code == 422
    assert client.patch(url, json={"version": 2, "room_id": None}, headers=admin).json()["room_id"] is None


def test_a_full_room_still_accepts_a_device():
    taken = []
    for _ in range(40):
        taken.append(free_spot(4, 4, taken))
    assert len(set(taken)) == 5
    assert taken[-1] == (2, 2)


def play(app, client, admin):
    assert client.post("/api/v1/demo", headers=admin).status_code == 202


def wait_until(condition) -> None:
    for _ in range(200):
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError("this did not happen in time")


def test_r13_the_demo_loads_the_office_and_plays_an_intrusion(app, client, admin):
    app.state.demo._speed = 1000
    play(app, client, admin)
    expected = {(step.host, step.rule) for step in SCRIPT}
    wait_until(lambda: not app.state.demo._player.is_alive())
    data = state(client)
    assert len(data["alerts"]) == len(expected)
    guessing = next(alert for alert in data["alerts"] if alert["rule"] == "login-guessing")
    assert guessing["count"] == 14
    assert sum(alert["asset_id"] is None for alert in data["alerts"]) == 1
    assert max(alert["severity"] == "critical" for alert in data["alerts"])

    play(app, client, admin)  # a second run starts from a clean building
    wait_until(lambda: not app.state.demo._player.is_alive())
    again = state(client)
    assert len(again["alerts"]) == len(expected)
    assert not {alert["id"] for alert in again["alerts"]} & {alert["id"] for alert in data["alerts"]}
    assert len(again["assets"]) == 10


def test_the_demo_runs_once_at_a_time(app, client, admin):
    app.state.demo._speed = 0.01
    play(app, client, admin)
    assert client.post("/api/v1/demo", headers=admin).status_code == 409


def test_the_demo_stays_out_of_real_buildings(client, admin, database):
    with database.write() as connection:
        twin.add_space(connection, "building", "Real", None, (0, 0, 0), (1, 1, 1))
    assert client.post("/api/v1/demo", headers=admin).status_code == 409


def test_a_broken_script_is_logged(database, app, monkeypatch, caplog, office):
    monkeypatch.setattr(demo_module, "SCRIPT", (SCRIPT[0], None))
    demo = Demo(database, app.state.bus, app.state.alerts, speed=1000)
    demo.start("system")
    demo._player.join(5)
    assert "stopped early" in caplog.text


def test_demo_data_uses_reserved_addresses_only():
    documentation = ("192.0.2.", "198.51.100.", "203.0.113.")
    assert all(address.startswith(documentation) for _, address, *_ in DEVICES)
    rooms = {room[0] for _, floor in FLOORS for room in floor}
    assert {device[-1] for device in DEVICES} <= rooms
