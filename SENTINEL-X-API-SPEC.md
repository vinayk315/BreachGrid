# SENTINEL-X
### API & WebSocket Design Specification

**The communication contract between frontend, backend, AI engine, database, WebSocket layer, plugin system, simulation engine, and future hardware integrations.**

| | |
|---|---|
| **Document Type** | API & WebSocket Design Specification |
| **Version** | 1.0 — Draft for Engineering Review |
| **Companion Document** | SENTINEL-X Software Design Document (SDD) v1.0 — treated as approved prior art. Sections cited as "SDD §N" throughout. |
| **Status** | Pre-Implementation |

**A note on how to read this document:** Section 20 (REST Endpoint Catalog) is a single, complete master table covering every endpoint defined in §4–19 — every row has a clear purpose and every endpoint appears exactly once. The full 15-field contract (validation rules, status codes, error responses, example JSON, etc.) is worked out in detail for the 1–2 most representative or highest-complexity endpoints in each domain section (§4–19), rather than repeated in full for all ~140 endpoints — every endpoint not individually worked through follows the same conventions as its domain's worked example. This keeps the document exhaustive in coverage without being mechanically repetitive.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [API Architecture](#2-api-architecture)
3. [API Versioning](#3-api-versioning)
4. [Authentication API](#4-authentication-api)
5. [Authorization](#5-authorization)
6. [User APIs](#6-user-apis)
7. [Organization APIs](#7-organization-apis)
8. [Digital Twin APIs](#8-digital-twin-apis)
9. [Asset Management APIs](#9-asset-management-apis)
10. [Security Operations APIs](#10-security-operations-apis)
11. [AI APIs](#11-ai-apis)
12. [Dashboard APIs](#12-dashboard-apis)
13. [Reporting APIs](#13-reporting-apis)
14. [Plugin APIs](#14-plugin-apis)
15. [Simulation APIs](#15-simulation-apis)
16. [Future Hardware APIs](#16-future-hardware-apis)
17. [Search APIs](#17-search-apis)
18. [Notification APIs](#18-notification-apis)
19. [Audit APIs](#19-audit-apis)
20. [REST Endpoint Catalog](#20-rest-endpoint-catalog)
21. [WebSocket Architecture](#21-websocket-architecture)
22. [WebSocket Event Catalog](#22-websocket-event-catalog)
23. [Event Flow Diagrams](#23-event-flow-diagrams)
24. [Error Handling](#24-error-handling)
25. [Rate Limiting](#25-rate-limiting)
26. [Security](#26-security)
27. [Performance](#27-performance)
28. [OpenAPI Standards](#28-openapi-standards)
29. [Future GraphQL Considerations](#29-future-graphql-considerations)
30. [Implementation Guidelines](#30-implementation-guidelines)

---

## 1. Executive Summary

**Purpose.** This document is the single source of truth for every interaction between SENTINEL-X's frontend, backend, AI engine, database, WebSocket layer, plugin system, simulation engine, and future hardware integrations. It does not redesign anything already decided in the SDD — the tech stack (SDD tables in §"Technology Stack"), architecture (SDD §9, §13), data model (SDD §16–17), auth strategy (SDD §18–19), and design system (SDD §27–33) are fixed inputs here. Where this document needs to go further than the SDD did (it inevitably does — the SDD sketched representative endpoints; this document is the full contract), that is elaboration, not redesign, and is called out as such.

**Goals.** (1) Let frontend and backend teams build against this document independently and integrate with zero surprises. (2) Give every endpoint a clear, traceable business reason — cross-referenced to SDD Functional Requirement IDs (e.g., FR-INC-1) where applicable. (3) Make the contract precise enough that contract tests (SDD §42, Schemathesis against the OpenAPI schema) can be written directly from it.

**Communication philosophy** (continuing SDD §9.3, not revisiting it): synchronous REST for request/response and CRUD; WebSocket for real-time push (alerts, twin state, AI streaming, simulation events); Celery-backed async jobs fronted by a REST "submit job, poll or subscribe for result" pattern for anything long-running (vulnerability scans, report generation, AI report drafting).

**Design principles operating throughout this document:**

| Principle | What it means concretely |
|---|---|
| Resource-oriented | URLs name things (`/incidents/{id}`), not actions (`/getIncident`) |
| OpenAPI 3.1 as executable source of truth | This document is the human-readable rationale behind the schema FastAPI generates; if the two ever disagree, the generated schema — validated by Schemathesis (SDD §42) — is what shipped, and this document is corrected |
| JSON-first | Every request/response body is JSON; binary payloads (report exports, avatar uploads) use `multipart/form-data` only at the specific endpoints that need it, documented explicitly |
| Versioned from day one | Every path is `/api/v1/...` (§3) |
| Secure-by-design | Every endpoint assumes hostile input; authentication and permission checks are structural (dependency-injected), never left to individual handler discipline (§5, §26) |
| Idempotent where the method implies it | `PUT`/`DELETE` are always idempotent; `POST` endpoints that create a resource with a real-world side effect (trigger a scan, send a notification) accept an `Idempotency-Key` header so a client retry after a timeout can't double-fire the side effect |
| Consistent error envelope | One error shape, everywhere, no exceptions (§24) |
| No endpoint without a named consumer | Every endpoint in §20 traces back to a persona (SDD §4) or a system-to-system need (plugin, simulation, future hardware) |

## 2. API Architecture

```mermaid
flowchart TB
    Client["React SPA / Generated API Client"]
    Edge["NGINX: TLS termination, reverse proxy, coarse rate limit"]
    MW["Auth Middleware: JWT verify, correlation ID injection"]
    Router["FastAPI Router: path + method match"]
    Val["Pydantic Validation: request schema"]
    Perm["Permission Dependency: RBAC check"]
    Svc["Service / Use-Case Layer"]
    Repo["Repository Layer: ABAC scope filter applied here"]
    DB[("PostgreSQL + TimescaleDB")]
    Cache[("Redis")]
    Queue["Celery: enqueue if long-running"]

    Client -->|HTTPS request with Bearer token| Edge
    Edge --> MW
    MW --> Router
    Router --> Val
    Val --> Perm
    Perm --> Svc
    Svc --> Repo
    Svc --> Cache
    Svc -->|long-running work| Queue
    Repo --> DB
```

**Request lifecycle, hop by hop** (elaborating SDD §9.2/§13 — not a new decision):

1. **Client → Edge:** the typed API client (generated from the OpenAPI schema, §28) attaches the current access token as a `Bearer` header. NGINX terminates TLS and applies coarse, per-IP rate limiting (§25) before anything reaches the application.
2. **Auth Middleware:** verifies the JWT signature and expiry (SDD §18), resolves the authenticated principal, and injects a correlation ID (generated if absent) that propagates through every downstream log line and Celery task (SDD §35).
3. **Router → Validation:** FastAPI matches the route; the request body/query/path parameters are validated against a Pydantic schema. A malformed request never reaches business logic — it short-circuits here with a `422` (§24).
4. **Permission Dependency:** a dependency-injected check confirms the authenticated role may call this endpoint at all (RBAC, SDD §19). Row-level scoping (which buildings/assets this user may see) is deliberately **not** checked here — it's a data-shape concern, not an endpoint-shape concern, and is enforced one layer down.
5. **Service Layer:** orchestrates the use case, calling one or more repositories inside a single DB transaction where multiple writes must be atomic (e.g., creating an Incident and its first Incident Note together).
6. **Repository Layer:** executes the query/mutation against PostgreSQL, applying the ABAC scope filter automatically (SDD §19) so a service-layer bug can't leak cross-scope data by omission.
7. **Response:** serialized through a Pydantic **response** schema — handlers never return ORM models directly, so a column added to a table is never accidentally exposed until someone deliberately adds it to the response schema.

Anything identified as long-running at step 5 (a vulnerability scan, a report, a batch AI job) is hereby enqueued to Celery instead of executed inline; the initiating endpoint returns `202 Accepted` with a job resource the client polls or subscribes to over WebSocket (§21) rather than blocking the HTTP connection.

## 3. API Versioning

**Decision: URI-based versioning (`/api/v1/...`) over header-based (`Accept: application/vnd.sentinelx.v1+json`) or query-param versioning.**

| | Header-based | Query-param (`?version=1`) | URI-based (chosen) |
|---|---|---|---|
| Debuggability | Version invisible in logs/browser history unless headers are inspected | Visible but easy to omit accidentally, silently defaulting | Visible everywhere it's used — logs, browser devtools, curl history |
| Caching | Complicates CDN/proxy caching (must vary cache key on a header) | Works with caching but pollutes the cache key with an easy-to-forget param | Cleanest for caching — the path *is* the cache key |
| Tooling | Requires custom OpenAPI tooling to express version-per-header cleanly | Awkward in OpenAPI's path-based model | Native fit for OpenAPI, FastAPI's router-per-version pattern, and the generated client (§28) |
| "RESTful purity" argument | Often cited as more correct (a resource's identity shouldn't include its representation's version) | — | Conceded as less pure, but the practical debugging/tooling/caching wins dominate at this team's scale |
| Verdict | Rejected | Rejected | **Chosen**, consistent with SDD §21 |

**Deprecation policy:** a version is supported for a minimum of 2 minor product releases or 6 months, whichever is longer, after its successor ships. Deprecated-but-still-live endpoints return a `Sunset` HTTP header (RFC 8594) with the exact retirement date, and the retirement is listed in the auto-generated changelog (SDD §46) at least one full release ahead of removal.

**Backward compatibility rules:** additive changes — a new optional request field, a new response field, a new endpoint — never require a version bump and must not break existing clients (new response fields are always additive, never replacing an existing field's meaning). Breaking changes — a removed/renamed field, a changed validation rule that rejects previously-valid input, a changed status code for the same condition — require a new major version.

**Future versions:** `v2` is anticipated only when a genuinely breaking change is unavoidable — the most likely trigger is the multi-tenant SaaS phase (SDD §8, V2.2), where every resource path would need an `organization_id` scoping change that can't be done additively. Until then, the API evolves entirely within `v1` via additive changes.

---

## 4. Authentication API

Implements SDD §18's auth strategy (short-lived JWT access token + rotating refresh token, MFA for privileged roles) as concrete endpoints.

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Authenticate with email + password; returns tokens or an MFA challenge | No |
| POST | `/api/v1/auth/mfa/verify` | Complete login by verifying a TOTP code against an MFA challenge | No (requires valid challenge token) |
| POST | `/api/v1/auth/refresh` | Exchange a valid refresh token for a new access token, rotating the refresh token | No (refresh cookie is the credential) |
| POST | `/api/v1/auth/logout` | Revoke the current session's refresh token | Yes |
| POST | `/api/v1/auth/logout-all` | Revoke all refresh tokens/sessions for the current user | Yes |
| POST | `/api/v1/auth/forgot-password` | Request a password reset email | No |
| POST | `/api/v1/auth/reset-password` | Complete a password reset with a one-time token | No |
| POST | `/api/v1/auth/verify-email` | Confirm an email address with a one-time token | No |
| POST | `/api/v1/auth/resend-verification` | Resend the email verification link | Yes |
| POST | `/api/v1/auth/mfa/setup` | Begin TOTP enrollment (returns secret/QR payload) | Yes |
| POST | `/api/v1/auth/mfa/confirm` | Confirm TOTP enrollment with a code | Yes |
| DELETE | `/api/v1/auth/mfa` | Disable MFA (requires password re-entry) | Yes |
| GET | `/api/v1/auth/sessions` | List active sessions/refresh tokens for the current user | Yes |
| DELETE | `/api/v1/auth/sessions/{session_id}` | Revoke a specific session | Yes |
| POST | `/api/v1/auth/api-keys` | Create a service API key (SOC Engineer+) | Yes |
| GET | `/api/v1/auth/api-keys` | List API keys (metadata only, secret never re-shown) | Yes |
| DELETE | `/api/v1/auth/api-keys/{key_id}` | Revoke an API key | Yes |
| POST | `/api/v1/auth/personal-access-tokens` | Create a scoped personal access token | Yes |
| GET | `/api/v1/auth/personal-access-tokens` | List personal access tokens (metadata only) | Yes |
| DELETE | `/api/v1/auth/personal-access-tokens/{token_id}` | Revoke a personal access token | Yes |

### Worked Example — `POST /api/v1/auth/login`

| Field | Detail |
|---|---|
| Purpose | Authenticate a user; return tokens directly if MFA is off, otherwise return an MFA challenge |
| Auth / Permissions | None — this endpoint establishes auth. Aggressively rate-limited (§25) |
| Request Body | `{ "email": string, "password": string }` |
| Response Body (no MFA) | `{ "access_token", "token_type": "bearer", "expires_in": 900, "user": {...} }` (refresh token set as an httpOnly cookie, never in the JSON body) |
| Response Body (MFA required) | `{ "mfa_required": true, "mfa_challenge_token": string, "expires_in": 300 }` |
| Validation | Email format, non-empty password |
| Status Codes | `200` success; `401` invalid credentials; `423` account locked (§26); `429` rate limited |
| Error Responses | Invalid credentials and "no such account" return an **identical** generic message/status — deliberately, to avoid user-enumeration |
| Example Request | `{ "email": "analyst@example.com", "password": "correct horse battery staple" }` |
| Example Response | `{ "mfa_required": true, "mfa_challenge_token": "chal_9f8a2c...", "expires_in": 300 }` |

### Worked Example — `POST /api/v1/auth/refresh`

| Field | Detail |
|---|---|
| Purpose | Exchange a valid refresh token for a new access token, rotating the refresh token |
| Auth | The refresh token itself, sent as an httpOnly/Secure/SameSite=Strict cookie — never a header the JS can read |
| Request Body | Empty |
| Response Body | `{ "access_token", "token_type": "bearer", "expires_in": 900 }` + a rotated refresh-token cookie |
| Validation | Signature valid, not expired, not on the revocation blocklist, matches its token family |
| **Reuse detection** | If an already-rotated-out refresh token is presented again, the **entire token family is revoked** and the user is forced to re-authenticate — this specific pattern (not just "expired" but "reused") is the signal that a refresh token may have been stolen |
| Status Codes | `200` success; `401` invalid/expired/reused |
| Error Responses | Standard envelope (§24); a detected reuse additionally writes a security audit-log entry (SDD §35) |

**Notable decisions:** refresh tokens are never returned in a JSON body, only as httpOnly cookies, so an XSS bug cannot exfiltrate them via `document.cookie`. API keys and personal access tokens are shown in full exactly once at creation and stored server-side only as a hash — `GET` list endpoints return metadata only (name, scopes, `created_at`, `last_used_at`), never the secret.

## 5. Authorization

Enforcement mechanics (RBAC at the router layer, ABAC at the repository layer) are fixed in SDD §19 and not revisited here. This section defines the two endpoints that expose that enforcement to the frontend.

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/authz/permissions` | Return the current user's effective (role-level) permission set | Yes |
| POST | `/api/v1/authz/check` | Fine-grained, resource-instance-level permission check | Yes |

### Worked Example — `POST /api/v1/authz/check`

| Field | Detail |
|---|---|
| Purpose | ABAC scoping (SDD §19) means "can edit incidents" isn't the same as "can edit *this* incident" — this endpoint answers the instance-level question so the frontend never has to duplicate ABAC logic client-side |
| Request Body | `{ "action": "incident:edit", "resource_type": "incident", "resource_id": "inc_123" }` |
| Response Body | `{ "allowed": boolean, "reason"?: string }` |
| Status Codes | `200` always (the *answer* may be `false`; this is not itself a 403) |

**Critical design note:** this endpoint is a **UX convenience only**, used to decide whether to disable a button — it is never the security boundary itself. The actual enforcement happens again, independently, at the repository layer (SDD §19) on the real mutating call. A frontend bug that skips calling `/authz/check` cannot result in an unauthorized write, because that write is checked again regardless.

## 6. User APIs

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/users/me` | Get the current user's profile | Yes |
| PATCH | `/api/v1/users/me` | Update own profile fields (name, etc.) | Yes |
| GET | `/api/v1/users/me/preferences` | Get UI preferences (theme, dashboard layout — SDD §12) | Yes |
| PUT | `/api/v1/users/me/preferences` | Replace UI preferences | Yes |
| GET | `/api/v1/users/me/notification-settings` | Get notification channel/preference settings | Yes |
| PUT | `/api/v1/users/me/notification-settings` | Update notification settings | Yes |
| POST | `/api/v1/users/me/avatar` | Upload a new avatar image (`multipart/form-data`) | Yes |
| GET | `/api/v1/users/me/activity` | Paginated feed of the current user's own recent actions | Yes |
| GET | `/api/v1/users` | List users, paginated and filterable by role | Yes (Admin/IT Admin) |
| GET | `/api/v1/users/{id}` | Get another user's profile | Yes (Admin) |
| PATCH | `/api/v1/users/{id}` | Administrative update: role assignment, activation, forced logout | Yes (Admin) |

### Worked Example — `PATCH /api/v1/users/{id}`

| Field | Detail |
|---|---|
| Purpose | Administrative update to another user's account |
| Permissions | `user:manage` (IT Administrator, Super Admin only — SDD §20); a caller may never grant a role higher than their own (privilege-escalation guard) |
| Request Body | `{ "role"?: string, "is_active"?: boolean, "force_logout"?: boolean }` — all fields optional (partial update) |
| Response Body | The updated user resource |
| Validation | `role` must be one of the SDD §20 seed roles; a request that would leave zero Super Admins on the system is rejected (last-admin guard) |
| Status Codes | `200` success; `400` validation error (unknown role, last-admin violation); `403` insufficient permission or escalation attempt; `404` not found |
| Example Request | `{ "role": "incident_responder", "is_active": true }` |
| Example Response | `{ "id": "usr_482", "email": "priya@example.com", "role": "incident_responder", "is_active": true, "updated_at": "2026-07-08T09:15:00Z" }` |

---

## 7. Organization APIs

Covers the **administrative/structural** hierarchy: the organization record itself, departments, and the setup/CRUD side of Buildings → Floors → Rooms. The **operational/live-state** layer on top of this hierarchy (twin objects, telemetry, status) is §8 — this split keeps "who owns this container" separate from "what's inside it right now."

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/organizations/me` | Get the current organization's profile/settings | Yes |
| PATCH | `/api/v1/organizations/me` | Update organization settings | Yes (Admin) |
| GET | `/api/v1/departments` | List departments | Yes |
| POST | `/api/v1/departments` | Create a department | Yes (Admin) |
| PATCH / DELETE | `/api/v1/departments/{id}` | Update / archive a department | Yes (Admin) |
| GET | `/api/v1/buildings` | List buildings | Yes |
| POST | `/api/v1/buildings` | Create a building | Yes (SOC Engineer+) |
| GET / PATCH / DELETE | `/api/v1/buildings/{id}` | Get / update / archive a building | Yes |
| GET | `/api/v1/buildings/{id}/floors` | List floors for a building | Yes |
| POST | `/api/v1/buildings/{id}/floors` | Add a floor | Yes (SOC Engineer+) |
| GET / PATCH / DELETE | `/api/v1/floors/{id}` | Get / update / archive a floor | Yes |
| GET | `/api/v1/floors/{id}/rooms` | List rooms/zones on a floor | Yes |
| POST | `/api/v1/floors/{id}/rooms` | Add a room or zone | Yes (SOC Engineer+) |
| GET / PATCH / DELETE | `/api/v1/rooms/{id}` | Get / update / archive a room | Yes |
| GET | `/api/v1/organizations/me/hierarchy` | Full nested tree: org → buildings → floors → rooms | Yes |

### Worked Example — `GET /api/v1/organizations/me/hierarchy`

| Field | Detail |
|---|---|
| Purpose | The Digital Twin frontend feature (SDD §12) loads this **once** on entry rather than waterfalling N requests per hierarchy level |
| Permissions | ABAC-scoped (SDD §19) — a user only sees buildings/floors/rooms within their assigned scope; the tree is **pruned**, not permission-flagged, so no metadata about out-of-scope buildings leaks |
| Query Params | `?depth=floors\|rooms` (optional — limits tree expansion depth for lighter calls) |
| Response Body | Nested JSON tree (see example) |
| Status Codes | `200` success |
| Example Response | `{ "organization": {"id":"org_1","name":"Acme Corp"}, "buildings": [{"id":"bld_1","name":"HQ Tower","floors":[{"id":"flr_3","level":3,"rooms":[{"id":"rm_12","name":"Network Closet 3B","type":"network_closet"}]}]}] }` |

**Notable decision:** this endpoint deliberately denormalizes the recursive-CTE query (SDD §15.1's adjacency-list model) into one nested payload rather than exposing the flat storage shape directly — the storage model (flat, `parent_id`-based) and the wire model (nested tree) are different by design; the API's job is to hide the storage representation, not mirror it.

## 8. Digital Twin APIs

Covers the **operational** layer: objects placed in rooms, their telemetry, live status, and spatial relationships. Builds directly on SDD §15 (Digital Twin Architecture) — no redesign here, only the concrete contract.

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/twin/objects` | List/search twin objects (filter by room, type, status) | Yes |
| POST | `/api/v1/twin/objects` | Place a new object in a room | Yes (SOC Engineer+) |
| GET | `/api/v1/twin/objects/{id}` | Full object detail: status, health, risk, telemetry summary | Yes |
| PATCH | `/api/v1/twin/objects/{id}` | Update object metadata | Yes |
| PATCH | `/api/v1/twin/objects/{id}/placement` | Move/re-parent an object to a different room | Yes (SOC Engineer+) |
| DELETE | `/api/v1/twin/objects/{id}` | Remove an object (soft-delete, SDD §16.3) | Yes (SOC Engineer+) |
| GET | `/api/v1/twin/objects/{id}/telemetry` | Query historical telemetry over a time range | Yes |
| POST | `/api/v1/twin/objects/{id}/telemetry` | Ingest one telemetry sample | Yes (agent API key, not a user token) |
| GET | `/api/v1/twin/objects/{id}/status-history` | Status/health change history (powers Timeline Replay, FR-DT-7) | Yes |
| GET | `/api/v1/twin/spatial/nearby` | Spatial query: objects within N meters / same room / adjacent rooms | Yes |
| GET | `/api/v1/twin/objects/{id}/relationships` | Object-to-object relationships (e.g., "connected to switch X") | Yes |
| POST | `/api/v1/twin/objects/{id}/relationships` | Declare a relationship between two objects | Yes (SOC Engineer+) |

### Worked Example — `POST /api/v1/twin/objects/{id}/telemetry`

| Field | Detail |
|---|---|
| Purpose | Ingest one telemetry sample into the object's history (SDD §15.3, §16.1 TimescaleDB hypertable) |
| Auth | **Agent API key** — the caller here is a machine/sensor, not a logged-in analyst, so this uses the service-credential path (§4), not a user Bearer token |
| Request Body | `{ "metric": string, "value": number, "unit"?: string, "recorded_at": ISO8601 }` |
| Response Body | `{ "accepted": true, "object_status_changed": boolean }` |
| Validation | `recorded_at` rejected if >5 min in the future (clock-skew guard) or >24h old (stale/misconfigured-agent guard); `metric` must be a known metric name for the object's type |
| Status Codes | `202 Accepted` — the write is durable immediately, but status recomputation and the WS broadcast (§23) happen asynchronously, not in this request/response cycle; `400` validation error; `401` invalid agent credential |
| Example Request | `{ "metric": "cpu_temp_c", "value": 71.4, "recorded_at": "2026-07-08T09:14:58Z" }` |
| Example Response | `{ "accepted": true, "object_status_changed": false }` |

### Worked Example — `GET /api/v1/twin/objects/{id}`

| Field | Detail |
|---|---|
| Purpose | The single call the Twin Object Inspector panel (SDD §27) makes when an analyst clicks an object in the 3D scene |
| Response Body | `{ id, name, type, room: {...}, status, health, power_state, risk_score, network_status, connected_devices: [...], active_alerts: [...], latest_telemetry: {...}, metadata: {...} }` — deliberately "everything the inspector needs in one call," to avoid the panel waterfall-requesting five separate endpoints on open |
| Status Codes | `200`, `404` |

**Notable decision:** telemetry ingestion is decoupled from status recomputation (`202` + async) specifically so a burst of agent-sent samples never blocks on the same request/response cycle a human analyst is waiting on elsewhere — the same "heavy or frequent work never blocks the request path" principle as SDD §37.

## 9. Asset Management APIs

**Decision: one `/assets` resource with a `type` filter, not one endpoint family per asset type.** Servers, switches, firewalls, access points, IoT devices, printers, cameras, and environmental sensors are all the same resource shape at the API layer — an Asset with type-specific attributes in a JSONB metadata column (SDD §16.3). Forking into eight near-identical endpoint families (`/servers`, `/switches`, `/firewalls`, ...) would violate this document's own "avoid redundant endpoints" principle for zero behavioral benefit; `type` is a filter, not a routing decision.

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/assets` | List/search assets (filter by `type`, owner, risk, building) | Yes |
| POST | `/api/v1/assets` | Create an asset record | Yes (IT Admin+) |
| POST | `/api/v1/assets/bulk-import` | CSV bulk import (FR-ASSET-3) | Yes (IT Admin+) |
| GET | `/api/v1/assets/{id}` | Get asset detail | Yes |
| PATCH | `/api/v1/assets/{id}` | Update asset (ownership, lifecycle stage) | Yes (IT Admin+) |
| DELETE | `/api/v1/assets/{id}` | Decommission (soft-delete) an asset | Yes (IT Admin+) |
| GET | `/api/v1/assets/{id}/risk` | Composite risk score breakdown | Yes |
| GET | `/api/v1/assets/{id}/dependencies` | Assets this one depends on / that depend on it | Yes |
| POST | `/api/v1/assets/{id}/dependencies` | Declare a dependency edge | Yes (IT Admin+) |
| GET | `/api/v1/assets/{id}/maintenance` | Maintenance history/schedule | Yes |
| POST | `/api/v1/assets/{id}/maintenance` | Log or schedule a maintenance event | Yes (IT Admin+) |

### Worked Example — `GET /api/v1/assets/{id}/risk`

| Field | Detail |
|---|---|
| Purpose | Expose the composite risk score's **breakdown** (vulnerability + exposure + criticality, FR-VULN-3), not just the final number, so an analyst or the AI Analyst (§11) can explain *why* an asset is risky |
| Response Body | `{ "asset_id", "composite_score": 0-100, "components": {"vulnerability_score","exposure_score","criticality_score"}, "contributing_cves": [...], "last_computed_at" }` |
| Status Codes | `200`, `404` |

**Notable decision:** the score is precomputed by a Celery job (SDD §13) and read from a materialized value here, not computed on-the-fly per request — this endpoint is a read of the last computed value plus a `last_computed_at` freshness indicator, keeping it fast (NFR-PERF-2) even though the underlying computation is not.

---

## 10. Security Operations APIs

The largest domain by endpoint count, matching the SDD's own emphasis (most functional requirements are SOC-module requirements). No artificial endpoint reduction is applied here the way it was in §9 — Alerts, Incidents, IOCs, CVEs, and Vulnerabilities are genuinely distinct resource types with distinct lifecycles, not type-variants of one resource.

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/events` | Query security events (filter, cursor-paginated) | Yes |
| GET | `/api/v1/events/{id}` | Get a single event's detail | Yes |
| GET | `/api/v1/alerts` | List alerts | Yes |
| GET | `/api/v1/alerts/{id}` | Get alert detail | Yes |
| PATCH | `/api/v1/alerts/{id}` | Acknowledge, dismiss, or assign an alert | Yes |
| GET | `/api/v1/incidents` | List/search incidents | Yes |
| POST | `/api/v1/incidents` | Create an incident, standalone or from grouped alerts | Yes (Incident Responder+) |
| GET | `/api/v1/incidents/{id}` | Full incident detail (investigation context) | Yes |
| PATCH | `/api/v1/incidents/{id}` | Update status, severity, assignee | Yes (Incident Responder+) |
| POST | `/api/v1/incidents/{id}/alerts` | Attach an existing alert to this incident | Yes (Incident Responder+) |
| GET | `/api/v1/incidents/{id}/timeline` | Reconstructed, time-ordered timeline | Yes |
| GET / POST | `/api/v1/incidents/{id}/notes` | List / add investigation notes | Yes |
| GET / POST | `/api/v1/incidents/{id}/mitre` | List / confirm MITRE technique mappings | Yes (Incident Responder+ to write) |
| GET / POST | `/api/v1/incidents/{id}/evidence` | List / attach evidence (file, log excerpt, screenshot) | Yes |
| GET / POST | `/api/v1/threat-intel/feeds` | List / register threat intel feed sources | Yes (SOC Engineer+) |
| GET / POST | `/api/v1/iocs` | Search / create Indicators of Compromise | Yes (write: Red/Blue Team, SOC Engineer) |
| GET | `/api/v1/iocs/{id}/matches` | Events/assets matched against this IOC | Yes |
| GET | `/api/v1/cves` | Search the local CVE database | Yes |
| GET | `/api/v1/cves/{cve_id}` | CVE detail | Yes |
| GET | `/api/v1/vulnerabilities` | List vulnerability findings | Yes |
| GET / POST | `/api/v1/vulnerabilities/scans` | List past/scheduled scans / trigger a new one | Yes (write: IT Admin+) |
| GET | `/api/v1/vulnerabilities/scans/{id}` | Scan status/results | Yes |
| POST | `/api/v1/threat-hunting/queries` | Run an ad hoc hunting query | Yes (Blue/Red Team+) |
| GET / POST | `/api/v1/threat-hunting/saved-queries` | List / save a hunting query | Yes |

### Worked Example — `POST /api/v1/incidents`

| Field | Detail |
|---|---|
| Purpose | Create an incident, standalone or by grouping existing alerts (FR-INC-1) |
| Headers | **`Idempotency-Key` required** — this creates a resource with a real-world side effect; a client retry after a network timeout must not create two incidents (§1) |
| Request Body | `{ "title", "severity", "alert_ids"?: [...], "description"? }` |
| Response Body | The created incident, including its auto-generated ID and an initial timeline entry |
| Validation | `severity` must be a known enum value; any `alert_ids` must exist and be within the caller's ABAC scope |
| Status Codes | `201` created; `200` if the `Idempotency-Key` matches a prior successful request (returns the original result, not a duplicate); `400` validation; `403` scope violation |
| Example Request | `{ "title": "Suspicious lateral movement — Floor 3", "severity": "high", "alert_ids": ["alt_88", "alt_91"] }` |
| Example Response | `{ "id": "inc_501", "title": "Suspicious lateral movement — Floor 3", "severity": "high", "status": "open", "created_at": "2026-07-08T09:10:00Z" }` |

### Worked Example — `POST /api/v1/vulnerabilities/scans`

| Field | Detail |
|---|---|
| Purpose | Trigger a vulnerability scan against a set of assets (FR-VULN-1) — the canonical long-running-job pattern (§2) |
| Request Body | `{ "target": "asset_ids" \| "building_id" \| "all", "asset_ids"?: [...], "building_id"?: string }` |
| Response Body | `{ "job_id", "status": "queued", "poll_url", "ws_topic" }` — the client either polls `poll_url` or subscribes to `ws_topic` (§21) for a `scan.completed` event (§22), never blocks on the HTTP connection |
| Status Codes | `202` accepted; `400` invalid target spec; `409` if an identical scan is already running against the same target (prevents redundant concurrent scans) |
| Example Response | `{ "job_id": "job_772", "status": "queued", "poll_url": "/api/v1/vulnerabilities/scans/job_772", "ws_topic": "scans:job_772" }` |

## 11. AI APIs

Every endpoint here calls into the provider-agnostic LLM adapter from SDD §14 — none of them are aware whether the response came from a cloud API or a local Ollama model, and none of them can take action (SDD §34.6): the AI Analyst only reads, via the same permission-checked service layer as every other client, and only ever returns text/structured suggestions.

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| POST | `/api/v1/ai/conversations` | Start a new AI Analyst conversation (optionally scoped to an incident/alert) | Yes |
| GET | `/api/v1/ai/conversations` | List past conversations (Prompt History) | Yes |
| GET | `/api/v1/ai/conversations/{id}` | Get a conversation's full message history | Yes |
| POST | `/api/v1/ai/conversations/{id}/messages` | Send a chat message — response streams over WebSocket | Yes |
| POST | `/api/v1/ai/explain` | One-shot explanation of a specific alert or incident (FR-AI-1) | Yes |
| POST | `/api/v1/ai/root-cause` | One-shot root-cause hypothesis for an incident (FR-AI-2) | Yes |
| POST | `/api/v1/ai/mitre-suggest` | One-shot MITRE technique mapping suggestion | Yes |
| POST | `/api/v1/ai/search` | Natural-language search over events/assets (FR-AI-3) | Yes |
| POST | `/api/v1/ai/recommendations` | Generate recommended next actions for an incident | Yes |
| POST | `/api/v1/ai/reports/executive` | Draft an executive report from a date range/incident set (FR-AI-4, async) | Yes (Security Manager+) |
| GET / PATCH | `/api/v1/ai/provider` | Get / switch the active AI provider and model | Yes (Admin) |

### Worked Example — `POST /api/v1/ai/conversations/{id}/messages`

| Field | Detail |
|---|---|
| Purpose | Send a chat message to the AI Analyst within an existing conversation |
| Request Body | `{ "content": string }` |
| Response Body (immediate) | `{ "message_id", "status": "streaming", "ws_topic": "ai:conversation:{id}" }` — the token-by-token reply streams over the existing WebSocket Gateway (SDD §22) |
| Status Codes | `202` accepted (streaming started); `404` conversation not found; `403` not the conversation's owner or, if attached to an incident, not within the caller's ABAC scope for that incident |
| Example Request | `{ "content": "Why was this flagged as lateral movement?" }` |
| Example Response | `{ "message_id": "msg_9012", "status": "streaming", "ws_topic": "ai:conversation:conv_44" }` |

**Decision: stream AI responses over the existing WebSocket Gateway, not a second HTTP Server-Sent Events (SSE) channel.** SSE was considered specifically because it's a common pattern for LLM token streaming. *Tradeoff:* SSE is simpler to set up per-endpoint, but SENTINEL-X already operates one authenticated, topic-scoped, horizontally-scaled real-time transport (SDD §22) — standing up a second streaming mechanism just for AI would duplicate auth and scaling work for no real benefit. *Recommendation:* reuse the WS Gateway; AI streams are just another topic (`ai:conversation:{id}`) alongside alerts and twin state.

### Worked Example — `POST /api/v1/ai/explain`

| Field | Detail |
|---|---|
| Purpose | One-shot, non-conversational explanation of a specific alert or incident (FR-AI-1) — the "explain this" button, not a chat |
| Request Body | `{ "resource_type": "alert" \| "incident", "resource_id": string }` |
| Response Body | `{ "explanation", "confidence": 0.0-1.0, "cited_evidence": [{"type","id","excerpt"}], "generated_at", "model_used" }` |
| Validation | The resource must exist and be within the caller's ABAC scope — the AI can only read what its calling user could already read (SDD §34.6) |
| Status Codes | `200`, `404`, `403` |
| Example Response | `{ "explanation": "This alert correlates repeated failed SMB authentication attempts from one host against three domain controllers within 90 seconds, a pattern consistent with automated credential-spraying.", "confidence": 0.82, "cited_evidence": [{"type":"event","id":"evt_5521","excerpt":"4 failed SMB auth attempts, 09:14:02-09:14:41"}], "generated_at": "2026-07-08T09:16:00Z", "model_used": "cloud-provider-v1" }` |

**Contract-wide rule:** `confidence`, `cited_evidence`, and `model_used` are **mandatory fields on every AI response type** — chat messages, explanations, root-cause hypotheses, recommendations, and reports alike — not a one-off feature of this endpoint. Together they are the concrete wire-level form of SDD §14.3/§34.6's "AI-generated, verify" requirement: no AI response ships without a way for the analyst to check it.

---

## 12. Dashboard APIs

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/dashboard/widgets` | List available widget types | Yes |
| GET / PUT | `/api/v1/dashboard/layout` | Get / save the current user's dashboard layout | Yes |
| GET | `/api/v1/dashboard/stats/summary` | Top-line stats: open incidents, alert count by severity, asset health (FR-DASH-1) | Yes |
| GET | `/api/v1/dashboard/charts/{chart_id}` | Data for a specific chart widget | Yes |
| POST | `/api/v1/dashboard/pinned` | Pin an item (incident, asset, report) to the dashboard | Yes |
| DELETE | `/api/v1/dashboard/pinned/{id}` | Unpin an item | Yes |

### Worked Example — `GET /api/v1/dashboard/stats/summary`

| Field | Detail |
|---|---|
| Purpose | The single call the landing dashboard (FR-DASH-1) makes on load |
| Response Body | `{ "open_incidents": {"critical":2,"high":5,"medium":11}, "alerts_last_24h": 340, "asset_health": {"healthy":9820,"degraded":140,"critical":40}, "top_risk_buildings": [{"building_id","name","risk_score"}] }` |
| Caching | Backed by Redis with a short (15s) TTL (SDD §37) — this endpoint is hit by every session on every dashboard load, so it is deliberately a cache read, not a live aggregate query, in exchange for at-most-15-seconds staleness |
| Status Codes | `200` |

## 13. Reporting APIs

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| POST | `/api/v1/reports` | Generate a report — incident, executive, or compliance (async) | Yes |
| GET | `/api/v1/reports` | List generated reports | Yes |
| GET | `/api/v1/reports/{id}` | Report metadata/status | Yes |
| GET | `/api/v1/reports/{id}/download` | Download the generated file | Yes |
| GET / POST | `/api/v1/reports/scheduled` | List / create a recurring scheduled report | Yes (write: Security Manager+) |
| DELETE | `/api/v1/reports/scheduled/{id}` | Cancel a scheduled report | Yes |

### Worked Example — `POST /api/v1/reports`

| Field | Detail |
|---|---|
| Purpose | Generate an incident, executive, or compliance report (FR-REP-1) — always async, same job pattern as §10's vulnerability scan |
| Request Body | `{ "type": "incident" \| "executive" \| "compliance", "format": "pdf" \| "docx", "scope": {"incident_ids"?, "date_range"?, "building_ids"?} }` |
| Response Body | `{ "job_id", "status": "queued", "poll_url", "ws_topic": "reports:{job_id}" }` |
| Validation | `scope` must match `type` (e.g., an executive report needs a `date_range`, not a bare `incident_ids` list) |
| Status Codes | `202` accepted; `400` invalid scope for the requested type |

**Notable decision:** an AI-drafted executive report (§11, FR-AI-4) is generated through this same `/reports` endpoint with `type: "executive"` and an added `draft_via_ai: true` flag — it is **not** a separate AI-only endpoint, because from the reporting subsystem's point of view an AI-drafted report and a template-assembled one are the same resource with a different generation strategy; keeping one endpoint avoids a parallel, redundant reporting pathway.

## 14. Plugin APIs

**Decision: plugins are webhook/API-credential-based integrations, not arbitrary code executed inside SENTINEL-X's trust boundary.** A plugin registers a manifest (declared capabilities, a callback URL, and the permission scopes it requests); once approved, it receives its own scoped API credential and interacts with SENTINEL-X exactly like any other authenticated client (§4) — it is never given a code-execution path inside the platform's process space. *Alternative considered:* an embedded/sandboxed code-execution model (plugins run as in-process or containerized code SENTINEL-X invokes directly). *Tradeoff:* embedded execution is more powerful (plugins can do more, faster, without round-trips) but turns every plugin into a supply-chain trust decision inside a security product's own runtime — exactly the risk category SDD §34.6 already rejected for the AI Analyst. *Recommendation:* webhook/credential-based integration — strictly weaker in capability, strictly safer, and consistent with the "no component becomes a privileged actor by construction" principle applied everywhere else in this system (SDD §34.6).

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| POST | `/api/v1/plugins/register` | Register a new plugin by submitting its manifest | Yes (Admin) |
| GET | `/api/v1/plugins` | List registered plugins | Yes |
| GET | `/api/v1/plugins/{id}` | Plugin detail: manifest, approval status, health | Yes |
| PATCH | `/api/v1/plugins/{id}` | Update configuration or approval status | Yes (Admin) |
| DELETE | `/api/v1/plugins/{id}` | Deregister a plugin | Yes (Admin) |
| POST | `/api/v1/plugins/{id}/approve` | Approve a pending plugin's requested permission scopes | Yes (Admin) |
| POST | `/api/v1/plugins/{id}/heartbeat` | Plugin-authenticated health check-in | Yes (plugin credential) |
| GET | `/api/v1/plugins/{id}/health` | Current health status | Yes |

### Worked Example — `POST /api/v1/plugins/register`

| Field | Detail |
|---|---|
| Purpose | Submit a plugin manifest to begin registration |
| Request Body | `{ "name", "version", "callback_url", "requested_scopes": ["events:read", "iocs:write"], "description" }` |
| Response Body | `{ "id", "status": "pending_approval", "manifest": {...} }` — the plugin is **inert** (cannot call anything) until an Admin approves it via `POST /plugins/{id}/approve` |
| Validation | `requested_scopes` must be a subset of scopes that exist in the permission model (SDD §19) — a plugin cannot request a scope that doesn't correspond to a real, named permission |
| Status Codes | `201` created (in `pending_approval` state); `400` invalid manifest or unknown scope requested |

## 15. Simulation APIs

Backs the Student/Demo Mode persona (SDD §4, §7) and QA's synthetic test-data generator (SDD §42) — one engine, two consumers.

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/simulations/scenarios` | List available scenarios | Yes |
| POST | `/api/v1/simulations` | Load and start a simulation from a scenario | Yes (SOC Engineer+, or Student in Demo Mode) |
| GET | `/api/v1/simulations/{id}` | Get simulation status | Yes |
| POST | `/api/v1/simulations/{id}/pause` | Pause | Yes |
| POST | `/api/v1/simulations/{id}/resume` | Resume | Yes |
| POST | `/api/v1/simulations/{id}/reset` | Reset to the scenario's start state | Yes |
| PATCH | `/api/v1/simulations/{id}/speed` | Set playback speed multiplier | Yes |
| DELETE | `/api/v1/simulations/{id}` | Stop and tear down | Yes |

### Worked Example — `POST /api/v1/simulations`

| Field | Detail |
|---|---|
| Purpose | Start a simulation: synthetic users, devices, and telemetry generated against a loaded scenario |
| Request Body | `{ "scenario_id", "speed"?: number, "namespace"?: "demo" }` |
| Response Body | `{ "id", "status": "running", "scenario_id", "started_at" }` |
| Status Codes | `201`, `400` unknown scenario |

**Critical design decision:** every event, alert, incident, and telemetry sample the simulation engine produces is written with `is_synthetic: true` and scoped to the `demo` ABAC namespace (SDD §19–20) — this is not a display filter applied after the fact, it is enforced at the write path, so simulated data is **structurally incapable** of appearing in a real dashboard, real metrics, or a real analyst's alert queue. This is the same guarantee the Student persona's sandboxing (SDD §4, §7) depends on.

## 16. Future Hardware APIs

**Future only — no implementation required in V1 (SDD §8, V2.0).** These contracts exist now so the Digital Twin's telemetry/metadata schema (SDD §15.5) never needs a breaking migration when hardware integration ships; they are not built against in V1.

| Method | Path | Purpose | Status |
|---|---|---|---|
| POST | `/api/v1/hardware/esp32/register` | Register a new ESP32 device against a twin object | Future (V2.0) |
| POST | `/api/v1/hardware/esp32/{id}/heartbeat` | Device liveness check-in | Future (V2.0) |
| GET | `/api/v1/hardware/esp32/{id}/firmware` | Current firmware version / update availability | Future (V2.0) |
| POST | `/api/v1/hardware/mqtt/telemetry` | MQTT-bridged telemetry ingestion (bulk, via the MQTT gateway rather than per-sample REST calls) | Future (V2.0) |
| GET | `/api/v1/hardware/devices` | List registered hardware devices and their pairing status | Future (V2.0) |

**Design intent (why these shapes, now):** `POST /esp32/register` mirrors the existing agent-API-key pattern from §8 rather than inventing a new credential type — a future ESP32 device is architecturally "just another telemetry agent" that happens to be a physical sensor instead of a software forwarder. `POST /mqtt/telemetry` is deliberately separate from the per-object `POST /twin/objects/{id}/telemetry` (§8) because MQTT-sourced hardware telemetry arrives in bursts across many devices at once and is better modeled as a bulk/bridged ingestion path than N individual REST calls — the MQTT gateway (backend-internal) fans that bulk stream back out into the same per-object telemetry writes §8 already defines, so the *storage* contract doesn't fork even though the *ingestion transport* does.

## 17. Search APIs

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/search` | Global search across all resource types | Yes |
| GET | `/api/v1/search/assets` | Scoped asset search | Yes |
| GET | `/api/v1/search/alerts` | Scoped alert search | Yes |
| GET | `/api/v1/search/incidents` | Scoped incident search | Yes |
| GET | `/api/v1/search/buildings` | Scoped building/room search | Yes |
| GET | `/api/v1/search/users` | Scoped user search | Yes (Admin) |

### Worked Example — `GET /api/v1/search`

| Field | Detail |
|---|---|
| Purpose | Powers the Command Palette (SDD §27) — one query box, results grouped by type |
| Query Params | `?q=string&types=assets,incidents,alerts` (optional type filter) |
| Response Body | `{ "results": {"assets": [...], "incidents": [...], "alerts": [...]}, "took_ms": 42 }` — grouped by type, not a flat mixed list, so the UI can render type-appropriate result rows |
| Validation | `q` minimum 2 characters (avoids expensive single-character wildcard scans) |
| Status Codes | `200` |

**Notable decision:** results are filtered through the same ABAC scoping as every other read (SDD §19) *before* ranking — a user never sees a hit count or snippet for a resource outside their scope, even as a "1 result you can't view" placeholder, since that itself would leak information.

## 18. Notification APIs

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/notifications` | List notifications for the current user | Yes |
| PATCH | `/api/v1/notifications/{id}` | Mark read / dismissed | Yes |
| POST | `/api/v1/notifications/mark-all-read` | Bulk mark read | Yes |
| GET / PUT | `/api/v1/notifications/subscriptions` | Get / update which events notify the user, and via which channel | Yes |

### Worked Example — `PUT /api/v1/notifications/subscriptions`

| Field | Detail |
|---|---|
| Purpose | Let each user choose which WebSocket event types (§22) also generate a persistent notification, and through which channel (in-app, email) |
| Request Body | `{ "subscriptions": [{"event_type": "alert.created", "severity_min": "high", "channels": ["in_app","email"]}, ...] }` |
| Response Body | The saved subscription set |
| Status Codes | `200`, `400` unknown event type |

## 19. Audit APIs

| Method | Path | Purpose | Auth Required |
|---|---|---|---|
| GET | `/api/v1/audit-log` | Query the audit log, paginated and filterable | Yes (Admin, Security Manager) |
| GET | `/api/v1/audit-log/{id}` | Single audit entry detail | Yes (Admin, Security Manager) |
| GET | `/api/v1/audit-log/export` | Export for compliance (CSV/JSON, async for large ranges) | Yes (Admin) |

### Worked Example — `GET /api/v1/audit-log`

| Field | Detail |
|---|---|
| Purpose | Read access to the immutable, hash-chained audit log (SDD §16, §35) |
| Query Params | `?actor_id=&action=&from=&to=&cursor=&limit=` |
| Response Body | `{ "items": [{"id","actor_id","action","resource_type","resource_id","timestamp","hash","prev_hash"}], "next_cursor" }` — `hash`/`prev_hash` are returned so a client can independently verify the chain hasn't been tampered with, not just trust the server's word for it |
| Status Codes | `200` |

---

## 20. REST Endpoint Catalog

The complete endpoint surface, one row each, in the order defined by §4–19. This is the "scan the whole API in one table" view; permission detail, request/response shapes, and validation rules for the worked examples live in the referenced section — everything else follows that domain's stated conventions.

| Domain (§) | Method(s) | Path | Purpose |
|---|---|---|---|
| Auth (4) | POST | `/auth/login` | Authenticate, issue tokens or MFA challenge |
| Auth (4) | POST | `/auth/mfa/verify` | Complete login via TOTP |
| Auth (4) | POST | `/auth/refresh` | Rotate refresh token, issue new access token |
| Auth (4) | POST | `/auth/logout` | Revoke current session |
| Auth (4) | POST | `/auth/logout-all` | Revoke all sessions |
| Auth (4) | POST | `/auth/forgot-password` | Request password reset email |
| Auth (4) | POST | `/auth/reset-password` | Complete password reset |
| Auth (4) | POST | `/auth/verify-email` | Confirm email address |
| Auth (4) | POST | `/auth/resend-verification` | Resend verification email |
| Auth (4) | POST | `/auth/mfa/setup` | Begin TOTP enrollment |
| Auth (4) | POST | `/auth/mfa/confirm` | Confirm TOTP enrollment |
| Auth (4) | DELETE | `/auth/mfa` | Disable MFA |
| Auth (4) | GET | `/auth/sessions` | List active sessions |
| Auth (4) | DELETE | `/auth/sessions/{id}` | Revoke a session |
| Auth (4) | POST/GET | `/auth/api-keys` | Create / list API keys |
| Auth (4) | DELETE | `/auth/api-keys/{id}` | Revoke an API key |
| Auth (4) | POST/GET | `/auth/personal-access-tokens` | Create / list PATs |
| Auth (4) | DELETE | `/auth/personal-access-tokens/{id}` | Revoke a PAT |
| Authorization (5) | GET | `/authz/permissions` | Current user's effective permissions |
| Authorization (5) | POST | `/authz/check` | Instance-level permission check |
| User (6) | GET/PATCH | `/users/me` | Get / update own profile |
| User (6) | GET/PUT | `/users/me/preferences` | Get / set UI preferences |
| User (6) | GET/PUT | `/users/me/notification-settings` | Get / set notification settings |
| User (6) | POST | `/users/me/avatar` | Upload avatar |
| User (6) | GET | `/users/me/activity` | Own recent activity |
| User (6) | GET | `/users` | List users (Admin) |
| User (6) | GET/PATCH | `/users/{id}` | Get / update another user (Admin) |
| Organization (7) | GET/PATCH | `/organizations/me` | Get / update org settings |
| Organization (7) | GET/POST | `/departments` | List / create departments |
| Organization (7) | PATCH/DELETE | `/departments/{id}` | Update / archive a department |
| Organization (7) | GET/POST | `/buildings` | List / create buildings |
| Organization (7) | GET/PATCH/DELETE | `/buildings/{id}` | Get / update / archive a building |
| Organization (7) | GET/POST | `/buildings/{id}/floors` | List / add floors |
| Organization (7) | GET/PATCH/DELETE | `/floors/{id}` | Get / update / archive a floor |
| Organization (7) | GET/POST | `/floors/{id}/rooms` | List / add rooms |
| Organization (7) | GET/PATCH/DELETE | `/rooms/{id}` | Get / update / archive a room |
| Organization (7) | GET | `/organizations/me/hierarchy` | Full nested spatial tree |
| Digital Twin (8) | GET/POST | `/twin/objects` | List/search / place objects |
| Digital Twin (8) | GET/PATCH/DELETE | `/twin/objects/{id}` | Get / update / remove an object |
| Digital Twin (8) | PATCH | `/twin/objects/{id}/placement` | Move/re-parent an object |
| Digital Twin (8) | GET/POST | `/twin/objects/{id}/telemetry` | Query / ingest telemetry |
| Digital Twin (8) | GET | `/twin/objects/{id}/status-history` | Status/health change history |
| Digital Twin (8) | GET | `/twin/spatial/nearby` | Spatial proximity query |
| Digital Twin (8) | GET/POST | `/twin/objects/{id}/relationships` | List / declare object relationships |
| Asset Management (9) | GET/POST | `/assets` | List/search / create assets |
| Asset Management (9) | POST | `/assets/bulk-import` | CSV bulk import |
| Asset Management (9) | GET/PATCH/DELETE | `/assets/{id}` | Get / update / decommission |
| Asset Management (9) | GET | `/assets/{id}/risk` | Composite risk breakdown |
| Asset Management (9) | GET/POST | `/assets/{id}/dependencies` | List / declare dependencies |
| Asset Management (9) | GET/POST | `/assets/{id}/maintenance` | History / log maintenance |
| Security Ops (10) | GET | `/events`, `/events/{id}` | Query events / event detail |
| Security Ops (10) | GET/PATCH | `/alerts`, `/alerts/{id}` | List / detail / update alerts |
| Security Ops (10) | GET/POST/PATCH | `/incidents`, `/incidents/{id}` | List / create / detail / update incidents |
| Security Ops (10) | POST | `/incidents/{id}/alerts` | Attach an alert to an incident |
| Security Ops (10) | GET | `/incidents/{id}/timeline` | Reconstructed timeline |
| Security Ops (10) | GET/POST | `/incidents/{id}/notes` | List / add notes |
| Security Ops (10) | GET/POST | `/incidents/{id}/mitre` | List / confirm MITRE mappings |
| Security Ops (10) | GET/POST | `/incidents/{id}/evidence` | List / attach evidence |
| Security Ops (10) | GET/POST | `/threat-intel/feeds` | List / register feeds |
| Security Ops (10) | GET/POST | `/iocs` | Search / create IOCs |
| Security Ops (10) | GET | `/iocs/{id}/matches` | Matched events/assets |
| Security Ops (10) | GET | `/cves`, `/cves/{cve_id}` | Search / detail CVEs |
| Security Ops (10) | GET | `/vulnerabilities` | List findings |
| Security Ops (10) | GET/POST | `/vulnerabilities/scans` | List/schedule / trigger scans |
| Security Ops (10) | GET | `/vulnerabilities/scans/{id}` | Scan status/results |
| Security Ops (10) | POST | `/threat-hunting/queries` | Run an ad hoc query |
| Security Ops (10) | GET/POST | `/threat-hunting/saved-queries` | List / save queries |
| AI (11) | POST/GET | `/ai/conversations` | Start / list conversations |
| AI (11) | GET | `/ai/conversations/{id}` | Full message history |
| AI (11) | POST | `/ai/conversations/{id}/messages` | Send a chat message (streams over WS) |
| AI (11) | POST | `/ai/explain` | One-shot alert/incident explanation |
| AI (11) | POST | `/ai/root-cause` | Root-cause hypothesis |
| AI (11) | POST | `/ai/mitre-suggest` | MITRE mapping suggestion |
| AI (11) | POST | `/ai/search` | Natural-language search |
| AI (11) | POST | `/ai/recommendations` | Recommended next actions |
| AI (11) | POST | `/ai/reports/executive` | Draft executive report (async) |
| AI (11) | GET/PATCH | `/ai/provider` | Get / switch active AI provider |
| Dashboard (12) | GET | `/dashboard/widgets` | Available widget types |
| Dashboard (12) | GET/PUT | `/dashboard/layout` | Get / save layout |
| Dashboard (12) | GET | `/dashboard/stats/summary` | Top-line stats |
| Dashboard (12) | GET | `/dashboard/charts/{id}` | Chart widget data |
| Dashboard (12) | POST/DELETE | `/dashboard/pinned` | Pin / unpin an item |
| Reporting (13) | POST/GET | `/reports` | Generate / list reports |
| Reporting (13) | GET | `/reports/{id}` | Report status |
| Reporting (13) | GET | `/reports/{id}/download` | Download file |
| Reporting (13) | GET/POST/DELETE | `/reports/scheduled` | List / create / cancel scheduled reports |
| Plugin (14) | POST | `/plugins/register` | Submit a plugin manifest |
| Plugin (14) | GET | `/plugins`, `/plugins/{id}` | List / detail plugins |
| Plugin (14) | PATCH/DELETE | `/plugins/{id}` | Update / deregister |
| Plugin (14) | POST | `/plugins/{id}/approve` | Approve requested scopes |
| Plugin (14) | POST | `/plugins/{id}/heartbeat` | Plugin health check-in |
| Plugin (14) | GET | `/plugins/{id}/health` | Current health status |
| Simulation (15) | GET | `/simulations/scenarios` | List scenarios |
| Simulation (15) | POST | `/simulations` | Load/start a simulation |
| Simulation (15) | GET/DELETE | `/simulations/{id}` | Status / stop |
| Simulation (15) | POST | `/simulations/{id}/pause`, `/resume`, `/reset` | Playback control |
| Simulation (15) | PATCH | `/simulations/{id}/speed` | Set playback speed |
| Future Hardware (16) | POST | `/hardware/esp32/register` | *(Future)* Register a device |
| Future Hardware (16) | POST | `/hardware/esp32/{id}/heartbeat` | *(Future)* Device liveness |
| Future Hardware (16) | GET | `/hardware/esp32/{id}/firmware` | *(Future)* Firmware status |
| Future Hardware (16) | POST | `/hardware/mqtt/telemetry` | *(Future)* Bulk MQTT ingestion |
| Future Hardware (16) | GET | `/hardware/devices` | *(Future)* List devices |
| Search (17) | GET | `/search` | Global search |
| Search (17) | GET | `/search/assets`, `/alerts`, `/incidents`, `/buildings`, `/users` | Scoped search per resource type |
| Notification (18) | GET/PATCH | `/notifications`, `/notifications/{id}` | List / mark read-dismissed |
| Notification (18) | POST | `/notifications/mark-all-read` | Bulk mark read |
| Notification (18) | GET/PUT | `/notifications/subscriptions` | Get / update subscriptions |
| Audit (19) | GET | `/audit-log`, `/audit-log/{id}` | Query / detail audit entries |
| Audit (19) | GET | `/audit-log/export` | Export for compliance |

All paths above are relative to `/api/v1` (§3). Full request/response contracts for the endpoints marked as "Worked Example" in §4–19 are the reference pattern every other row in its domain follows.

---

## 21. WebSocket Architecture

Elaborates SDD §22 (native WebSockets + Redis Pub/Sub fan-out, chosen over Socket.IO/SSE — not revisited here) into a full protocol specification.

### Namespaces and Channels

A **namespace** is a top-level event category; a **channel** is the specific topic string a client subscribes to within it. One WS connection can hold many simultaneous channel subscriptions across namespaces — clients never need more than one socket.

| Namespace | Example Channel | Scope |
|---|---|---|
| `twin` | `twin:building-3` | All object/room status deltas in one building |
| `alerts` | `alerts:*` (global) or `alerts:building-3` | New alerts, org-wide or building-scoped |
| `incidents` | `incidents:inc_501` | Updates to one specific incident |
| `ai` | `ai:conversation:conv_44` | One AI Analyst conversation's stream |
| `simulations` | `simulations:sim_9` | One simulation run's playback events |
| `plugins` | `plugins:*` | Plugin health/connectivity (Admin only) |
| `scans` | `scans:job_772` | One scan job's progress |
| `reports` | `reports:job_881` | One report job's progress |
| `system` | `system:*` | Platform-wide announcements |

### Connection Lifecycle

1. Client calls `POST /api/v1/ws/ticket` (Bearer-authenticated) → `{ "ticket", "expires_in": 30 }`. **The ticket, not the JWT, is what appears in the WS URL** — access tokens are deliberately kept out of URLs, since URLs get logged by intermediate proxies/NGINX access logs (§26); a single-use, 30-second ticket is safe to appear there because a leaked ticket is worthless after one use or 30 seconds.
2. Client opens `wss://.../ws?ticket={ticket}`.
3. Server validates the ticket, upgrades the connection, and registers it in the connection registry keyed by user ID.
4. Client sends `{"type":"subscribe","channel":"twin:building-3"}` per channel it wants. Server responds `{"type":"subscribed","channel":"..."}` or `{"type":"error","channel":"...","reason":"out_of_scope"}` if the channel is outside the user's ABAC scope (SDD §19) — subscription requests are re-checked against the same scoping as any REST read, not trusted from the client.
5. Server sends `{"type":"ping"}` every 30s; client must reply `{"type":"pong"}` within 10s or the connection is considered dead and cleaned up.
6. On disconnect, the client reconnects with exponential backoff (1s, 2s, 4s, 8s, capped at 30s, plus jitter) and re-subscribes to its prior channel set from local state.

### Broadcasting and Scaling

Consistent with SDD §22/§38: any API instance can publish an event; delivery to the right client's socket happens via Redis Pub/Sub, so a publish from instance A reaches a client connected to instance B without requiring load-balancer session affinity. At V1 scale, each instance subscribes to Redis channels for **all** namespaces (simplest to operate); the refinement of subscribing only to channels with at least one locally-connected client is a documented optimization to apply if Redis fan-out volume becomes measurable overhead (SDD §38's named scale-up triggers), not a V1 requirement.

## 22. WebSocket Event Catalog

Every event uses the envelope defined in SDD §22 (`type`, `version`, `topic`, `payload`, `ts`). The table below is the complete catalog; full JSON is worked out for the four most structurally distinct events, since the rest follow the same envelope with a different `payload` shape.

| Event Type | Namespace | Trigger | Consumers | Frequency |
|---|---|---|---|---|
| `asset.updated` | assets | Asset record edited or its computed risk score changes | Asset Inventory UI, Dashboard | Low — on edit/recompute only |
| `alert.created` | alerts | An event crosses the alert threshold (FR-EVT-2) | Dashboard, Alert Queue, Notifications | Bursty — spikes during active incidents |
| `alert.updated` | alerts | Ack/dismiss/assign | Alert Queue, assignee's Notifications | Low |
| `incident.created` | incidents | New incident opened (§10) | Dashboard, Incident List | Low |
| `incident.updated` | incidents | Status/severity/assignee change | Incident List, Investigation Workspace | Low |
| `incident.note_added` | incidents | A note is added | Investigation Workspace (all viewers) | Low |
| `detection.flagged` | detections | ML model flags something **below** the alert threshold | Threat Hunting live feed (opt-in) | High — this is the noisiest stream by design, so it is its own namespace clients subscribe to deliberately, not bundled into `alerts` |
| `twin.object.status_changed` | twin | An object's computed status/health changes | Digital Twin 3D scene, Object Inspector | Medium |
| `twin.object.telemetry` | twin | A raw telemetry sample lands (SDD §37: client-coalesced to ~10Hz for rendering even if this fires faster) | Digital Twin (only for the currently-inspected object) | High for a subscribed object, but subscriptions are narrow by design |
| `twin.room.status_changed` | twin | A room's aggregate status changes | Floor-plan / top-down view | Low |
| `dashboard.stats_invalidated` | dashboard | The 15s stats cache (§12) is recomputed with a material change | Dashboard | Low — a cache-invalidation ping, carries no payload beyond "refetch," to avoid double-shipping the same data over REST and WS |
| `simulation.started` / `simulation.stopped` | simulations | Simulation lifecycle transitions (§15) | Demo Mode UI, QA harness | Low |
| `simulation.status_changed` | simulations | Pause / resume / speed change / reset | Demo Mode UI | Low |
| `plugin.connected` / `plugin.disconnected` | plugins | A plugin's heartbeat (§14) starts/stops arriving on schedule | Admin Plugin Console | Low |
| `ai.response.chunk` | ai | One streamed token/chunk during generation (§11) | The requesting conversation's UI | High during an active generation, zero otherwise |
| `ai.response.complete` | ai | Generation finished — the "AI Response Ready" event | Same, plus persisted to conversation history | Low |
| `scan.progress` / `scan.completed` | scans | Vulnerability scan job progress/completion (§10) | Vulnerability Scanner UI | Low |
| `report.completed` | reports | Report generation job finished (§13) | Reporting UI | Low |
| `threat_intel.feed_synced` | threat-intel | A feed sync job completes | Threat Intel UI | Low (scheduled) |
| `ioc.matched` | threat-intel | A new IOC match is found against events | Investigation Workspace, Threat Hunting | Medium |
| `notification.created` | notifications | Any subscribed event also has a persistent-notification rule (§18) match | Notification bell/inbox | Matches underlying event rate |
| `session.revoked` | session | Forced logout — Admin action or refresh-token-reuse detection (§4) | The affected user's client only | Rare |
| `system.announcement` | system | Platform-wide notice (maintenance window, etc.) | All connected clients | Rare |

### Worked Examples

**`alert.created`**
```json
{
  "type": "alert.created",
  "version": 1,
  "topic": "alerts:building-3",
  "payload": {
    "alert_id": "alt_88",
    "severity": "high",
    "asset_id": "ast_204",
    "building_id": "bld_3",
    "room_id": "rm_12",
    "summary": "Repeated failed SMB auth attempts"
  },
  "ts": "2026-07-08T09:14:41Z"
}
```

**`twin.object.status_changed`**
```json
{
  "type": "twin.object.status_changed",
  "version": 1,
  "topic": "twin:building-3",
  "payload": { "object_id": "obj_558", "status": "critical", "risk_score": 87, "active_alert_ids": ["alt_88"] },
  "ts": "2026-07-08T09:14:42Z"
}
```

**`ai.response.chunk`**
```json
{
  "type": "ai.response.chunk",
  "version": 1,
  "topic": "ai:conversation:conv_44",
  "payload": { "message_id": "msg_9012", "delta": "This alert correlates repeated failed", "done": false },
  "ts": "2026-07-08T09:16:00.120Z"
}
```

**`simulation.status_changed`**
```json
{
  "type": "simulation.status_changed",
  "version": 1,
  "topic": "simulations:sim_9",
  "payload": { "simulation_id": "sim_9", "status": "paused", "speed": 1.0, "elapsed_seconds": 420 },
  "ts": "2026-07-08T09:20:00Z"
}
```

## 23. Event Flow Diagrams

### User Login

```mermaid
sequenceDiagram
    participant U as "User"
    participant API as "Auth API"
    participant DB as "PostgreSQL"

    U->>API: POST /auth/login
    API->>DB: Verify credentials
    alt MFA enabled
        API-->>U: 200 mfa_challenge_token
        U->>API: POST /auth/mfa/verify
        API->>DB: Validate TOTP
    end
    API-->>U: 200 access_token plus refresh cookie
    U->>API: POST /ws/ticket
    API-->>U: ticket
    U->>API: WS connect with ticket
```

### Incident Creation

```mermaid
sequenceDiagram
    participant U as "Incident Responder"
    participant API as "Incidents API"
    participant DB as "PostgreSQL"
    participant WS as "WebSocket Gateway"
    participant Other as "Other Subscribed Clients"

    U->>API: POST /incidents with Idempotency-Key
    API->>DB: Insert incident and link alerts
    API-->>U: 201 Created
    API->>WS: Publish incident.created
    WS-->>Other: incident.created event
```

### Alert Detection

```mermaid
sequenceDiagram
    participant Src as "Event Source"
    participant API as "Ingestion API"
    participant ML as "Detection Model"
    participant DB as "PostgreSQL"
    participant WS as "WebSocket Gateway"
    participant UI as "Analyst UI"

    Src->>API: Raw event
    API->>ML: Score event
    ML-->>API: risk_score
    API->>DB: Persist event
    alt Above alert threshold
        API->>DB: Create alert
        API->>WS: Publish alert.created
        WS-->>UI: alert.created event
    else Below threshold
        API->>WS: Publish detection.flagged
    end
```

### AI Investigation

```mermaid
sequenceDiagram
    participant U as "Analyst"
    participant API as "AI API"
    participant RAG as "Context Retrieval"
    participant LLM as "LLM Adapter"
    participant WS as "WebSocket Gateway"

    U->>API: POST /ai/conversations/id/messages
    API-->>U: 202 with ws_topic
    API->>RAG: Fetch incident, asset, IOC context
    RAG-->>API: Grounded context
    API->>LLM: Generate response
    loop Streaming
        LLM-->>API: Token chunk
        API->>WS: Publish ai.response.chunk
        WS-->>U: chunk event
    end
    API->>WS: Publish ai.response.complete
    WS-->>U: complete event with confidence and citations
```

### Telemetry Update

```mermaid
sequenceDiagram
    participant Agent as "Telemetry Agent"
    participant API as "Twin API"
    participant DB as "TimescaleDB"
    participant WS as "WebSocket Gateway"
    participant Twin as "Twin UI"

    Agent->>API: POST telemetry sample
    API->>DB: Insert sample
    API-->>Agent: 202 Accepted
    API->>API: Recompute status if needed
    alt Status changed
        API->>WS: Publish twin.object.status_changed
        WS-->>Twin: status_changed event
    else Raw sample only
        API->>WS: Publish twin.object.telemetry
        WS-->>Twin: telemetry event if subscribed
    end
```

### Simulation Replay

```mermaid
sequenceDiagram
    participant U as "SOC Engineer or Student"
    participant API as "Simulation API"
    participant Sim as "Simulation Engine"
    participant WS as "WebSocket Gateway"
    participant Twin as "Twin and Dashboard UI"

    U->>API: POST /simulations
    API->>Sim: Load scenario, start clock
    API-->>U: 201 with simulation id
    API->>WS: Publish simulation.started
    loop Playback
        Sim->>Sim: Generate synthetic event, is_synthetic true
        Sim->>WS: Publish domain event e.g. alert.created
        WS-->>Twin: event tagged synthetic
    end
    U->>API: DELETE /simulations/id
    API->>WS: Publish simulation.stopped
```

### Dashboard Refresh

```mermaid
sequenceDiagram
    participant Cache as "Redis stats cache"
    participant Worker as "Celery Beat"
    participant WS as "WebSocket Gateway"
    participant U as "Dashboard UI"

    Worker->>Cache: Recompute dashboard stats every 15s
    alt Values changed materially
        Worker->>WS: Publish dashboard.stats_invalidated
        WS-->>U: invalidation ping
        U->>U: Refetch GET /dashboard/stats/summary
    end
```

### Digital Twin Update

```mermaid
sequenceDiagram
    participant Eng as "SOC Engineer"
    participant API as "Twin API"
    participant DB as "PostgreSQL"
    participant WS as "WebSocket Gateway"
    participant Twin as "All Subscribed Twin UIs"

    Eng->>API: PATCH object placement
    API->>DB: Update parent room and position
    API-->>Eng: 200
    API->>WS: Publish twin.object.status_changed with placement delta
    WS-->>Twin: event, scene re-parents the object
```

---

## 24. Error Handling

**Standard error envelope** (RFC 7807 Problem Details, per SDD §21 — formalized here):

```json
{
  "type": "https://sentinel-x.dev/errors/validation-error",
  "title": "Validation Error",
  "status": 422,
  "detail": "One or more fields failed validation",
  "instance": "/api/v1/auth/login",
  "correlation_id": "corr_a1b2c3",
  "errors": [ { "field": "email", "message": "not a valid email address" } ]
}
```

Every error response uses this shape, no exceptions. `correlation_id` matches the structured log line (SDD §35), so a support ticket referencing it lets an engineer find the exact server-side trace without the client ever seeing internal detail.

| Category | Status | Detail Policy |
|---|---|---|
| Validation | `422` | Field-level `errors` array; safe to be specific — validation failures don't leak secrets |
| Authentication | `401` | Generic for login failures (§4, avoids user-enumeration); specific ("token expired") for session-lifecycle failures, since that distinction doesn't help an attacker |
| Authorization | `403` **or `404`** | **A resource that exists but is outside the caller's ABAC scope returns `404`, not `403`** — a `403` confirms the resource exists; a security product's own API must not become an oracle for "which buildings/incidents exist that I can't see" |
| Business rule violation | `400` or `409` | `400` for a rejected state transition (e.g., last-admin guard, §6); `409` for a conflicting concurrent operation (e.g., duplicate scan, §10) |
| Rate limit | `429` | `Retry-After` header always present (§25) |
| Server error | `500` | **Never** a stack trace, internal path, or query fragment in the response body — only `correlation_id`; full detail is server-side only (SDD §35) |

**Retry guidance for clients:** `GET`/`PUT`/`DELETE` are safe to retry with exponential backoff on `5xx` or network failure (idempotent by HTTP semantics). `POST` is safe to retry **only** when an `Idempotency-Key` was sent (§1) — without one, a client must not auto-retry a `POST`. `429` responses must be retried only after the `Retry-After` duration. A `401` on an otherwise-valid request should trigger one silent `POST /auth/refresh` attempt (§4) before surfacing anything to the user — an expired access token mid-session is not a user-facing error condition.

## 25. Rate Limiting

**Decision: token-bucket, not fixed-window, for the burst-allowance algorithm.** *Alternative considered:* fixed-window counters (simpler to implement). *Tradeoff:* fixed windows unfairly throttle legitimate bursts that happen to straddle a window boundary (e.g., a dashboard firing 8 parallel widget requests on page load). *Recommendation:* token-bucket (Redis-backed, SDD §37) — smoother tolerance for real usage patterns at negligible extra complexity.

| Tier | Limit | Rationale |
|---|---|---|
| Anonymous (`/auth/login`, `/auth/forgot-password`, etc.) | 5 req/min per IP | Brute-force resistance (§26); separate from the account-level lockout after 5 failed logins in 15 minutes (§4), which is per-account, not per-IP |
| Authenticated, general REST | 300 req/min per user | Generous enough for normal multi-widget dashboard use without users noticing a ceiling |
| Authenticated, expensive writes (scan trigger, bulk import, report generation) | 10 req/min per user | These enqueue real backend work (Celery jobs); the limit protects the job queue, not the API tier itself |
| AI endpoints | 20 req/min per user | Separate tier specifically because these calls have real per-request compute/token cost (a cloud LLM call is not "free" the way a DB read is) — cost containment, not just abuse prevention |
| WebSocket connections | 5 concurrent per user | Covers multiple browser tabs without allowing unbounded connection farming |
| WebSocket control frames (subscribe/unsubscribe) | 20 per 10s per connection | Prevents a buggy or malicious client from subscription-churn spamming the connection registry |

## 26. Security

Authentication, RBAC/ABAC, and encryption mechanics are fixed in SDD §18–19, §34 — this section covers what's specifically new at the API-contract layer.

- **CSRF:** the refresh token cookie is `SameSite=Strict`, which already blocks cross-site submission in modern browsers. Additionally — defense in depth — every state-changing endpoint requires the access token as an `Authorization: Bearer` header, which a cross-site form cannot attach; the cookie alone, without the Bearer token, cannot authorize any mutating call.
- **CORS:** a strict origin allow-list (the frontend's own deployed origin(s) only), `credentials: true` scoped to those specific origins — never a wildcard combined with credentials.
- **Replay protection:** the `Idempotency-Key` mechanism (§1) covers replay of the *same client request*; agent-authenticated telemetry ingestion (§8) separately rejects samples with a `recorded_at` too far in the future or implausibly old (§8's clock-skew/staleness guard), which is what prevents a captured telemetry payload from being usefully replayed later.
- **Input validation:** every request validated at the Pydantic boundary (SDD §13) before reaching business logic — restated here because it is the single control that OWASP API Top 10's injection-adjacent categories mostly reduce to.

### OWASP API Security Top 10 (2023) Mapping

| Category | SENTINEL-X Mitigation |
|---|---|
| API1: Broken Object Level Authorization | ABAC scoping enforced at the repository layer (SDD §19), not left to per-endpoint discipline |
| API2: Broken Authentication | §4, SDD §18 — short-lived JWT, rotating refresh tokens, MFA, reuse detection |
| API3: Broken Object Property Level Authorization | Response Pydantic schemas define exactly which fields are exposed per resource — handlers never return ORM models directly (§2) |
| API4: Unrestricted Resource Consumption | Rate limiting (this section), pagination limits (§27), async offload for expensive operations (§2) |
| API5: Broken Function Level Authorization | RBAC permission dependency at the router layer (§2, SDD §19) |
| API6: Unrestricted Access to Sensitive Business Flows | `Idempotency-Key` + per-tier rate limits on scan/report/bulk-import triggers |
| API7: Server-Side Request Forgery | Plugin callback URLs (§14) are validated against a deny-list of internal/private address ranges before being called, preventing a malicious plugin manifest from targeting internal infrastructure |
| API8: Security Misconfiguration | SDD §34 (network segmentation, least-privilege DB roles, secrets management) |
| API9: Improper Inventory Management | This document's versioning and deprecation policy (§3) **is** the inventory control |
| API10: Unsafe Consumption of APIs | External threat-intel feeds and CVE data (FR-TI-1) are validated/sanitized as untrusted input before entering internal processing — the same principle SDD §14.3 applies to AI-ingested log data |

## 27. Performance

| Concern | Approach |
|---|---|
| Caching | Redis for hot reads (dashboard stats §12, CVE lookups, asset inventory) with explicit invalidation on writes (SDD §37); `ETag`/`Cache-Control` headers on genuinely slow-changing reference data (CVE detail, MITRE technique data) so browsers/CDN can skip the round-trip entirely |
| Compression | gzip/brotli at the NGINX edge for responses over ~1KB |
| Pagination | Cursor-based everywhere a list is unbounded (SDD §21); default page size 25, max 100; every paginated response includes `next_cursor` and `has_more` |
| Streaming | AI responses stream over WebSocket (§11, §21–23) rather than a blocking HTTP call; large report downloads (§13) stream via a chunked response rather than buffering the full file server-side |
| Async endpoints | Fully async FastAPI handlers throughout (SDD §13) so one slow downstream call never blocks the worker from serving other requests |
| Large responses | Payloads that could exceed ~1MB (e.g., a full campus hierarchy) support the `depth` truncation param (§7); bulk exports (§19 audit export, asset CSV export) are always async jobs, never a synchronous large body |
| Batch requests | **No general-purpose batch/multiplexing endpoint in V1, deliberately** — HTTP/2 (terminated at NGINX) already multiplexes many small concurrent requests over one connection cheaply enough that a bespoke batch endpoint would add contract complexity for a problem the transport layer already solves at V1 scale; revisit only if a high-fan-out client (a future mobile app, SDD §8) demonstrates real need |

---

## 28. OpenAPI Standards

- **Naming:** resource paths are always plural (`/incidents`, not `/incident`); `operationId`s are overridden from FastAPI's verbose default (`create_incident_api_v1_incidents_post`) to short, SDK-friendly names (`createIncident`, `listIncidents`) — the generated TypeScript client (SDD §21) reads far better when method names don't leak the full path/method into their signature.
- **Tags:** one tag per domain, matching §4–19 exactly (Auth, Authorization, User, Organization, Digital Twin, Asset Management, Security Operations, AI, Dashboard, Reporting, Plugin, Simulation, Future Hardware, Search, Notification, Audit) — this is what groups the generated Swagger UI and SDK namespaces, and it is a direct, deliberate 1:1 mirror of this document's own structure.
- **Documentation:** every route requires a one-line `summary` and a 2–3 sentence `description` in the FastAPI decorator — this is what makes the *generated* OpenAPI schema, not this document, the actual living reference once implementation starts (§1).
- **Schema organization:** Pydantic schemas are named `{Resource}Create`, `{Resource}Update`, `{Resource}Read` — request and response schemas are **never** shared, even when currently identical, since they drift independently over a resource's lifetime and sharing creates an accidental coupling that shows up as a breaking change later.
- **Response standards:** every list endpoint returns `{ "items": [...], "next_cursor", "has_more" }` — **never** a bare top-level array, even before pagination is strictly needed, so adding pagination later is additive, not breaking (§3). Every single-resource `GET` returns the resource directly at the top level, with no `data` wrapper — list and single-item responses deliberately follow different conventions, stated explicitly here so it reads as a design choice, not an inconsistency.

## 29. Future GraphQL Considerations

**Where GraphQL would genuinely help:** panels like the Twin Object Inspector (§8's `GET /twin/objects/{id}`) or the Investigation Workspace are hand-built "everything this screen needs" REST aggregate endpoints — a pattern that works well for a handful of screens but doesn't scale gracefully as more panels each want their own bespoke shape. GraphQL's field-selection model would let each panel request exactly its own shape against one general schema instead of the backend team hand-rolling a new aggregate REST endpoint per screen.

**Tradeoffs weighed against that benefit:**

| Concern | Impact |
|---|---|
| Frontend caching | TanStack Query's cache-by-REST-URL model (SDD §24) doesn't translate directly; a normalized cache (Apollo/urql) would need introducing — a real frontend migration, not just a backend addition |
| N+1 query risk | Resolver-level aggregation needs dataloader-style batching to avoid it, which reintroduces backend complexity that mirrors rather than eliminates the work the bespoke REST endpoints already do |
| HTTP-layer caching/rate limiting | Far harder against one `/graphql` POST endpoint than against distinct, cacheable REST resource URLs (§25, §27) |
| Versioning discipline | GraphQL schemas evolve by deprecating fields rather than versioning URLs (§3) — not worse, but a different discipline the team would need to adopt cleanly |
| Team fit | Current fluency is FastAPI + OpenAPI + Pydantic; GraphQL adds a genuinely new tooling surface |

**Recommendation: not for V1 or V2.** The current single-web-client scale doesn't have enough distinct data-shape consumers to justify the migration cost. Revisit specifically when the mobile companion app (SDD §8, V3.0) exists as a second client with genuinely different shape needs than the web client — and even then, the more likely shape of that change is a narrow GraphQL gateway layered in front of the existing REST services for that specific consumer, not a wholesale replacement of this specification.

## 30. Implementation Guidelines

This section prepares the specification for FastAPI implementation without generating code, routers, or controllers — per the brief, that boundary is intentional.

- **Router organization:** one FastAPI `APIRouter` per domain (§4–19), each in its own module, included into the main app under the `/api/v1` prefix with its tag (§28) — a direct mirror of SDD §13's backend module map, so "which router owns this endpoint" is never ambiguous.
- **Contract-first workflow:** for any new endpoint, the Pydantic request/response schemas and the route's `summary`/`description`/`tags` are written and reviewed — as a diff against the generated OpenAPI schema, checked by Schemathesis in CI (SDD §42) — **before** the handler body is implemented. The schema is the artifact under review; the implementation satisfies it, not the other way around.
- **Traceability, both directions:** every endpoint in §20 traces to exactly one router function once implemented, and — the reverse should also hold — no router function should exist without a corresponding row in this document. A CI check comparing the live OpenAPI schema's path list against this document's §20 table is a natural, low-effort addition to SDD §41's pipeline, and catches "someone added an endpoint nobody designed" as a build failure rather than a code-review miss.
- **Onboarding:** this document, not source code, is what tells a new backend engineer what an endpoint is *for*. SDD §43's onboarding documentation should link directly here rather than duplicating any of it.

---

*End of API & WebSocket Design Specification — SENTINEL-X v1.0 (Draft for Engineering Review). Companion to the SENTINEL-X SDD v1.0.*
