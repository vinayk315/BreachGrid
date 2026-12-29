# Operations

For running BreachGrid on a server for a team. To try it on your own computer, use the [README](../README.md) instead.

> [!IMPORTANT]
> No independent security review has been done. Do one before you put real building data on a server that others can reach.

## Install

You need a Linux server with Docker, and a name such as `breachgrid.example.com` that points to it.

```
cd deploy
cp .env.example .env        # fill in SITE and DB_PASSWORD
docker compose build
docker compose run --rm app python -m breachgrid setup
docker compose up -d
```

This starts BreachGrid, PostgreSQL and a proxy that gets its HTTPS certificate by itself. CI starts the same setup on every
change, signs in over HTTPS, and restores a backup.

| Part | Reachable from |
|---|---|
| Proxy, ports 80 and 443 | Everywhere |
| BreachGrid | The proxy only |
| PostgreSQL | BreachGrid only |

Run **one** copy of the `app` service. Live updates and sign-in limits are kept in memory, so a second copy would miss events.

## Users

Run these in `deploy`, with `docker compose exec app` in front:

| Task | Command |
|---|---|
| Add someone with a password | `python -m breachgrid add-user --email sam@example.com --name Sam --role analyst` |
| Add someone with a company account | the same, with `--sso` at the end |
| Remove access at once | `python -m breachgrid disable-user --email sam@example.com` |
| New password | `python -m breachgrid reset-password --email sam@example.com` |
| Allow a system to send alerts | `python -m breachgrid add-source --name Wazuh` |

## Company sign-in

Works with services that support OpenID Connect and mark email addresses as verified, such as Google Workspace, Okta, Auth0 and
Keycloak. It is tested against a stand-in service, not yet against each of these.

1. In your company's service, register a web application. Its return address is
   `https://YOUR-NAME/api/v1/session/company/callback`.
2. Fill in the `BREACHGRID_SSO_` settings in `.env`, then run `docker compose up -d`.
3. Add each person with `--sso`. A company account alone gives no access.
4. When it works, set `BREACHGRID_PASSWORD_SIGN_IN=false` to turn passwords off.

Microsoft Entra ID does not send the `email_verified` claim by default, so sign-in is refused until you add it as an optional claim.

## Backup and restore

```
docker compose exec -T db pg_dump -U breachgrid --clean --if-exists breachgrid > backup-$(date +%F).sql
```

Run this every night, and copy the file to another machine. It contains the building map, so protect it like the server. To
restore, follow the same steps as [deploy/test.sh](../deploy/test.sh).

With the SQLite file, use `breachgrid backup --to FILE`.

## Watching the audit log

`python -m breachgrid verify-audit` fails if anyone changed history. Run it daily, and keep the hash of the newest entry on another
machine. Without that copy, someone who controls the server could rewrite the whole log.

## Updating

```
git pull
docker compose build
docker compose run --rm app python -m breachgrid setup     # updates the database, keeps your data
docker compose up -d
```

Make a backup first. There is no automatic way back to an older version.

## Monitoring

| Check | Meaning |
|---|---|
| `/health/live` | The process runs |
| `/health/ready` | It can serve requests, and the database matches this version |
| `BREACHGRID_METRICS_PORT` | Turns on `/metrics` for Prometheus, on 127.0.0.1 inside the container |
