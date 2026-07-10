# SENTINEL-X — Backend Engineering Handbook
Version 1.0 · Operationalizes the SDD, DDD, API & WebSocket Spec, and Frontend Engineering Blueprint into backend engineering practice. No architecture, UI, database, API, or frontend decision is re-opened here except where the consistency review below resolves an underspecified gap.

---

## 0. Cross-Document Consistency Review
Performed against all five prior documents before writing anything else.

| # | Finding | Type | Resolution |
|---|---|---|---|
| 1 | **DDD still carries two unpatched conflicts** with the authoritative SDD (alert↔incident cardinality: 1:N in the DDD vs. the SDD's deliberate M:N; AI data shape: flat request/response log vs. the SDD's conversational `ai_conversations`/`ai_messages`) — first flagged when the API spec was written, never patched. | Carried-forward, still open | This handbook adopts the **authoritative SDD's model throughout** (M:N via a join, conversational AI) — same resolution the API spec and Frontend Blueprint already made. The DDD itself is the one artifact still needing an actual edit; noted again in §77. |
| 2 | **Redis and RabbitMQ overlap.** Both appear in this phase's stack, and both can serve as a Celery broker — undirected, that's two message systems doing an overlapping job, doubling operational and security surface for no benefit at this scale. | New — duplicated responsibility | **Split by actual strength, not by inclusion in the list:** Redis keeps every role already established (Celery broker, cache, WS pub/sub backplane, rate-limit counters, revocation cache). RabbitMQ's role is narrowed specifically to **MQTT protocol termination** for the future ESP32/IoT device fleet (via RabbitMQ's native MQTT plugin) — a job Redis has no equivalent for. Detailed in §32/§36. |
| 3 | **"Event Bus" (§35) risked being read as a fourth messaging system.** | New — naming/scope ambiguity | Clarified in §35: it's the in-process domain-event dispatch pattern, not a new physical broker. It fans out to Celery (async work) and Redis Pub/Sub (realtime push) depending on what each consumer needs — no new infrastructure. |
| 4 | **Frontend Blueprint verified, not assumed, consistent.** Its data layer was built against the API & WebSocket Spec, not the DDD directly — so it already reflects the correct M:N/conversational shape without needing any change. | Confirmed, no action | No resolution needed — checked, not just assumed. |
| 5 | **Correlation ID, proposed frontend-side, wired in backend-side.** The Frontend Blueprint recommended a client-generated request-correlation ID for error-tracker-to-backend matching. | New — small, additive | This handbook adopts it as the same ID Structlog and OpenTelemetry use for request-scoped log/trace correlation (§21/§68) — one ID, generated client-side if present, generated server-side as fallback if absent. Not a new mechanism invented twice. |
| 6 | **`dashboard/layout` endpoint**, flagged as a small gap by the Frontend Blueprint. | Confirmed, trivial | Backend-side this is an ordinary per-user JSONB-backed resource, same shape as `notification_preferences` — no special handling required, noted for completeness. |

---

## 1. Executive Summary
This is the handbook a backend engineer reads before touching the repository: how requests flow through layers, where business rules live vs. where the database enforces them as a backstop, how async work is dispatched and by which broker, how telemetry and AI conversations move through the system end to end, and what "done" means for a PR. It assumes the SDD (why), DDD (what data), API spec (what contract), and UI/UX Bible (what experience) have already been read — this document is the *how*.

## 2. Backend Architecture
```mermaid
flowchart TB
    subgraph Edge
        NGINX[NGINX / Uvicorn workers]
    end
    subgraph App[Application Process]
        MW[Middleware stack §26]
        ROUTERS[FastAPI Routers — thin]
        APP_LAYER[Application Layer — use cases]
        DOMAIN[Domain Layer — pure business rules]
    end
    subgraph Infra[Infrastructure Layer]
        REPO[Repositories — SQLAlchemy]
        LLMG[LLM Gateway]
        REDIS_C[Redis client]
        MQ_C[RabbitMQ/MQTT client]
    end
    subgraph Data
        PG[(PostgreSQL + TimescaleDB)]
        REDIS[(Redis)]
        RMQ[(RabbitMQ)]
    end

    NGINX --> MW --> ROUTERS --> APP_LAYER --> DOMAIN
    APP_LAYER --> REPO --> PG
    APP_LAYER --> LLMG
    APP_LAYER --> REDIS_C --> REDIS
    MQ_C --> RMQ
```
Dependencies point inward only: Infrastructure depends on Application depends on Domain; Domain depends on nothing (SDD §9's Clean Architecture commitment, unchanged — this is the enforcement mechanism behind it, not a new decision).

## 3. Domain-Driven Design (as applied, not textbook)
SENTINEL-X borrows DDD's vocabulary — entities, value objects, a ubiquitous language per module (an "Incident" means the same thing in code, in the API spec, and in the UI Bible) — without full DDD ceremony. No event sourcing, no aggregate-per-microservice split, no bounded-context-per-database. **Why the partial adoption:** full DDD is a tool for taming genuinely complex, large-team domains; applied dogmatically here it would fight the SDD's own explicit modular-monolith decision (§9 there) rather than serve it. What's kept: aggregate roots as a *modeling* concept (an Incident and its attached alerts are edited through the Incident aggregate, never by mutating `incident_alerts` rows directly from unrelated code) — kept because it's what makes the Repository/UoW pattern (§14-15) coherent, not because DDD says so.

## 4. Clean Architecture (layer discipline)
Three layers, one rule: **a layer only knows about the layer(s) inside it.**
| Layer | Knows about | Must NOT know about |
|---|---|---|
| Domain | Nothing external | HTTP, SQL, Redis, Celery — anything infrastructure |
| Application | Domain | FastAPI request/response objects, SQLAlchemy sessions directly |
| Infrastructure | Application, Domain | — (it's the outermost layer) |
This is what makes "swap Postgres for something else" or "swap the LLM provider" a bounded, testable change rather than a codebase-wide hunt — a promise made in the SDD/DDD, kept here by an actual layering rule, not a hope.

## 5. Feature-Based Folder Structure
Mirrors the Frontend Blueprint's feature mapping and the API spec's resource groups 1:1, so "which backend module owns this endpoint" is never ambiguous — same discipline applied on both sides of the API contract.
| Feature module | Owns |
|---|---|
| `identity/` | users, roles, permissions, sessions, auth |
| `twin/` | sites/buildings/floors/rooms/objects, telemetry ingestion |
| `assets/` | asset inventory |
| `detection/` | events, alerts, incidents, evidence |
| `threat_intel/` | IOCs, CVEs, feeds |
| `vulnerabilities/` | scans, findings |
| `mitre/` | technique reference, coverage |
| `hunting/` | ad hoc + saved queries |
| `ai/` | conversations, messages, LLM Gateway consumers |
| `reports/` | reports, sections, exports |
| `notifications/` | notifications, preferences |
| `admin/` | settings, plugin registry (reserved, §43) |
| `audit/` | audit log (read path only — see §22) |

## 6. Module Responsibilities
Each feature module exposes exactly three things to the rest of the app: its FastAPI router (mounted by `app/`), its public use-case functions (called by nothing outside the module except the router), and its Pydantic schemas (the only shapes other modules are allowed to depend on — never another module's ORM model or repository). This is the backend expression of the same cross-feature import boundary the Frontend Blueprint enforces (§2 there) — kept symmetric deliberately.

## 7. Dependency Injection Strategy
FastAPI's native `Depends()` — not a third-party DI container. **Why:** `Depends()` already gives request-scoped injection, integrates with FastAPI's own test override mechanism, and a second DI framework on top would duplicate a solved problem for no real gain at this scale. Chain: Router depends on a use-case function/class → use-case depends on a `UnitOfWork` → UoW depends on a session factory. Each layer receives its dependency as an injected interface (a Python `Protocol`), never a concrete class — so a test can inject an in-memory fake repository at any boundary without touching a real database.

## 8. FastAPI Lifecycle
The `lifespan` async context manager (current FastAPI pattern, not the older `@app.on_event` decorators) owns startup (DB engine + pool creation, Redis connection pool, Celery app registration, OpenTelemetry instrumentation, RabbitMQ/MQTT client connection) and graceful shutdown (stop accepting new WS connections, drain in-flight requests, close pools cleanly) — a single, explicit, testable place for process lifecycle, rather than state scattered across import-time side effects.

## 9. Configuration Management
One typed `Settings` object (Pydantic v2 `BaseSettings`), read once at startup from environment variables, validated eagerly — a missing or malformed required setting fails the process at boot, not with a confusing runtime error three requests later. No `os.environ.get()` calls scattered through the codebase; every setting has one declared, typed, documented home.

## 10. Environment Variables
| Category | Examples |
|---|---|
| Database | `DATABASE_URL`, pool size/overflow |
| Redis | `REDIS_URL` |
| RabbitMQ | `RABBITMQ_URL`, MQTT plugin port |
| Auth | JWT signing key, access/refresh TTLs |
| AI | LLM provider credentials, per-provider base URLs |
| Observability | OTel collector endpoint, log level |
Secrets never have a checked-in default — a missing secret must fail startup, never silently fall back to a dev value in a production-shaped config (§57 elaborates).

## 11. Domain Layer
Plain Python objects with no framework imports — an `Incident` domain object knows its own valid status transitions (`open → investigating → contained → resolved → closed`, matching UI Bible §16's state machine exactly) and rejects an invalid one *in code*, before any database round-trip. **Why enforce this in the domain layer and not rely solely on the DDD's DB-level CHECK/enum constraints:** the domain layer gives fast, dependency-free unit tests and a clear error at the point of intent; the database constraint is a backstop that catches bugs or direct-DB-access paths that bypass the application entirely — defense in depth, not redundant effort.

## 12. Application Layer
Use-case–oriented, not one god-service per module. Each meaningful business operation is its own small class/function (`PromoteAlertsToIncident`, `AttachAlertToIncident`, `ResolveIncident`, `StartAIConversation`) — independently testable, independently reviewable, and resistant to the merge-conflict/coupling gravity a single `IncidentService` with forty methods accumulates on a multi-engineer team. This is where FastAPI routers hand off immediately (§6) — routers parse/validate the request and call one use case; they contain no business logic themselves.

## 13. Infrastructure Layer
Everything that talks to something outside the process: repository implementations (SQLAlchemy), the LLM Gateway's concrete provider clients, the Redis client, the RabbitMQ/MQTT client, the object-storage client (§59). Every one of these is written against an interface the Application layer defined (§4's inward-dependency rule) — infrastructure implements, it doesn't dictate.

## 14. Repository Pattern
One repository per aggregate root, exposing domain-shaped methods — `IncidentRepository.get_with_alerts(id)`, `.attach_alert(incident_id, alert_id)`, `.detach_alert(...)` — never a leaked SQLAlchemy `Query`/ORM instance past the boundary (Application layer works with domain objects or DTOs). The M:N alert↔incident model (consistency review #1) is implemented exactly here: `attach_alert`/`detach_alert` operate on the join, and `IncidentRepository` is the *only* code path allowed to touch the `incident_alerts` table — nothing reaches around it.

## 15. Unit of Work Pattern
Wraps one request's repositories and DB session in a single transactional boundary — a multi-table write (e.g., promoting alerts into a new incident: insert incident, insert join rows, update alert statuses, append an audit entry) either commits completely or rolls back completely. **Concurrency:** collaboratively-edited aggregates (incidents, IOCs — matching the API spec's `ETag`/`If-Match` contract, §12/13 there) use optimistic concurrency via a version column compared inside the UoW's commit — a mismatch raises the same conflict the API spec already promised returns `409`, not a new error shape invented at this layer.

## 16. Service Layer
= the Application layer's use cases (§12) — "Service Layer" here isn't a separate thing from what's already described; naming it separately per the outline would invite the same kind of duplication risk the consistency review caught for "Event Bus." One concept, one name used consistently: **use case**.

## 17. ORM Strategy
SQLAlchemy 2.x, typed declarative style (`Mapped[...]`/`mapped_column()`), schema-per-module mapping mirroring the DDD's Postgres schemas. Extends the ORM guidance already given in the DDD (§29 there, not re-derived) with the layering consequence: ORM models are only ever instantiated/queried inside repositories (§14) — the Application layer never imports SQLAlchemy.

## 18. Database Session Management
One async session per request, opened by a FastAPI dependency, closed at request end regardless of outcome. The session is never passed around as a loose parameter — it lives inside the `UnitOfWork` (§15), which is the only thing routers/use-cases hold a reference to. Background/Celery tasks (§30-31) get their own session, never the request's — a session must not outlive the request or task that opened it.

## 19. Validation Layer
Pydantic v2 schemas validate every request body/query param at the router boundary before a use case ever runs — malformed input never reaches business logic. Domain-level validation (§11) is a separate, deliberately duplicated concern: Pydantic catches "is this shaped like a valid request," the domain layer catches "is this a valid business operation" (e.g., a syntactically valid status value that's still an illegal transition).

## 20. Exception Handling
A small hierarchy of domain exceptions (`NotFoundError`, `PermissionDeniedError`, `ConflictError`, `ValidationError`) raised by the Application/Domain layers, caught by one global FastAPI exception handler that maps each to the RFC 7807 shape the API spec already defined (§10 there) — one mapping table, defined once, not a `try/except` block re-implemented per router.

## 21. Logging Strategy
Structlog, structured JSON output (SDD §35, reaffirmed). Every log line is bound with the request-scoped correlation ID (consistency review #5) via a context variable set in middleware (§26) — so grepping one ID retrieves a request's full story across every layer it touched, including into a Celery task if one was dispatched (the ID propagates through the task's arguments).

## 22. Audit Logging
Write path only ever happens as a side effect of a use case's successful commit (§15) — never a separate "please also write an audit row" call a future engineer might forget. The `audit_log` table's immutability (DDD-established: least-privilege `INSERT`-only DB role + a defensive trigger) means the backend doesn't need application-level protection against tampering — it's enforced one layer down, which is the correct place for a guarantee this important to live.

## 23. Authentication
Implements the API spec's §3 contract exactly — this section is the backend mechanics behind that contract, not a new policy. Argon2id for password hashing (stack-specified, matches the DDD's flagged KDF choice). JWT access tokens signed with a rotating-capable key (key ID embedded in the token header, so a key rotation doesn't invalidate every session mid-rotation).

## 24. Authorization
RBAC checked via a FastAPI dependency at the router layer (`Depends(require_permission("incident:write"))`) — declarative, visible in the route definition, not buried in an `if` inside a handler. ABAC (building/asset-group scoping) is enforced one layer deeper, inside repositories (§14) — every list/get query is scoped by the caller's assigned scope *before* results leave the repository, so a bug in a use case can't accidentally leak out-of-scope data; the repository won't hand it out in the first place. This mirrors the API spec §4 split exactly.

## 25. JWT Lifecycle
Access token: 15 minutes, stateless, verified by signature alone (no DB round-trip on every request — the fast path the DDD's Redis revocation cache exists for). Refresh token: rotating, hash-only stored (DDD-established), rotation chain (`replaced_by_id`) lets a reused *old* refresh token be detected as a signal of possible theft and revoke the entire chain — a concrete backend response to a real attack pattern (refresh token replay), not just "rotate and hope."

## 26. Middleware
Ordered stack, order is load-bearing: **(1)** correlation ID (accept from client header if present, else generate — consistency review #5) → **(2)** structured-log context binding (§21) → **(3)** auth (JWT verification) → **(4)** rate limiting (§27, deliberately after auth so limits are per-user, matching API spec §11) → **(5)** CORS → **(6)** route handler. Getting rate-limiting before auth would mean limiting by IP only, which the API spec's per-user limits don't intend.

## 27. Rate Limiting
Redis-backed token bucket, atomic via a Lua script (avoids a check-then-increment race under concurrent requests). Enforces the exact numbers the API spec committed to (§11 there) — this section is the mechanism, not a new policy.

## 28. Request Validation
= Pydantic (§19). Restated here only to note the FastAPI-specific detail: validation errors are caught by the global exception handler (§20) and shaped into the API spec's `validation-error` RFC 7807 type with per-field detail — never FastAPI's raw default validation error shape leaking to the client unmapped.

## 29. Response Serialization
Every response is a Pydantic schema, never a raw ORM model or dict — this is what prevents an accidental field leak (e.g., a password hash or internal risk-scoring internals reaching the client because a new column was added to the ORM model and nobody thought about serialization). Response schemas are versioned alongside the API version (§65).

## 30. Background Tasks
Two distinct mechanisms, used for different things — a common source of confusion worth naming explicitly: **FastAPI's built-in `BackgroundTasks`** is for trivial, fire-and-forget work tied to a single request's lifecycle (e.g., "send a confirmation email after this response is sent") with no retry/durability guarantee. **Celery** (§31) is for anything that needs durability, retries, or independent scaling — scans, report generation, AI enrichment. Rule of thumb applied consistently: if losing the task on a process restart would matter, it's Celery, never `BackgroundTasks`.

## 31. Celery Architecture
| | |
|---|---|
| **Responsibility** | Durable async execution: vulnerability scans, report generation/export, AI enrichment/batch summarization, feed sync |
| **Dependencies** | Redis (broker + result backend) |
| **Security** | Task payloads never carry secrets/tokens in plaintext beyond what the task strictly needs; workers run with the same least-privilege DB role discipline as the API process |
| **Scalability** | Separate queues per workload class (`scans`, `reports`, `ai`) so a slow LLM call never starves a fast scan-completion task — matches the SDD's own queue-separation decision |
| **Failure Modes** | Task raises → Celery's retry-with-backoff (bounded retry count, not infinite) → dead-letter queue for manual inspection after exhausting retries |
| **Monitoring** | Queue depth and per-queue task latency exported to Prometheus (§67) — queue depth is the leading indicator of a struggling AI provider or scan engine |

## 32. RabbitMQ Architecture
| | |
|---|---|
| **Responsibility** | **MQTT protocol termination only** (consistency review #2) — receives MQTT-published telemetry from the future ESP32/IoT device fleet via RabbitMQ's MQTT plugin, bridges into the same internal ingestion path everything else uses |
| **Dependencies** | None on Celery/Redis — a separate concern by design |
| **Security** | Per-device credentials/TLS client certificates at the MQTT layer (device-level, not the analyst JWT) |
| **Scalability** | Not a V1 load-bearing concern — reserved architecture (SDD roadmap item, ESP32 explicitly deferred) |
| **Failure Modes** | A device that can't reach the broker buffers locally (device-firmware concern) and retries — not a backend responsibility to solve |
| **Monitoring** | Connected-device count, message rate, once devices exist |

## 33. Redis Architecture
One instance for V1, doing several distinct jobs, kept cleanly separable by key namespace so any one job can move to its own instance later without touching the others:
| Namespace | Use |
|---|---|
| `cache:*` | Hot-read caching (CVE/MITRE reference data, etc.) |
| (Celery's own keys) | Broker + result backend |
| `pubsub:{topic}` | WS fan-out backplane (mirrors the API spec's topic catalog exactly) |
| `ratelimit:{user}:{window}` | Token-bucket counters (§27) |
| `ws_ticket:{ticket}` | Single-use WS ticket, 30s TTL, atomic GET+DEL on connect |
| `revoked:{token_hash}` | Fast-path JWT revocation cache |
**Failure mode:** Redis unavailable degrades gracefully in priority order — cache misses fall through to Postgres (slower, not broken); WS fan-out and rate limiting are the two things that actually stop working, both fail *safe* (WS: clients fall back to reconnect/backoff; rate limiting: fail open with a conservative default rather than fail closed and lock everyone out) — a deliberate choice, stated explicitly so it isn't accidentally inverted later.

## 34. WebSocket Server
Implements API spec §8 exactly. One FastAPI WS endpoint; ticket validated against `ws_ticket:*` on connect (§33); each API instance holds an in-process registry of its own connections and independently subscribes to every Redis Pub/Sub topic — when a message publishes, every instance receives it, but only the instance actually holding the target connection writes to that socket. **Failure mode:** an instance crash drops only the connections it held; clients reconnect (Frontend Blueprint §11's backoff schedule) to any healthy instance and re-subscribe — no shared WS state to recover, by design.

## 35. Event Bus
**Not a new physical system** (consistency review #3) — the name for the in-process domain-event dispatch pattern: a use case that changes state (§12) publishes a domain event (`AlertCreated`, `IncidentStatusChanged`) to an in-process registry of handlers *after* its UoW commits successfully (never before — a handler must never see an event for a transaction that could still roll back). Handlers fan out to whichever downstream mechanism the consumer actually needs: a Celery task dispatch for async work, a Redis Pub/Sub publish for realtime UI push, or nothing at all for handlers that are purely internal (e.g., cache invalidation).

## 36. MQTT Gateway
The RabbitMQ MQTT plugin (§32) is the protocol bridge; the **Telemetry Ingestion Pipeline (§38)** is the single downstream processor both this and the REST `POST /twin/telemetry` endpoint feed. MQTT Gateway is an *entry point*, not a parallel pipeline — telemetry validation, TimescaleDB write, and WS push happen exactly once, in one place, regardless of which door the data came through.

## 37. ESP32 Integration Strategy
Reserved, not built for V1 (SDD roadmap, unchanged). When it ships: each device authenticates at the MQTT layer with a per-device credential (§32), publishes to a device-scoped topic, and the gateway maps that topic to an `asset_id` (the DDD's `mqtt_gateway_devices`-equivalent mapping table) before handing off to §38 — the device fleet never gets a path into the system that bypasses normal ingestion validation.

## 38. Telemetry Ingestion Pipeline
```mermaid
flowchart LR
    REST[POST /twin/telemetry<br/>agent API key] --> VALIDATE
    MQTT[MQTT via RabbitMQ<br/>device credential] --> VALIDATE[Validate + normalize]
    VALIDATE --> WRITE[Write to TimescaleDB hypertable]
    WRITE --> STATUS{Status changed?}
    STATUS -- yes --> DENORM[Update twin_objects.last_known_status]
    DENORM --> PUBLISH[Publish twin.object.status<br/>on Redis Pub/Sub]
    STATUS -- no --> DONE[Done — raw point stored]
```
Both entry points share one validation/write path — the only difference between them is authentication (§6 of the API spec, §32/36 here). The `STATUS changed?` branch is why most telemetry ticks *don't* trigger a WS push (Frontend Blueprint §19's high-frequency concern is mitigated at the source: a steady-state sensor reading that hasn't crossed a status threshold never reaches the WS layer at all).

## 39. AI Service Layer
One `AIConversationService` (a use case family, §12) orchestrating: context resolution (load the referenced incident/alert/asset, per API spec §7.9), RAG retrieval scoped to that context (SDD §14.2, unchanged), LLM Gateway invocation (§41), response persistence with citations/confidence. The AI layer never calls a repository outside its own `ai` module directly for *writing* — it reads context via the owning module's public use-cases (§6's module-boundary rule applies here too, not just between UI-facing modules).

## 40. Prompt Management
Prompt templates are versioned, stored data (not string literals scattered through service code) — one template per `request_type` (`explain`, `summarize`, `root_cause`, `nl_search`, `free`), each independently testable and iterable without a code deploy. **Why versioned rather than inline:** a prompt regression is a product-quality bug like any other; versioning gives the same rollback safety a code change gets, and lets template iteration happen without going through the full release cycle for every wording tweak.

## 41. LLM Gateway
The abstraction the SDD already committed to (§14 there) — a provider-agnostic interface with a cloud-provider implementation now and an Ollama-local implementation reserved (DDD's `ai_models.provider` seam). **Streaming** is a first-class part of the interface, not bolted on: the Gateway yields tokens as they arrive, which the AI Service Layer (§39) publishes incrementally to `ai:{conversation_id}` on Redis Pub/Sub (API spec §8.5's `ai.message.delta`) — the same streaming contract regardless of which provider is behind the Gateway at the time.

## 42. AI Conversation Lifecycle
```mermaid
sequenceDiagram
    participant API as POST /ai/conversations
    participant Svc as AIConversationService
    participant RAG as Context/RAG retrieval
    participant Gw as LLM Gateway
    participant Redis as Redis Pub/Sub
    participant DB as Postgres

    API->>Svc: create(context, intent)
    Svc->>DB: insert conversation
    Svc->>RAG: resolve + retrieve context
    Svc->>Gw: stream(prompt + context)
    loop tokens
        Gw-->>Svc: token
        Svc->>Redis: publish ai.message.delta
    end
    Gw-->>Svc: complete (citations, confidence)
    Svc->>DB: persist final message
    Svc->>Redis: publish ai.message.complete
```

## 43. Plugin Framework
**Reserved architecture, not built for V1** (SDD roadmap — stated plainly rather than implied). When built: plugins run as isolated processes/containers, never dynamically imported into the main API process — a compromised or buggy plugin must not be able to touch the application's own memory space or credentials. Plugin access is granted using the **same RBAC permission vocabulary** already defined (DDD's `plugin_permissions` reusing `auth.permissions`) — an admin reviewing what a plugin can do sees the same permission strings as everywhere else in the product, not a plugin-specific language.

## 44. Plugin Discovery
Reserved: a registry table (`plugin_registry`) plus a manifest the plugin process exposes on startup (declared permissions, entry points) — discovery is registry-driven, never filesystem-scan-and-auto-load, so nothing runs without an explicit administrative registration step.

## 45. Plugin Sandbox
Reserved. The non-negotiable principle to build against whenever this ships: **process/container isolation with an explicitly-granted, narrow permission surface — never `eval`, never a dynamic import of third-party code into the API process.** This is stated now, ahead of implementation, specifically so the "quick" first version of this feature doesn't get built the unsafe way under deadline pressure.

## 46. Threat Intelligence Pipeline
Feed sync (STIX/TAXII per FR-TI-1) runs as a scheduled Celery task (§31), not inline with any request — normalizes external IOCs, upserts into the `iocs` table, and separately runs a matching pass against recent `security_events` (populating `ioc_matches`). Matching is decoupled from ingestion (a new IOC can retroactively match historical events, and a new event is checked against the existing IOC set) — two directions, one shared matching function, not duplicated logic.

## 47. Incident Processing Pipeline
Correlation (grouping alerts into an incident) is a use case a human or a detection rule triggers explicitly (`PromoteAlertsToIncident`, §12) — SENTINEL-X does not auto-create incidents from raw events without an alert existing first, keeping a human decision point between "the system noticed something" and "this is now a tracked case," consistent with the AI/automation restraint established throughout (SDD §34.6 — no autonomous action).

## 48. Alert Processing Pipeline
Continues directly from §38's ingestion: a normalized event is scored (ONNX-based anomaly/risk model, in-process, fast, deterministic — not routed through the LLM, matching the SDD's original rationale for keeping numeric scoring off the AI Gateway) — a score crossing threshold creates an `alert` inside the same transaction as the event write (§15's UoW), then publishes `alert.created` (§35) after commit.

## 49. Report Generation Pipeline
Celery-executed (§31, `reports` queue) — assembles sections (mixing stored content and, for AI-drafted sections, a call into §39's AI Service Layer), renders to the requested format, writes to object storage (§59), and updates the `report_exports` record with a retrievable pointer — never returns a file inline from a synchronous request, matching the API spec's `202`-plus-poll pattern (§7.10 there) exactly.

## 50. Search Architecture
Global search (API spec §7.14) dispatches by detected intent — a structured lookup for IP/hash/CVE-prefixed input, a `tsvector`/GIN full-text query (DDD-established) for everything else — both paths run through the same ABAC scoping every other list endpoint uses (§24), so search can never surface a result outside the caller's scope. Threat Hunting's natural-language queries (API spec §7.8) route through the AI Service Layer (§39) first to become a structured query, then execute through this same search path — one execution engine, two entry points (direct search, AI-assisted hunting).

## 51. Cache Strategy
Read-through cache for genuinely slow-changing, hot-read data (CVE/MITRE reference lookups) — write-invalidated, not time-guessed, wherever the write path is known (a feed sync invalidates the CVE cache keys it touched, rather than waiting out a TTL). Everything realtime-relevant (alerts, incidents, telemetry) is deliberately *not* cached at this layer — the WebSocket layer is the freshness mechanism; a cache would just be a second, harder-to-invalidate source of staleness for data that's already being pushed live.

## 52. Performance Optimization
Query-level: the DDD's indexing strategy (composite/partial/BRIN/GIN, already specified) is the primary lever — this handbook's contribution is discipline, not new indexes: every new query path added to a repository gets an `EXPLAIN ANALYZE` check in review (§74) before merge, not after a production slowdown is noticed.

## 53. Horizontal Scaling
Stateless API processes behind NGINX (SDD-established, unchanged) — the backend-engineering consequence: nothing in the application layer may hold in-process state that a second instance wouldn't also have (§34's WS registry is the one deliberate, documented exception, and it's designed to be instance-local safely because Redis Pub/Sub — not the registry — is the source of truth for "who should get this message").

## 54. High Availability
Multiple API instances (any can serve any request), Postgres primary + read replica (DDD §24, reads only), Redis and RabbitMQ each need their own HA posture appropriate to their blast radius — Redis losing availability degrades several things gracefully (§33); RabbitMQ losing availability only affects the not-yet-built ESP32 path (§32), which is why it doesn't need the same HA investment as Postgres/Redis at this stage.

## 55. Database Connection Pooling
Pool size tuned against `(Uvicorn workers per instance) × (API instance count)`, not set arbitrarily large — the common, real mistake is a pool big enough that, multiplied across every process, it exceeds Postgres's own `max_connections` and causes cascading connection failures under load rather than graceful backpressure. **PgBouncer** (transaction-pooling mode) is the documented next step once instance count grows enough that direct per-process pools start approaching that ceiling — not adopted preemptively, adopted when the math says so.

## 56. Security Architecture
Backend enforcement of the SDD's OWASP-aligned posture (§34 there, unchanged): parameterized queries only (SQLAlchemy's ORM/Core, never raw string interpolation), least-privilege DB roles per process type (API vs. Celery worker vs. migration runner — DDD-established, reaffirmed here as an actual deployment requirement, not just a document), strict CORS allow-list, every mutating endpoint behind both RBAC and ABAC (§24).

## 57. Secrets Management
Secrets live in a vault/secret-manager, injected as environment variables at container start — never committed, never given a working default (§10). Rotation is designed for from the start (JWT signing key ID embedded in tokens, §25) rather than retrofitted once a rotation is actually needed under pressure.

## 58. Encryption
TLS everywhere in transit (unchanged, SDD-established). At rest: disk-level encryption (cloud volume encryption or LUKS) plus the DDD's short, deliberate list of column-level `pgcrypto` encryption (MFA secrets, any equivalent true secret) — not blanket column encryption, which would break the indexing/searching those columns need and add complexity without proportional benefit to fields already protected by RBAC/ABAC.

## 59. File Storage
Third time this gap is flagged across this document set — confirmed, not re-litigated: the SDD's infrastructure list has no object-storage service, but Evidence, report exports, and Twin floor-plan assets all need one. **Recommendation stands:** a self-hosted S3-compatible store (MinIO) as an additional Docker Compose service; the database (and this backend) only ever stores `bucket + path + checksum`, never a blob in Postgres.

## 60. Testing Strategy
Pyramid, backend-specific: fast unit tests against the Domain layer (§11, no DB, no I/O — this is where most test volume should live, because it's where it's cheapest); integration tests against a real (test-instance) Postgres for repository/UoW correctness (§14-15, can't be faithfully faked); a small set of true end-to-end tests through the actual FastAPI app (httpx `AsyncClient`) for the golden paths the Frontend Blueprint's Playwright suite also covers, so a break is caught at whichever layer is cheapest to run in CI.

## 61. Unit Tests
Domain layer and Application-layer use cases, with repositories replaced by in-memory fakes (the Protocol-based DI from §7 is what makes this trivial rather than requiring a mocking framework fighting concrete classes).

## 62. Integration Tests
Real Postgres (containerized, ephemeral per test run), real repository implementations — this is the layer that actually proves the DDD's constraints/indexes/transactions behave as specified, not just as intended.

## 63. Contract Testing
The API spec's OpenAPI schema (generated from the actual FastAPI app, per API spec §1) is diffed against the published contract in CI — a route that silently changes its response shape fails the build before it fails a frontend engineer's afternoon. This is the concrete mechanism that keeps the "API spec as executable source of truth" promise (API spec §1) actually true over time rather than true only at the moment it was written.

## 64. Load Testing
Targets the two genuinely load-bearing paths: telemetry ingestion (against NFR-SCALE-3's 5M events/day target) and the WebSocket fan-out (concurrent connections × message rate) — not a blanket "load test everything," since most endpoints (admin CRUD, settings) will never see meaningful concurrent load and testing them for it is wasted effort.

## 65. API Versioning
Policy is unchanged (API spec §13). Backend mechanism: version routing via FastAPI `APIRouter` prefix mounting (`/api/v1`, a future `/api/v2` mounted alongside during any deprecation window) — both versions share one running application and one dependency-injection graph during a transition, rather than being separate deployed services, which would double operational cost for what should be a temporary overlap period.

## 66. Monitoring
Prometheus + Grafana (SDD-established, unchanged). Backend-specific additions this handbook makes concrete: Celery queue depth/latency per queue (§31), WS connection count per instance (§34), Redis command latency by logical namespace (§33), autovacuum activity (DDD §28, still relevant, restated here as something the backend team — not just DBAs — should have on a dashboard they actually look at).

## 67. Metrics
RED metrics (Rate, Errors, Duration) per route, exported via OpenTelemetry's metrics API into Prometheus — one consistent instrumentation library for both metrics and traces (§68), rather than two separate instrumentation systems that drift out of sync with each other over time.

## 68. Distributed Tracing
OpenTelemetry spans, one root span per request, child spans per repository call/external call (LLM Gateway, Celery dispatch) — the correlation ID (§21, consistency review #5) is attached as a trace attribute, so a slow request can be traced end-to-end and cross-referenced against the exact log lines and, if the frontend adopted the matching error-tracker correlation, the client-side error report too.

## 69. Health Checks
`/health` (API spec §7.15) checks the things that actually determine "can this instance serve traffic" — DB connectivity, Redis connectivity — not a deep, slow check of every downstream dependency (RabbitMQ/MQTT, LLM provider) on every liveness probe; those get their own, separately-scoped readiness signal so a temporarily-unavailable LLM provider doesn't take the whole API out of the load balancer's rotation.

## 70. Failure Recovery
Each external dependency has a stated degradation behavior rather than an undefined one: LLM provider down → AI endpoints return a clear `upstream-unavailable` (API spec §10), rest of the app unaffected; Redis down → degrades per §33's stated priority order; Postgres primary down → the documented failover path (DDD §24/26) takes over, API processes reconnect via the same connection string once failover completes (no application-level failover logic duplicated in the backend).

## 71. Coding Standards
Python 3.13, `mypy --strict` (or an equivalent strict type-checking gate) alongside Ruff for lint + format — mirrors the Frontend Blueprint's TypeScript-strict discipline (§39 there) so "the whole codebase is strictly typed" is actually true, not true on one side of the API boundary.

## 72. Naming Standards
Modules/files `snake_case`, classes `PascalCase`, use-case classes named as verbs (`PromoteAlertsToIncident`, not `IncidentHelper`), repository methods named for what they return/do, not how (`get_with_alerts`, not `get_with_join`). Mirrors the DDD's table/column naming conventions so the vocabulary is the same from database to domain object to API schema.

## 73. Git Workflow
Same project-wide convention already set (SDD §44/45) — trunk-based, short-lived branches, squash-merge — applied to the backend package/repository, not re-derived.

## 74. Pull Request Standards
Every PR touching a repository/query includes an `EXPLAIN ANALYZE` note if it's a new or materially changed query path (§52); every PR touching auth/authz includes an explicit statement of which permission/ABAC scope now gates the change; every PR adding a Celery task states which queue it runs on and why (§31).

## 75. Backend Folder Tree
```
src/
  app/
    main.py                # lifespan, router mounting
    middleware/             # correlation id, logging, rate limit
    config.py               # typed Settings
  domain/
    incidents/               # entities, value objects, domain rules
    alerts/
    assets/
    twin/
    ai/
    ...
  application/
    incidents/               # use cases
    alerts/
    ai/
    ...
  infrastructure/
    db/
      repositories/           # one per aggregate root
      session.py
    redis/
    rabbitmq/
    llm_gateway/
      providers/               # cloud/, ollama/ (reserved)
    storage/                  # object storage client (§59)
  api/
    v1/
      routers/                # one per feature module (§5)
      schemas/                # Pydantic request/response
  workers/
    celery_app.py
    tasks/
      scans/
      reports/
      ai/
      feeds/
  tests/
    unit/
    integration/
    contract/
```

## 76. Recommended Python Packages
Beyond the given stack: **structlog** (given, confirmed — §21), **opentelemetry-instrumentation-fastapi** (auto-instrumentation, §68), **argon2-cffi** (Argon2id, §23), **tenacity** (retry/backoff for external calls — LLM provider, RabbitMQ reconnects — one consistent retry library rather than hand-rolled backoff loops per call site), **httpx** (async HTTP client for LLM provider calls and integration-test `AsyncClient`, §62).

## 77. Future Expansion
Every roadmap item (SDD §8) maps to an additive change here, consistent with every prior document's own future-roadmap sections: ESP32 activates the already-reserved MQTT path (§36-37) with no new architecture; Ollama activates the already-reserved LLM Gateway provider slot (§41); the Plugin Framework (§43-45) is fully reserved-but-designed, not retrofitted. **Standing item, restated once more:** the DDD patch (consistency review #1) remains the one piece of actual document debt in this set.

## 78. Risks & Trade-offs
| Risk | Mitigation |
|---|---|
| Use-case sprawl (many small classes vs. a few large services) becomes navigation overhead | Accepted deliberately — the alternative (god-services) is more expensive to untangle later than a few extra files are to navigate now, same trade the Frontend Blueprint made with its feature-boundary rule |
| RabbitMQ sits mostly idle until ESP32 ships | Accepted — the alternative (bolting MQTT support onto Redis or deferring the decision) is worse; a small, correctly-scoped idle component is cheaper than a wrong one built in a hurry later |
| Celery + Redis broker durability is weaker than a dedicated durable queue | Acceptable at current task volumes (scans/reports/AI, not high-frequency events) — revisit only if task loss actually becomes observed, not preemptively |

## 79. Engineering Best Practices
- A router that contains business logic is a bug, not a style preference.
- If a query path is new or changed, it gets an `EXPLAIN ANALYZE` look before merge.
- Nothing crosses a module boundary except through its router, public use cases, and Pydantic schemas (§6) — no reaching into another module's repository "just this once."
- An event publishes only after its transaction commits, never before (§35).
- Every external dependency has a stated failure/degradation behavior — "what happens if this is down" is answered at design time, not discovered in an incident.

## 80. Final Backend Recommendations
(1) Keep the Redis/RabbitMQ split from this review intact as the system grows — the temptation to "just use RabbitMQ for everything since it's already there" the moment ESP32 ships should be resisted unless it's actually justified then, not assumed now. (2) Treat the Domain layer's business rules as the real enforcement and the database's constraints as backstop, not the other way around — that ordering is what keeps the test suite fast. (3) The DDD patch is the one remaining piece of debt across this entire document set; it's small, it's known, and it should happen before a backend implementation phase actually starts rather than after.

---
*End of Backend Engineering Handbook — SENTINEL-X v1.0*
