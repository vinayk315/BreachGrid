"""Proves that a real Wazuh alert lights the right room. Needs Docker. Run from the backend folder:

    uv run python ../tools/wazuh_test.py

It starts BreachGrid with the sample office and a Wazuh manager named after a sample server. Then it writes failed logins to a
log file, and waits for Wazuh's own brute-force rule to reach the Server room.
"""

import http.client
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from breachgrid.alerts.service import Alerts
from breachgrid.demo import load_sample_office
from breachgrid.identity.access import COOKIE
from breachgrid.identity.rules import Role
from breachgrid.identity.service import Identity
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus

IMAGE = "wazuh/wazuh-manager:4.14.12"
CONTAINER, HOST, PORT = "breachgrid-wazuh-test", "srv-files-01", 8497
CONNECTOR = Path(__file__).resolve().parents[1] / "integrations" / "wazuh" / "custom-breachgrid"
BRUTE_FORCE = "wazuh-5712"


def docker(*arguments: str, check: bool = True, text: str | None = None) -> str:
    result = subprocess.run(["docker", *arguments], input=text, capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(f"docker {arguments[0]} failed: {result.stderr.strip()}")
    return result.stdout


def inside(script: str, check: bool = True, text: str | None = None) -> str:
    return docker("exec", "-i", CONTAINER, "sh", "-c", script, check=check, text=text)


def wait_for(what: str, seconds: int, ready):
    for _ in range(seconds):
        if value := ready():
            print(f"ok    {what}")
            return value
        time.sleep(1)
    raise RuntimeError(f"not in {seconds} s: {what}")


def start_wazuh(key: str) -> None:
    docker(
        "run",
        "-d",
        "--name",
        CONTAINER,
        "--hostname",
        HOST,
        "--add-host",
        "host.docker.internal:host-gateway",
        IMAGE,
    )
    running = "/var/ossec/bin/wazuh-control status | grep -q 'wazuh-analysisd is running' && echo yes"
    wait_for("Wazuh starts", 180, lambda: inside(running, check=False).strip())
    docker("cp", str(CONNECTOR), f"{CONTAINER}:/var/ossec/integrations/custom-breachgrid")
    configuration = f"""
<ossec_config>
  <integration>
    <name>custom-breachgrid</name>
    <hook_url>http://host.docker.internal:{PORT}</hook_url>
    <api_key>{key}</api_key>
    <level>5</level>
    <alert_format>json</alert_format>
  </integration>
  <localfile>
    <log_format>syslog</log_format>
    <location>/var/log/test-auth.log</location>
  </localfile>
</ossec_config>
"""
    inside("cat >> /var/ossec/etc/ossec.conf", text=configuration)
    inside(
        "touch /var/log/test-auth.log && chmod 644 /var/log/test-auth.log && "
        "chown root:wazuh /var/ossec/integrations/custom-breachgrid && "
        "chmod 750 /var/ossec/integrations/custom-breachgrid && /var/ossec/bin/wazuh-control restart"
    )
    wait_for("Wazuh restarts with the connector", 120, lambda: inside(running, check=False).strip())
    time.sleep(10)  # the log reader starts last


def write_failed_logins() -> None:
    stamp = datetime.now(UTC).strftime("%b %e %H:%M:%S")
    lines = "".join(
        f"{stamp} {HOST} sshd[{4000 + n}]: Failed password for invalid user admin{n} from 198.51.100.7 port {40000 + n} ssh2\n"
        for n in range(12)
    )
    inside("cat >> /var/log/test-auth.log", text=lines)


def main() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        database = Database(Path(folder) / "breachgrid.db")
        database.migrate()
        password = "watching the lab logs"
        Identity(database).add_user("ci@example.com", "CI", Role.VIEWER, password)
        _, key = Alerts(database, EventBus()).add_source("Wazuh")
        with database.write() as connection:
            load_sample_office(connection)
        database.close()
        settings = {
            "BREACHGRID_DATA_DIR": folder,
            "BREACHGRID_PORT": str(PORT),
            "BREACHGRID_HOST": "0.0.0.0",  # reachable from the container; this is a throwaway machine
            "BREACHGRID_BEHIND_TLS": "true",
        }
        service = subprocess.Popen([sys.executable, "-m", "breachgrid", "serve"], env=os.environ | settings)
        try:
            time.sleep(3)
            connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
            body = json.dumps({"email": "ci@example.com", "password": password})
            connection.request("POST", "/api/v1/session", body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            response.read()
            cookie = response.getheader("Set-Cookie").split(";")[0].removeprefix(f"{COOKIE}=")

            def state() -> dict:
                # Wazuh needs minutes to start, and an idle connection does not live that long.
                connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
                connection.request("GET", "/api/v1/state", headers={"Cookie": f"{COOKIE}={cookie}"})
                return json.loads(connection.getresponse().read())

            start_wazuh(key)
            write_failed_logins()
            find = lambda: next((a for a in state()["alerts"] if a["rule"] == BRUTE_FORCE), None)  # noqa: E731
            alert = wait_for("Wazuh's brute-force alert arrives", 90, find)
            now = state()
            asset = next(asset for asset in now["assets"] if asset["id"] == alert["asset_id"])
            room = next(space for space in now["spaces"] if space["id"] == asset["room_id"])
            assert (asset["hostname"], room["name"]) == (HOST, "Server room")
            print(
                f"ok    it is in the {room['name']}: {alert['title']} ({alert['severity']}, {alert['technique']})"
            )
            return 0
        except (RuntimeError, AssertionError) as error:
            print(f"FAIL  {error}")
            print(inside("tail -20 /var/ossec/logs/integrations.log /var/ossec/logs/ossec.log", check=False))
            print(inside("tail -3 /var/ossec/logs/alerts/alerts.json", check=False))
            return 1
        finally:
            service.terminate()
            docker("rm", "-f", CONTAINER, check=False)


if __name__ == "__main__":
    raise SystemExit(main())
