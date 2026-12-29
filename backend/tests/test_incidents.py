import pytest

from breachgrid.identity.rules import Role

URL = "/api/v1/incidents"


@pytest.fixture
def analyst(client, sign_in):
    return {"X-CSRF-Token": sign_in(Role.ANALYST)}


@pytest.fixture
def make(client, analyst, send):
    def _make(count: int = 2):
        alerts = [send(rule=f"rule-{number}").json()["alert_id"] for number in range(count)]
        return client.post(
            URL, json={"title": "Break-in", "alert_ids": alerts}, headers=analyst
        ).json(), alerts

    return _make


@pytest.fixture
def change(client, analyst):
    def _change(incident_id, **fields):
        version = client.get(f"{URL}/{incident_id}").json()["version"]
        return client.patch(f"{URL}/{incident_id}", json={"version": version, **fields}, headers=analyst)

    return _change


def close_alert(client, analyst, alert_id):
    version = client.get(f"/api/v1/alerts/{alert_id}").json()["version"]
    body = {"version": version, "status": "false_positive", "note": "Test"}
    assert client.patch(f"/api/v1/alerts/{alert_id}", json=body, headers=analyst).status_code == 200


def test_the_life_of_an_incident(client, analyst, make, change):
    incident, alerts = make()
    assert sorted(incident["alert_ids"]) == sorted(alerts)
    assert client.get("/api/v1/state").json()["incidents"] == [incident]

    refused = change(incident["id"], status="closed", note="Done")
    assert refused.status_code == 409
    assert "2 still active" in refused.json()["detail"]
    for alert_id in alerts:
        close_alert(client, analyst, alert_id)
    assert change(incident["id"], status="closed").status_code == 422, "closing needs a note"
    assert change(incident["id"], status="closed", note="Accounts locked").json()["closed_at"]
    assert client.get("/api/v1/state").json()["incidents"] == []
    assert len(client.get(URL, params={"status": "closed"}).json()) == 1

    assert change(incident["id"], title="New").status_code == 409, "closed incidents do not change"
    assert change(incident["id"], note="A late remark").status_code == 200
    assert change(incident["id"], status="open", note="It is back").json()["closed_at"] is None

    detail = client.get(f"{URL}/{incident['id']}").json()
    assert len(detail["alerts"]) == 2
    actions = [entry["action"] for entry in detail["history"]]
    assert actions.count("incident.changed") == 3
    assert {"incident.opened", "alert.received", "alert.changed"} <= set(actions)
    assert [entry["seq"] for entry in detail["history"]] == sorted(
        (e["seq"] for e in detail["history"]), reverse=True
    )


def test_an_alert_belongs_to_one_incident(client, analyst, make, change, send):
    incident, alerts = make()
    again = client.post(URL, json={"title": "Other", "alert_ids": alerts[:1]}, headers=analyst)
    assert again.status_code == 409
    assert len(client.get(URL).json()) == 1, "a refused incident leaves nothing behind"
    extra = send(rule="extra").json()["alert_id"]
    changed = change(incident["id"], add_alerts=[extra], remove_alerts=alerts[:1]).json()
    assert sorted(changed["alert_ids"]) == sorted([alerts[1], extra])
    assert (
        client.post(URL, json={"title": "Other", "alert_ids": alerts[:1]}, headers=analyst).status_code == 201
    )


def test_refused_changes(client, analyst, make, change, identity):
    incident, _ = make()
    people = {user.role: user.id for user in identity.list_users()}
    assert incident["owner_id"] == people[Role.ANALYST]
    assert change(incident["id"], owner_id=people[Role.VIEWER]).status_code == 422
    assert change(incident["id"], owner_id=None).json()["owner_id"] is None
    assert change(incident["id"]).status_code == 422
    assert change(incident["id"], add_alerts=["nothing"]).status_code == 422
    stale = client.patch(f"{URL}/{incident['id']}", json={"version": 1, "title": "x"}, headers=analyst)
    assert stale.status_code == 409


def test_incidents_reach_open_screens(client, make, app):
    cursor = app.state.bus.cursor
    make()
    assert app.state.bus.since(cursor)[-1].name == "incident.changed"
