"""The Wazuh connector, with alerts in the format Wazuh 4.14 writes."""

import importlib.machinery
import importlib.util
import io
import json
import urllib.error

import pytest

from tests.test_platform import SCHEMA

SCRIPT = SCHEMA.parents[1] / "integrations" / "wazuh" / "custom-breachgrid"
BRUTE_FORCE = {
    "timestamp": "2026-12-01T10:20:30.123+0000",
    "rule": {
        "level": 10,
        "description": "sshd: brute force trying to get access to the system.",
        "id": "5712",
        "mitre": {"id": ["T1110"], "tactic": ["Credential Access"], "technique": ["Brute Force"]},
        "firedtimes": 1,
        "groups": ["syslog", "sshd"],
    },
    "agent": {"id": "001", "name": "srv-files-01", "ip": "192.0.2.14"},
    "manager": {"name": "wazuh.manager"},
    "id": "1796120430.51234",
    "full_log": "Dec  1 10:20:29 srv-files-01 sshd[1]: Failed password for root from 198.51.100.7 port 22",
    "data": {"srcip": "198.51.100.7", "dstuser": "root"},
    "location": "/var/log/auth.log",
}


@pytest.fixture(scope="module")
def connector():
    loader = importlib.machinery.SourceFileLoader("custom_breachgrid", str(SCRIPT))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("custom_breachgrid", loader))
    loader.exec_module(module)
    return module


def test_a_wazuh_alert_reaches_the_right_device(connector, office, send, client, sign_in):
    response = send(**connector.convert(BRUTE_FORCE))
    assert response.status_code == 202, response.text
    assert response.json()["placed"] is True
    sign_in()
    alert = client.get(f"/api/v1/alerts/{response.json()['alert_id']}").json()
    assert (alert["severity"], alert["technique"], alert["rule"]) == ("medium", "T1110", "wazuh-5712")
    assert alert["evidence"]["from"] == "198.51.100.7"


@pytest.mark.parametrize(
    "change",
    [
        {"rule": {"level": 3, "id": "1"}},
        {"rule": {"level": 15, "id": "2", "description": "x" * 500, "mitre": {"id": ["weird", "T1078.003"]}}},
        {
            "data": "unexpected",
            "full_log": "y" * 50_000,
            "syscheck": {"path": "/etc/passwd", "event": "modified"},
        },
        {"timestamp": "2026-12-01T10:20:30.123+0530"},
    ],
)
def test_unusual_alerts_are_accepted_too(connector, send, change):
    response = send(**connector.convert(BRUTE_FORCE | change))
    assert response.status_code == 202, response.text


def test_severity_groups(connector):
    levels = {
        0: "low",
        6: "low",
        7: "medium",
        11: "medium",
        12: "high",
        14: "high",
        15: "critical",
        16: "critical",
    }
    assert {level: connector.severity(level) for level in levels} == levels


class Answer(io.BytesIO):
    pass


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "no", None, None)


@pytest.mark.parametrize(
    ("answers", "calls", "code"),
    [
        ([Answer()], 1, 0),
        ([ConnectionRefusedError(), http_error(503), Answer()], 3, 0),
        ([http_error(401)], 1, 1),
        ([ConnectionRefusedError()] * 4, 4, 1),
    ],
)
def test_retries_and_reports(connector, monkeypatch, tmp_path, answers, calls, code):
    made = []

    def urlopen(request, timeout):
        made.append(request)
        answer = answers[len(made) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(connector.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(connector.time, "sleep", lambda _: None)
    monkeypatch.setattr(connector, "LOG", str(tmp_path / "log"))
    file = tmp_path / "alert"
    file.write_text(json.dumps(BRUTE_FORCE))
    assert connector.main(["custom-breachgrid", str(file), "bg_key", "http://localhost:8400/"]) == code
    assert len(made) == calls
    assert made[0].full_url == "http://localhost:8400/api/v1/ingest/alerts"
    if code:
        log = (tmp_path / "log").read_text()
        assert "1796120430.51234 was not delivered" in log
        assert "bg_key" not in log
