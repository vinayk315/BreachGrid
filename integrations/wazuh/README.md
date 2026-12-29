# Wazuh connector

Every Wazuh alert at or above a level you choose appears in BreachGrid, in the room of the affected machine.

CI proves this on every change: it starts a real Wazuh manager, writes failed logins to a log file, and checks that the
right room receives the alert.

## Before you start

- BreachGrid is running and has a building.
- Each device in BreachGrid has **the same hostname as its Wazuh agent**. Other alerts still arrive, as unplaced.

## Install

1. In the `backend` folder of BreachGrid, create a key. It is shown once.

   ```
   uv run breachgrid add-source --name Wazuh
   ```

2. Copy the connector into the Wazuh manager. For the Docker single-node setup, run this in this folder:

   ```
   docker cp custom-breachgrid single-node-wazuh.manager-1:/var/ossec/integrations/custom-breachgrid
   docker exec single-node-wazuh.manager-1 chown root:wazuh /var/ossec/integrations/custom-breachgrid
   docker exec single-node-wazuh.manager-1 chmod 750 /var/ossec/integrations/custom-breachgrid
   ```

3. Add this inside `<ossec_config>` in the manager's configuration. With Docker, that is
   `config/wazuh_cluster/wazuh_manager.conf` in the `single-node` folder.

   ```xml
   <integration>
     <name>custom-breachgrid</name>
     <hook_url>http://host.docker.internal:8400</hook_url>
     <api_key>THE KEY FROM STEP 1</api_key>
     <level>5</level>
     <alert_format>json</alert_format>
   </integration>
   ```

4. Restart the manager: `docker restart single-node-wazuh.manager-1`

`host.docker.internal` is how a container reaches your own computer with Docker Desktop. On another machine, use the HTTPS
address of BreachGrid instead. The key must never travel over plain HTTP on a network.

## Severity

| Wazuh level | BreachGrid |
|---|---|
| 0 to 6 | Low |
| 7 to 11 | Medium |
| 12 to 14 | High |
| 15 and above | Critical |

## If alerts do not arrive

Look in the manager for the reason:

```
docker exec single-node-wazuh.manager-1 tail /var/ossec/logs/integrations.log
```

| Message | Meaning |
|---|---|
| `HTTP Error 401` | The key is wrong or the source was disabled |
| `HTTP Error 400` | BreachGrid does not know the address you used. Add its host name to `BREACHGRID_ALLOWED_HOSTS` |
| `Connection refused` | BreachGrid is not running, or the port is different |
