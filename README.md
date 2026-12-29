# BreachGrid

**See where in the building a security alert is happening.**

![A simulated break-in: rooms light up as alerts arrive, and opening one flies to the room](docs/images/simulation.gif)

A security alert usually names a hostname or an IP address. Someone then has to work out where that machine is.
BreachGrid places every device in a 3D model of the building, so when an alert arrives, **the room lights up**.

> [!NOTE]
> **Status: working, and not yet reviewed for production.** The recording shows the running product playing its built-in
> simulation. CI also proves the path from a real Wazuh server to the right room.

## What it does

1. A source sends an alert.
2. BreachGrid matches it to a device, and the device to a room.
3. The room changes colour on every open screen, in under a second.
4. An analyst opens the room, sees the evidence and takes ownership.
5. The analyst resolves it, and the room returns to normal.

| Milestone | Delivers | State |
|---|---|---|
| M0 Foundation | Sign-in, roles, audit log, automatic checks | Done |
| M1 Core loop, v0.1 | The five steps above, with a sample office and demo mode | Done |
| M2 Real alerts, v0.2 | Wazuh connector, incidents, device import, building editor | Done |
| M3 AI analyst, v0.3 | Plain-language explanations that cite their evidence | Done |
| M4 Production | PostgreSQL, company sign-in, automatic HTTPS, tested restore | Done, except an [outside review](docs/PLAN.md#what-is-left-before-calling-it-10) |

## Run it

You need [Python](https://www.python.org/downloads/) 3.12 or newer and [Node.js](https://nodejs.org/) 22 or newer.

**Windows:** double-click `Start BreachGrid.bat`. The first start takes a few minutes, asks for your email and name,
and lets you choose a password.

**Linux and macOS,** with [uv](https://docs.astral.sh/uv/) installed:

```
cd frontend && npm ci && npm run build
cd ../backend && uv sync
uv run breachgrid setup
uv run breachgrid serve
```

Then open http://localhost:8400, sign in and choose **Load the sample office**. A simulated break-in moves through
the building for about 35 seconds. Nothing on your network is touched.

![An open alert, with the affected server highlighted in its room](docs/images/alert.png)

### Things to try

1. Open the critical alert. The view flies to the server room.
2. Choose **Take this alert**. A room pulses while a serious alert in it has no owner, and stops once all are taken.
3. Choose **Resolve** and explain what you did. When the last alert closes, the room turns dark again.
4. Open a second browser window beside the first, and watch both change together.
5. Switch to **Table**. Everything works there too, with the keyboard alone.

### Use it for real

| I want to | How |
|---|---|
| Use my own building | **Edit**, then **Remove building**. Then draw your floors and rooms |
| Add many devices | **Edit**, then **Import devices** with a CSV file |
| Receive Wazuh alerts | [Wazuh connector](integrations/wazuh/README.md) |
| Have alerts explained | [AI analyst](docs/AI-ANALYST.md), free on your own computer |
| Run it on a server for a team | [Operations](docs/OPERATIONS.md) |
| Handle related alerts together | Open an alert, then **Incident**, then **Add** |

### Send your own alert

In `backend`, run `uv run breachgrid add-source --name "My script"` to get a key. Then:

```
curl http://localhost:8400/api/v1/ingest/alerts -H "Authorization: Bearer YOUR_KEY" -H "Content-Type: application/json" -d "{\"external_id\":\"1\",\"host\":\"ws-eng-01\",\"rule\":\"test\",\"title\":\"My first alert\",\"severity\":\"high\",\"occurred_at\":\"2026-01-01T00:00:00Z\"}"
```

> [!WARNING]
> No independent security review has been done. Started this way, it answers only on your own computer. Do not put real
> building data on a server that others can reach before such a review.

| Problem | Fix |
|---|---|
| Lost password | In `backend`, run `uv run breachgrid reset-password --email you@example.com` |
| Port 8400 is in use or not allowed | Set `BREACHGRID_PORT`, for example `set BREACHGRID_PORT=8600`, and start again |
| Sign-in does not stick in Safari | Use Chrome, Edge or Firefox. Safari needs HTTPS for secure cookies |

## Measured

| Target | Limit | Measured |
|---|---|---|
| Alert sent to shown on 5 screens, 95th percentile | 1 s | 13 ms |
| Loading the building with 500 devices and 50,000 stored alerts, 95th percentile | 200 ms | 31 ms |
| Burst of 1,000 alerts, none lost | 10 s | 5 s |

Measured with [tools/load_test.py](tools/load_test.py) on one Linux machine, with the service and the test on the same
computer. CI repeats it on every change. The time a screen needs to draw is not included. The 3D frame rate target has
**not been measured yet**, because it needs an ordinary laptop with a graphics chip.

## Design

| Document | Contents |
|---|---|
| [Product plan](docs/PLAN.md) | Users, requirements with acceptance tests, quality targets, risks |
| [Architecture](docs/ARCHITECTURE.md) | Modules, alert flow, live updates, failure behaviour, deployment |
| [Security design](docs/SECURITY-DESIGN.md) | Threats, controls, permissions, alert lifecycle, AI rules |
| [AI analyst](docs/AI-ANALYST.md) | How to turn it on, what it receives, and its limits |
| [Operations](docs/OPERATIONS.md) | Server setup, company sign-in, backup, updates |
| [Decisions](docs/adr/README.md) | What was chosen, what was rejected, and why |
| [API contract](contracts/openapi.yaml) | OpenAPI 3.1 |
| [Database schema](contracts/schema.sql) | Tables, constraints and triggers |
| [Original vision](docs/archive/vision-2026-07/README.md) | The full enterprise design, kept for later versions |

The contracts are tested, not just written:

```
cd backend
uv run python ../tools/check_contracts.py
```

## Principles

- **A picture must answer faster than a table.** If the 3D view does not, it gets redesigned.
- **Never hide an alert.** One that cannot be placed in a room is listed as unplaced.
- **Never show stale data as current.** Losing the server is shown within 10 seconds.
- **AI explains and never acts.** It reads only, cites its evidence and is off by default.
- **No tracking of people.** Rooms show devices, not who is in them.

## Technology

React, TypeScript and React Three Fiber on the front end. Python and FastAPI on the back end, with SQLite
on one computer and PostgreSQL on a team server. One process, one command.

## Licence

No licence has been chosen yet, so all rights are reserved by the author.
