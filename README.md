# SENTINEL-X

**See where in the building a security alert is happening.**

![Design concept: the server room glows red and the alert detail sits beside it](docs/images/concept.svg)

A security alert usually names a hostname or an IP address. Someone then has to work out where that machine is.
SENTINEL-X places every device in a 3D model of the building, so when an alert arrives, **the room lights up**.

> [!NOTE]
> **Status: the foundation (M0) works. The building does not exist yet.** You can sign in and see recent activity.
> The image above is a design concept. Progress is tracked by the milestones below.

## The first version

Version 0.1 does one job properly:

1. A source sends an alert.
2. SENTINEL-X matches it to a device, and the device to a room.
3. The room changes colour on every open screen, in under a second.
4. An analyst opens the room, sees the evidence and takes ownership.
5. The analyst resolves it, and the room returns to normal.

| Milestone | Delivers | State |
|---|---|---|
| M0 Foundation | Sign-in, roles, audit log, automatic checks | Done |
| M1 Core loop, v0.1 | The five steps above, with a sample office and demo mode | Next |
| M2 Real alerts, v0.2 | Wazuh connector, incidents, device import | Planned |
| M3 AI analyst, v0.3 | Plain-language explanations that cite their evidence | Planned |
| M4 Production, v1.0 | PostgreSQL, single sign-on, building editor, independent review | Planned |

## Run it

![The sign-in screen, with a line drawing of a two-floor building](docs/images/sign-in.png)

You need [Python](https://www.python.org/downloads/) 3.12 or newer and [Node.js](https://nodejs.org/) 22 or newer.

**Windows:** double-click `Start SENTINEL-X.bat`. The first start takes a few minutes, asks for your email and name,
and shows your password **once**.

**Linux and macOS,** with [uv](https://docs.astral.sh/uv/) installed:

```
cd frontend && npm ci && npm run build
cd ../backend && uv sync
uv run sentinel setup
uv run sentinel serve
```

Then open http://localhost:8400.

> [!WARNING]
> This is an early build. It answers only on your own computer, and refuses to start on a network address without
> HTTPS. Do not put real building or security data in it yet.

| Problem | Fix |
|---|---|
| Lost password | In `backend`, run `uv run sentinel reset-password --email you@example.com` |
| Port 8400 is in use or not allowed | Set `SENTINEL_PORT`, for example `set SENTINEL_PORT=8600`, and start again |
| Sign-in does not stick in Safari | Use Chrome, Edge or Firefox. Safari needs HTTPS for secure cookies |

## Design

| Document | Contents |
|---|---|
| [Product plan](docs/PLAN.md) | Users, requirements with acceptance tests, quality targets, risks |
| [Architecture](docs/ARCHITECTURE.md) | Modules, alert flow, live updates, failure behaviour, deployment |
| [Security design](docs/SECURITY-DESIGN.md) | Threats, controls, permissions, alert lifecycle, AI rules |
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

React, TypeScript and React Three Fiber on the front end. Python, FastAPI and SQLite on the back end, moving to
PostgreSQL by v1.0. One process, one command.

## Licence

No licence has been chosen yet, so all rights are reserved by the author.
