# Architecture

**Style:** modular monolith. One deployable process with strict internal boundaries, so a part can be
split out later without a rewrite. Decisions and their reasons are in [adr/](adr/README.md).

## Context

```mermaid
flowchart LR
  A[Security analyst] -->|browser| S
  D[Administrator] -->|browser, command line| S
  W[Alert sources<br/>demo player, scripts<br/>Wazuh from v0.2] -->|HTTPS, source key| S
  S[BreachGrid] --> DB[(Database)]
  S -.->|from v0.3, read only| L[Language model]
```

## Inside the process

```mermaid
flowchart TB
  UI[React web app<br/>3D building, list, detail panel]
  subgraph API[FastAPI process]
    H[HTTP routes<br/>validation, sign-in, permissions]
    subgraph M[Modules]
      I[identity<br/>users, sessions, roles]
      T[twin<br/>spaces, assets]
      A[alerts<br/>intake, grouping, lifecycle]
      U[audit]
    end
    B[In-process event bus]
    R[Live stream]
  end
  DB[(SQLite, later PostgreSQL)]
  UI -->|REST| H
  H --> I & T & A
  A --> B --> R -->|server-sent events| UI
  I & T & A --> U
  M --> DB
```

### Module rules

1. A module owns its tables. No other module reads or writes them directly.
2. Modules call each other only through the functions in their `service.py`.
3. Business rules do not import FastAPI or SQLAlchemy, so they can be tested without either.
4. An import check in CI enforces rules 1 to 3.

## How an alert reaches the screen

```mermaid
sequenceDiagram
  participant S as Source
  participant A as Alerts
  participant T as Twin
  participant D as Database
  participant L as Live stream
  participant B as Browsers
  S->>A: POST /api/v1/ingest/alerts (source key)
  A->>A: Validate, limit size and rate
  A->>T: Find asset by hostname, then IP address
  T-->>A: Asset, or none (unplaced)
  A->>D: One transaction: insert or increase count, audit entry
  A-->>S: 202 with alert id
  A->>L: alert.changed (after commit)
  L->>B: Event with cursor
  B->>B: Recolour one room
```

An event is published only **after** the transaction commits, so a screen never shows something that was
not saved.

## Live updates

1. The browser loads `GET /api/v1/state`, a full snapshot with a `cursor`.
2. It opens `GET /api/v1/stream?after=<cursor>` and applies each event in order.
3. After a dropped connection it reconnects with the last cursor it saw.
4. If the server no longer holds that cursor, it sends `reset` and the browser loads a new snapshot.

A heartbeat is sent every 5 seconds. With none for 10 seconds, the page shows **Connection lost, data may be
out of date** and dims the building. Out-of-date green is more dangerous than no colour at all.

## State rules

- **Room and device colour is calculated from active alerts and never stored.** A stored copy could disagree
  with the alerts it came from.
- Active means `open`, `acknowledged` or `in_progress`.
- A repeat matches on source, rule and device while an alert is active. After it closes, a repeat opens a new one.
- A group of repeats keeps its worst severity and its latest evidence.
- Every edit sends the `version` it was based on. If someone else changed it first, the server answers 409.

## When something fails

| Failure | Behaviour |
|---|---|
| Unknown device in an alert | Stored and listed under **Unplaced** |
| Database unavailable | Intake answers 503 so the source retries; readiness check fails |
| Alert flood | Per-source limit answers 429 with `Retry-After`; other sources are unaffected |
| Browser cannot render 3D | The list view opens. No task needs 3D |
| Process restart | Alerts are safe in the database; browsers reconnect and receive `reset` |
| Language model unavailable (v0.3) | The explanation panel says so. Nothing else is affected |

## Front end

| Concern | Choice |
|---|---|
| Framework | React, TypeScript, Vite |
| 3D | React Three Fiber, one instanced mesh per device type |
| Server data | TanStack Query for requests; one small store applies stream events |
| API types | Generated from [`contracts/openapi.yaml`](../contracts/openapi.yaml), never written by hand |
| Look | Colours, type and motion rules from the [design bible](archive/vision-2026-07/02_UI_UX_Design_Bible.md) |

One screen with three regions: the building, a ranked alert list and a detail panel. Selecting a room, a device
or a list row selects the same thing everywhere. Severity is always shown with an icon and a word as well as
a colour.

## Repository layout

```text
backend/
  breachgrid/
    identity/ twin/ alerts/ incidents/ assistant/ audit/ live/   one folder per module
    editor.py                        building changes and import
    demo.py                          sample office and simulation
    platform/                        settings, database, event bus, logging
    main.py
  migrations/
  tests/
frontend/src/
  features/ building/ alerts/ incidents/ assistant/ editor/ live/ session/ activity/ workspace/
  shared/
contracts/                           openapi.yaml, schema.sql
tools/                               checks run in CI
docs/
```

## Deployment

| | One computer | Team server |
|---|---|---|
| Start with | `Start BreachGrid.bat` or `breachgrid serve` | [deploy/compose.yaml](../deploy/compose.yaml) |
| Database | SQLite file | PostgreSQL |
| HTTPS | Not needed, answers on 127.0.0.1 only | Proxy with automatic certificates |
| Backup | `breachgrid backup` | `pg_dump`, restore tested in CI |

Both run **exactly one process**, because live events stay in memory. Start-up fails if more than one worker is configured. A second
copy would need events to travel through the database, for example with PostgreSQL `LISTEN/NOTIFY`.

## Observability

- Structured JSON logs with a request ID. Secrets, session tokens and alert bodies are never logged.
- `/health/live` means the process is running. `/health/ready` means it can serve requests.
- `/metrics` exposes alerts accepted, rejected and unplaced, intake time and open streams.
  It is off by default and answers only on 127.0.0.1, on a separate port.

## Quality gates

A pull request merges only when all of these pass:

| Gate | Tools |
|---|---|
| Format, lint, types | Ruff, mypy strict, ESLint, `tsc` |
| Tests | pytest, Vitest, Playwright for the core loop |
| Contracts | `tools/check_contracts.py`; responses are tested against the OpenAPI file |
| Security | Dependency audit, secret scan, static analysis |
| Budgets | Bundle size, API latency, frame rate on the 500-device scene |

## When to add more

Each upgrade waits for its trigger. This keeps the design ready without carrying the cost early.

| Add | When |
|---|---|
| A second copy, with `LISTEN/NOTIFY` | One process cannot serve everyone, or updates must not interrupt anyone |
| Background worker | A task takes longer than 2 s (AI explanations, imports) |
| Redis | PostgreSQL notifications measurably limit live updates |
| Time-series storage | Real sensors arrive |
| Separate AI service | Its scaling or security needs differ from the rest |
