# Architecture decisions

Short records of choices that are expensive to reverse. To change one, add a new record that replaces it.

| # | Decision | Replaces in the original design |
|---|---|---|
| 1 | [Modular monolith in one process](#1-modular-monolith-in-one-process) | Kept, without the extra services |
| 2 | [SQLite first, PostgreSQL by v1.0](#2-sqlite-first-postgresql-by-v10) | PostgreSQL and TimescaleDB from day one |
| 3 | [Server-sent events for live updates](#3-server-sent-events-for-live-updates) | WebSocket with tickets |
| 4 | [Server-side sessions](#4-server-side-sessions) | JWT with rotating refresh tokens |
| 5 | [Three roles](#5-three-roles) | Ten roles plus building-level scoping |
| 6 | [Contract first](#6-contract-first) | Written API specification |
| 7 | [Room state is calculated](#7-room-state-is-calculated) | Status stored on each object |
| 8 | [An alert belongs to one incident](#8-an-alert-belongs-to-one-incident) | One-to-many in one document, many-to-many in another |
| 9 | [The model is an untrusted source](#9-the-model-is-an-untrusted-source) | AI answers shown as written |

## 1. Modular monolith in one process

**Context.** One developer builds and runs this. Each extra service adds setup, monitoring and failure modes.
**Decision.** One FastAPI process with module boundaries checked in CI. No Redis, Celery or RabbitMQ in v0.1.
**Consequences.** One command starts everything. Long tasks cannot run in the background until a worker is added,
so none are in v0.1. Boundaries must be kept honestly or splitting later becomes a rewrite.

## 2. SQLite first, PostgreSQL by v1.0

**Context.** v0.1 stores thousands of rows and has one writer.
**Decision.** SQLite in WAL mode behind SQLAlchemy and Alembic. PostgreSQL by v1.0, or earlier if a trigger in
[Architecture](../ARCHITECTURE.md#when-to-add-more) is met. From v0.2, CI runs the tests on both.
**Consequences.** No database server to install. Triggers and partial indexes need a PostgreSQL version, which is
why tests run on both before the switch.
**Update.** PostgreSQL is supported since M4, and every test runs on both. SQLite stays the default for one computer.
**Rejected.** PostgreSQL now: sound, but it slows every setup and demo for no benefit at this size.

## 3. Server-sent events for live updates

**Context.** Live data flows only from server to browser. The original chose WebSocket so that clients could subscribe
to topics, which one building does not need.
**Decision.** Server-sent events with a cursor. Every command stays a normal, audited REST request.
**Consequences.** Works with the session cookie, reconnects simply, and needs no ticket system. HTTP/2 is needed in
production, because browsers limit open HTTP/1.1 connections per site.
**Revisit when.** Clients must send frequent live messages, such as shared cursors.

## 4. Server-side sessions

**Context.** JWTs are useful when many services verify a token without a shared store. Here there is one process and one
database. Instant revocation matters more.
**Decision.** Random 256-bit token in a `__Host-` cookie, with only its hash in the database.
**Consequences.** Sign-out and account disabling take effect on the next request. Each request costs one indexed lookup.
Single sign-on in v1.0 ends in the same kind of session.

## 5. Three roles

**Context.** Ten roles describe a large organisation that does not use the product yet.
**Decision.** Viewer, analyst and admin, with every permission in one table in code.
**Consequences.** The full role and route matrix can be tested. Building-level scoping will be added at the module
boundary when there is a second building.

## 6. Contract first

**Context.** The original documents drifted apart. Prose cannot be tested.
**Decision.** `contracts/openapi.yaml` and `contracts/schema.sql` are the source of truth, and CI checks both. Prose
explains why, and never repeats field lists.
**Consequences.** A behaviour change starts with the contract. Documents stay short.

## 7. Room state is calculated

**Context.** The colour of a room is the product's main claim. If it is wrong once, people stop trusting it.
**Decision.** Calculate it from active alerts every time. Never store it.
**Consequences.** It cannot disagree with the alert list. An index keeps it fast at the sizes in Q2.

## 8. An alert belongs to one incident

**Context.** The original documents disagreed on this. If an alert could be in two incidents, both could look unfinished because of
it, and nobody would own it.
**Decision.** One incident at most, enforced by the primary key of `incident_alerts`. An incident closes only when its alerts are closed.
**Consequences.** Moving an alert means removing it from one incident and adding it to another.

## 9. The model is an untrusted source

**Context.** Alert text is chosen by attackers, and no prompt reliably stops a model from obeying it.
**Decision.** The model gets no tools and no instructions from alerts. Its answer is checked in ordinary code before anyone sees it.
**Consequences.** Some correct sentences are removed. That is better than showing one misleading verdict.
