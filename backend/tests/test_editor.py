"""Building editor and device import."""

import pytest

from breachgrid.identity.rules import Role
from breachgrid.twin.importing import read_devices
from breachgrid.twin.rules import Area, layout_problem


@pytest.fixture
def admin(client, sign_in):
    return {"X-CSRF-Token": sign_in(Role.ADMIN)}


@pytest.fixture
def add(client, admin):
    def _add(kind, name, parent=None, at=(0, 0), size=(10, 3, 10)):
        body = {
            "kind": kind,
            "name": name,
            "parent_id": parent,
            "position": {"x": at[0], "y": 0, "z": at[1]},
            "size": {"x": size[0], "y": size[1], "z": size[2]},
        }
        return client.post("/api/v1/spaces", json=body, headers=admin)

    return _add


@pytest.fixture
def floor(add):
    building = add("building", "HQ").json()["id"]
    return add("floor", "Ground", building).json()["id"]


@pytest.fixture
def load(client, admin):
    def _load(csv, apply=True):
        response = client.post("/api/v1/assets/import", json={"csv": csv, "apply": apply}, headers=admin)
        assert response.status_code == 200, response.text
        return response.json()

    return _load


def state(client):
    return client.get("/api/v1/state").json()


def test_building_from_nothing(client, admin, add, floor):
    building = next(space for space in state(client)["spaces"] if space["kind"] == "building")
    room = add("room", "Lab", floor, at=(0, 0), size=(5, 3, 5))
    assert room.status_code == 201
    assert add("room", "Office", floor, at=(5, 0), size=(5, 3, 5)).status_code == 201, (
        "rooms may share a wall"
    )
    second = add("floor", "First", building["id"]).json()
    assert second["position"]["y"] == 3.5, "floors stack by themselves"

    assert add("building", "Another").status_code == 409
    assert add("room", "Lost", building["id"]).status_code == 422
    assert add("floor", "Lost").status_code == 422
    assert add("room", "lab", floor, at=(0, 5), size=(2, 3, 2)).status_code == 409, (
        "names are unique on a floor"
    )
    overlap = add("room", "Extra", floor, at=(4, 4), size=(4, 3, 4))
    assert (overlap.status_code, overlap.json()["detail"]) == (409, "Extra overlaps Lab.")
    assert add("room", "Extra", floor, at=(8, 8), size=(4, 3, 4)).status_code == 409
    assert add("room", "Extra", floor, at=(-1, 0)).status_code == 422
    assert add("room", "Extra", floor, size=(0, 3, 4)).status_code == 422


def test_changing_spaces(client, admin, add, floor):
    lab = add("room", "Lab", floor, size=(5, 3, 5)).json()["id"]
    add("room", "Office", floor, at=(5, 0), size=(5, 3, 5))
    for number in range(4):
        body = {"hostname": f"pc-{number}", "kind": "workstation", "room_id": lab}
        assert client.post("/api/v1/assets", json=body, headers=admin).status_code == 201

    def change(space_id, **fields):
        return client.patch(f"/api/v1/spaces/{space_id}", json=fields, headers=admin)

    assert change(lab, name="Office").status_code == 409
    assert change(lab, name="Workshop").json()["name"] == "Workshop"
    assert change(lab).status_code == 422
    assert change(lab, size={"x": 6, "y": 3, "z": 5}).status_code == 409
    assert change(lab, size={"x": 2.5, "y": 3, "z": 5}).status_code == 200
    inside = [asset for asset in state(client)["assets"] if asset["room_id"] == lab]
    assert len(inside) == 4
    assert all(asset["position"]["x"] <= 2.5 for asset in inside), "devices stay inside a smaller room"
    assert change(floor, size={"x": 8, "y": 3, "z": 10}).status_code == 409, "the rooms would not fit"
    assert change(floor, size={"x": 12, "y": 3, "z": 10}).status_code == 200

    assert client.delete(f"/api/v1/spaces/{lab}", headers=admin).status_code == 204
    data = state(client)
    assert len(data["assets"]) == 4
    assert all(asset["room_id"] is None for asset in data["assets"])


def test_adding_a_device_places_its_waiting_alerts(client, admin, send, floor):
    send(host="new-pc")
    assert state(client)["alerts"][0]["asset_id"] is None
    body = {"hostname": "new-pc", "kind": "server", "ip": "192.0.2.9"}
    asset = client.post("/api/v1/assets", json=body, headers=admin).json()
    assert state(client)["alerts"][0]["asset_id"] == asset["id"]
    assert client.post("/api/v1/assets", json=body, headers=admin).status_code == 409
    assert client.post("/api/v1/assets", json={**body, "hostname": "x y"}, headers=admin).status_code == 422
    bad_address = {**body, "hostname": "z", "ip": "300.1.1.1"}
    assert client.post("/api/v1/assets", json=bad_address, headers=admin).status_code == 422

    assert client.delete(f"/api/v1/assets/{asset['id']}", headers=admin).status_code == 204
    assert state(client)["alerts"][0]["asset_id"] is None, "the alert is kept as unplaced"
    assert client.delete(f"/api/v1/assets/{asset['id']}", headers=admin).status_code == 404


def test_importing_devices(client, admin, office, load, send):
    send(host="new-srv")
    csv = (
        "Hostname,Kind,IP,Criticality,Owner,Floor,Room\n"
        "new-srv,server,192.0.2.200,4,IT,Floor 1,Server room\n"
        "SRV-FILES-01,server,192.0.2.15,4,IT,,Boardroom\n"  # these two swap addresses
        "srv-db-01,server,192.0.2.14,4,IT,,\n"
    )
    checked = load(csv, apply=False)
    assert (checked["added"], checked["updated"], checked["applied"]) == (1, 2, False)
    assert len(state(client)["assets"]) == 10, "checking saves nothing"
    assert load(csv)["applied"] is True
    data = state(client)
    assets = {asset["hostname"]: asset for asset in data["assets"]}
    rooms = {space["id"]: space["name"] for space in data["spaces"]}
    assert len(assets) == 11
    assert rooms[assets["srv-files-01"]["room_id"]] == "Boardroom"
    assert (assets["srv-files-01"]["ip"], assets["srv-db-01"]["ip"]) == ("192.0.2.15", "192.0.2.14")
    assert rooms[assets["srv-db-01"]["room_id"]] == "Server room", (
        "an empty room keeps the device where it is"
    )
    assert data["alerts"][0]["asset_id"] == assets["new-srv"]["id"]


def test_one_bad_line_saves_nothing(client, office, load):
    csv = "hostname,kind,ip,room\nok-1,server,,Finance\nbad,server,192.0.2.60,\nlost,server,,Cellar\n"
    result = load(csv)
    assert result["applied"] is False
    assert result["problems"] == [
        {"line": 3, "problem": "192.0.2.60 belongs to prn-office-01"},
        {"line": 4, "problem": "room 'Cellar' does not exist"},
    ]
    assert len(state(client)["assets"]) == 10


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", "missing column: hostname, kind"),
        ("hostname,kind", "there are no devices"),
        ("hostname,kind,color\na,server,red", "unknown column: color"),
        ("hostname,kind,kind\na,server,server", "appears twice"),
        ("hostname,kind\na,toaster", "kind must be one of"),
        ("hostname,kind\na b,server", "must not contain spaces"),
        ("hostname,kind\n,server", "1 to 253"),
        ("hostname,kind,ip\na,server,1.2.3", "not an IP address"),
        ("hostname,kind,criticality\na,server,9", "criticality must be"),
        ("hostname,kind,floor\na,server,Floor 1", "also needs a room"),
        ("hostname,kind\na,server\nA,server", "already on line 2"),
        ("hostname,kind\na,server,extra", "more values"),
        ("hostname,kind,owner\na,server," + "x" * 81, "owner must"),
    ],
)
def test_unreadable_files_are_explained(text, expected):
    rows, problems = read_devices(text)
    assert expected in problems[0].problem
    assert len(rows) <= 1


def test_files_from_excel_are_understood():
    rows, problems = read_devices(
        "\ufeffHostname;Kind;Owner\r\npc-1;Workstation;Team A, B\r\n\r\npc-2;printer;\r\n"
    )
    assert problems == []
    assert [(row.hostname, row.kind, row.owner) for row in rows] == [
        ("pc-1", "workstation", "Team A, B"),
        ("pc-2", "printer", None),
    ]


def test_replacing_the_sample_office(client, admin, add, app):
    app.state.demo._speed = 0.5
    client.post("/api/v1/demo", headers=admin)
    building = next(space for space in state(client)["spaces"] if space["kind"] == "building")
    while not state(client)["alerts"]:
        pass
    assert client.delete(f"/api/v1/spaces/{building['id']}", headers=admin).status_code == 204
    data = state(client)
    assert (data["spaces"], data["assets"], data["alerts"]) == ([], [], [])
    assert add("building", "Real").status_code == 201


def test_layout_rules():
    room = Area(0, 0, 5, 5)
    assert layout_problem((10, 10), {"A": room, "B": Area(5, 0, 5, 5)}) is None
    assert layout_problem((10, 10), {"A": room, "B": Area(4.9, 0, 5, 5)}) == "B overlaps A."
    assert layout_problem((4, 10), {"A": room}) == "A does not fit on the floor."
