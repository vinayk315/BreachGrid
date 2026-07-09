# SENTINEL-X — Phase 4: API & WebSocket Specification
Version 1.0 · Operationalizes SDD §18–23 into an implementable, exhaustive contract. Builds on `SENTINEL-X-SDD.md` (authoritative architecture) and `SENTINEL-X_UIUX_Design_Bible.md` (authoritative UX). No architectural decisions are re-opened here except where flagged in §0.

---

## 0. Reconciliation Notes (read first)

Three documents now use the name "SDD" across this project's history. To avoid building on a stale contract, here's the resolution, applied consistently below:

| # | What differs | Where | Resolution for this spec |
|---|---|---|---|
| 1 | **Alert↔Incident cardinality.** The authoritative SDD's ER diagram (§17) models `ALERT }o--o{ INCIDENT` (many-to-many, deliberately — an incident can later absorb alerts first triaged separately). The earlier DDD (this session, not re-uploaded) modeled it 1:N. | SDD §17 vs. DDD §16 | **Adopting M:N** (the authoritative, uploaded decision). This is a real shape change, not cosmetic — §7.4 below adds explicit attach/detach endpoints instead of a single mutable `incident_id` field on `alerts`. **Action needed outside this document:** the DDD's §16 "why 1:N" section and its `alerts.incident_id` FK should be patched to a join table (`incident_alerts`) — flagging for a follow-up, not doing it silently here since it wasn't part of this turn's ask. |
| 2 | **AI data shape.** The authoritative SDD's schema (§16.2) is conversation-shaped: `ai_conversations`, `ai_messages`, `ai_reports`. The earlier DDD used a flat request/response audit-log shape (`ai_requests`, `ai_responses`). The UI/UX Bible's AI Analyst Interface (§12) also describes a message thread with regenerate — consistent with the SDD, not the DDD. | SDD §16.2 vs. DDD §6.6 | **Adopting the conversation model.** §7.9 below is conversation/message-endpoint-shaped. Same follow-up note as above applies to the DDD's AI schema section. |
| 3 | **TimescaleDB timing.** Authoritative SDD (§16.1) adopts TimescaleDB for V1 outright, justified against NFR-SCALE-3 (5M events/day). The DDD treated native Postgres partitioning as the V1 default with TimescaleDB as a later-trigger upgrade. | SDD §16.1 vs. DDD §7 | **No effect on this document.** Hypertables vs. partitioned tables are transparent to the API contract — cursor pagination and time-range query params are identical either way. Noted for the DDD follow-up patch, not acted on here. |

Everything else in the three uploaded documents is consistent with each other and with this spec. `phase_1.md` is superseded by `SENTINEL-X-SDD.md` wherever they differ; where they don't differ, either citation is valid and this document cites the newer one.

## 1. Purpose & Scope
This document is the "full OpenAPI-adjacent" follow-up the SDD explicitly defers (§21: *"this table is representative, not exhaustive"*). It specifies every REST resource and WebSocket contract needed to build the SOC + Digital Twin modules in **SDD §7 Version 1 MVP Scope** — it does not speculate ahead of that scope (no Plugin/Simulation-engine endpoint catalog; those remain roadmap items per SDD §8 and UI Bible §50, mentioned only as reserved extension points in §14 below). A backend team should be able to generate the actual FastAPI routers from this document without further design decisions; the generated OpenAPI schema (SDD §21) remains the executable source of truth once code exists — this document is what that schema is generated *from*.

## 2. API Conventions
| Convention | Rule |
|---|---|
| Base path | `/api/v1/...` (SDD §21) |
| Resource naming | Plural nouns, resource-oriented, nesting only one level deep for readability (`/incidents/{id}/notes`, not `/orgs/{id}/incidents/{id}/notes`) |
| Pagination | Cursor-based on every list endpoint (`?cursor=&limit=`, default `limit=50`, max `200`); response envelope: `{ "data": [...], "next_cursor": "..." \| null }` |
| Filtering | Query params per resource (documented per table below); multi-value filters use repeated params (`?severity=high&severity=critical`) |
| Sorting | `?sort=field` / `?sort=-field` (`-` = descending); default sort documented per endpoint |
| Errors | RFC 7807 Problem Details on every non-2xx response (§11) |
| Rate limiting | `X-RateLimit-Limit` / `X-RateLimit-Remaining` / `X-RateLimit-Reset` headers on every response (§12) |
| Idempotency | `Idempotency-Key` header honored on POSTs that trigger side effects (scans, reports, exports) — see §13 |
| Concurrency | `ETag` / `If-Match` on collaboratively-edited resources (incidents, IOCs) — see §13 |
| Resource-not-in-scope | Returns **404**, not 403 (§5) — a security product must not let a 403 confirm a resource exists outside the caller's ABAC scope |
| Content type | `application/json` throughout; file endpoints (evidence, report export) use `multipart/form-data` for upload, signed-URL redirect or streamed download for retrieval |

## 3. Authentication & Session Endpoints
Operationalizes SDD §18 (short-lived JWT + rotating refresh cookie, optional OIDC federation, TOTP MFA for privileged roles).

| Method | Path | Purpose | Notes |
|---|---|---|---|
| POST | `/auth/login` | Authenticate with email+password | Returns `{access_token, user}` + sets `refresh_token` (httpOnly, `Secure`, `SameSite=Strict`) cookie. If the role requires MFA (SDD §20: Security Manager, Super Admin), returns `{mfa_required: true, mfa_challenge_token}` instead — no access token issued until §3's next call. |
| POST | `/auth/mfa/verify` | Complete TOTP challenge | Body `{mfa_challenge_token, code}` → `{access_token, user}` + refresh cookie, same shape as a completed login. |
| POST | `/auth/oidc/{provider}/callback` | Complete external SSO login | Provider-agnostic per SDD §18; same response shape as `/login`. |
| POST | `/auth/refresh` | Rotate refresh token | No body — reads the httpOnly cookie. Returns new `access_token`, rotates the cookie. Old refresh token is invalidated (SDD §18 rotation). |
| POST | `/auth/logout` | End session | Revokes current refresh token, clears cookie. |
| GET | `/auth/me` | Bootstrap call | Returns current user, resolved roles, resolved permission set, and ABAC scope (assigned building/asset-group IDs) — the frontend's single source of truth for what UI to render (UI Bible §6 nav, §20 permission gating). |
| GET | `/auth/sessions` | List active sessions/devices | Per SDD §18 "session/device management." |
| DELETE | `/auth/sessions/{session_id}` | Revoke a session | Self, or Super Admin revoking another user's session. |
| POST | `/auth/ws-ticket` | Issue a WebSocket ticket | Single-use, 30s TTL (SDD §22 exactly). Body: none. Response: `{ticket, expires_at}`. Required before every WS connection attempt — see §9.1. |
| POST | `/auth/password/change` | Authenticated password change | Body `{current_password, new_password}`. |
| POST | `/auth/password/forgot`, `/auth/password/reset` | Standard reset-via-email flow | *Not explicitly specified in the SDD; a standard, necessary complement to §18's model, added here as a low-risk default rather than a design decision.* |

Brute-force protection (rate limiting + exponential lockout, SDD §18/§37) applies specifically to `/auth/login` and `/auth/mfa/verify` — see §12 for the concrete numbers.

## 4. Authorization Model Applied to Endpoints
Per SDD §19: **RBAC gates actions** (checked at the router layer via a dependency-injected permission check), **ABAC scopes data visibility** (enforced at the repository layer, so it can't be bypassed by a service-layer bug). Every endpoint below is annotated with its minimum role; unless marked **"org-wide,"** every list/detail endpoint additionally filters to the caller's assigned buildings/asset-groups automatically — this is not optional per-endpoint behavior, it's structural, so it isn't repeated in every row.

Role shorthand used in §7's tables (full definitions: SDD §20):
`Analyst` · `SOCEng` · `IR` (Incident Responder) · `SecMgr` · `NetEng` · `ITAdmin` · `RedTeam` · `BlueTeam` · `Student` · `SuperAdmin` · `Any` (any authenticated role) · `System` (service-to-service / ingestion credential, §8)

## 5. Resource & Module Map
| Module (SDD §5 / UI Bible) | Base path | Section |
|---|---|---|
| Identity, Users, Roles | `/auth`, `/users`, `/roles`, `/permissions` | §3, §7.1 |
| Digital Twin | `/twin/*` | §7.2 |
| Asset Inventory | `/assets` | §7.3 |
| Security Events, Alerts, Incidents | `/events`, `/alerts`, `/incidents` | §7.4 |
| Threat Intelligence (IOC/CVE/Feeds) | `/iocs`, `/cves`, `/threat-intel` | §7.5 |
| Vulnerability Management | `/vulnerabilities` | §7.6 |
| MITRE ATT&CK | `/mitre` | §7.7 |
| Threat Hunting | `/hunts` | §7.8 |
| AI Analyst | `/ai` | §7.9 |
| Reports | `/reports` | §7.10 |
| Audit Log | `/audit-log` | §7.11 |
| Notifications | `/notifications` | §7.12 |
| Settings & Integrations | `/settings` | §7.13 |
| Global Search | `/search` | §7.14 |
| System | `/health`, `/metrics` | §7.15 |

## 6. Ingestion Endpoints & Agent Authentication
Two endpoints in this spec are not analyst-facing: `POST /events` (security event ingestion) and `POST /twin/telemetry` (sensor/agent telemetry ingestion). Both authenticate via a distinct **agent API key** (per-integration, scoped to `event:write` or `telemetry:write` only — never a user JWT), consistent with SDD §34.7's threat model row *"Tampering: telemetry/event data forged by a compromised agent → agent authentication, server-side re-validation."* These are documented alongside their resource groups in §7.2/§7.4 rather than a separate section, but the distinct auth mechanism is called out once here so it isn't missed.

## 7. REST Endpoint Catalog

### 7.1 Identity, Users, Roles (`/users`, `/roles`, `/permissions`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/users` | List users | ITAdmin+ | org-wide |
| POST | `/users` | Invite user | ITAdmin+ | Creates in `invited` status; triggers invite email |
| GET | `/users/{id}` | User detail | ITAdmin+ | |
| PATCH | `/users/{id}` | Update user (name, status) | ITAdmin+ | ITAdmin cannot elevate to SecMgr/SuperAdmin (SDD §20) |
| DELETE | `/users/{id}` | Deactivate (soft delete) | ITAdmin+ | |
| PATCH | `/users/{id}/roles` | Assign/revoke roles | SuperAdmin | Role management is Super Admin-only per SDD §20 |
| PATCH | `/users/{id}/scope` | Assign ABAC building/asset-group scope | SuperAdmin | |
| GET | `/roles` | List roles + permission sets | ITAdmin+ | Backs UI Bible §20 permission matrix |
| POST | `/roles` | Create custom role | SuperAdmin | |
| PATCH | `/roles/{id}` | Edit permission set | SuperAdmin | |
| DELETE | `/roles/{id}` | Delete role | SuperAdmin | Blocked if any user assigned |
| GET | `/permissions` | List all permission keys | ITAdmin+ | Static-ish reference list for the matrix UI |

### 7.2 Digital Twin (`/twin/*`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/twin/buildings` | List buildings | Any | |
| POST | `/twin/buildings` | Create building | ITAdmin+ | |
| GET / PATCH / DELETE | `/twin/buildings/{id}` | Detail / edit / remove | Any / ITAdmin+ / ITAdmin+ | |
| GET | `/twin/buildings/{id}/floors` | List floors | Any | |
| POST | `/twin/floors/{id}/rooms` | Create room | ITAdmin+ | |
| GET | `/twin/rooms/{id}/objects` | List objects in a room | Any | |
| POST | `/twin/rooms/{id}/objects` | Place an object | SOCEng+ | |
| GET | `/twin/objects/{id}` | Object detail incl. status/health summary | Any | Given in SDD §21 catalog |
| PATCH | `/twin/objects/{id}` | Edit metadata | SOCEng+ | |
| PATCH | `/twin/objects/{id}/placement` | Move/re-parent | SOCEng+ | Given in SDD §21 catalog verbatim |
| DELETE | `/twin/objects/{id}` | Remove | ITAdmin+ | Soft delete (SDD §16.3) |
| GET | `/twin/objects/{id}/telemetry` | Time-ranged telemetry | Any | `?from=&to=&metric=`; served from the `object_telemetry` hypertable (SDD §16.2) |
| POST | `/twin/telemetry` | Ingest a telemetry sample | System | Agent-auth (§6). Body: `{object_id, metric, value, unit, recorded_at}`. Triggers `twin.object.status` WS push if status changed (§10.2). |
| GET | `/twin/heatmap` | Aggregate risk-overlay data | Any | `?building_id=&floor_id=`; backs UI Bible §10/§46 risk overlay |
| GET | `/twin/search` | Search within the twin | Any | `?q=`; backs UI Bible §10 search-within-twin |

### 7.3 Asset Inventory (`/assets`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/assets` | List/search inventory | Any | Filters: `type, criticality, status, building_id`; sort: `risk_score, name, last_seen_at` |
| POST | `/assets` | Create asset | ITAdmin+ | |
| GET / PATCH / DELETE | `/assets/{id}` | Detail / edit / remove | Any / ITAdmin+ / ITAdmin+ | |
| GET | `/assets/{id}/risk` | Composite risk score breakdown | Any | Given in SDD §21 catalog |
| GET | `/assets/{id}/vulnerabilities` | Vulnerabilities affecting this asset | Any | |
| GET | `/assets/{id}/events` | Recent events for this asset | Any | Cursor-paginated |
| GET / POST | `/assets/{id}/dependencies` | List / declare a dependency | Any / ITAdmin+ | Backs Network Viz edges (UI Bible §11) |
| POST | `/assets/import` | Bulk CSV import | ITAdmin+ | Async — returns `202` + job id; FR-ASSET-3 |
| GET | `/assets/export` | CSV export | Any | Respects caller's ABAC scope |

### 7.4 Security Events, Alerts, Incidents
**Alert↔Incident is many-to-many per §0 resolution #1** — an alert is not "owned" by a single incident field; it's attached/detached via a join resource.

| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/events` | Query security events | Any | Cursor-paginated; filters: `asset_id, severity, source, from, to` |
| GET | `/events/{id}` | Event detail | Any | |
| POST | `/events` | Ingest a raw event | System | Agent-auth (§6). Triggers the detection pipeline (SDD §23.1) — may synchronously create an `alert` and push `alert.created` (§10.1). |
| GET | `/alerts` | List alerts | Any | Filters: `status, severity, building_id, assigned_to`; default sort `-created_at` |
| GET | `/alerts/{id}` | Alert detail | Any | Includes `incident_ids: []` (reflecting M:N) |
| PATCH | `/alerts/{id}` | Status transition | Analyst+ | Body `{status}` — `open→acknowledged→investigating→resolved\|false_positive` (UI Bible §16 lifecycle) |
| POST | `/alerts/{id}/assign` | Assign to a user | Analyst+ | |
| GET / POST | `/incidents` | List / create incidents | Any / IR+ | POST body may include `alert_ids: []` to seed from existing alerts |
| GET | `/incidents/{id}` | Incident detail | Any | `ETag` present — see §13 |
| PATCH | `/incidents/{id}` | Update status/owner/severity | IR+ | Requires `If-Match` (§13); status lifecycle per SDD-consistent UI Bible §16 |
| POST | `/incidents/{id}/alerts` | Attach an alert | IR+ | Body `{alert_id}`. Idempotent — attaching twice is a no-op, not an error |
| DELETE | `/incidents/{id}/alerts/{alert_id}` | Detach an alert | IR+ | Correction path for mis-correlation |
| POST | `/incidents/{id}/notes` | Add investigation note | IR+ | Given in SDD §21 catalog verbatim; writes to `incident_notes` (SDD §16.2) |
| GET | `/incidents/{id}/timeline` | Unified chronological feed | Any | Merges linked events, alert transitions, notes, AI summaries, status changes into one ordered feed — backs UI Bible §18 |
| GET | `/incidents/{id}/mitre` | Mapped techniques | Any | Given in SDD §21 catalog verbatim |
| POST | `/incidents/{id}/mitre` | Add a technique mapping | IR+ | Typically accepting an AI-suggested mapping (§7.9) |
| GET | `/incidents/{id}/evidence` | List evidence items | Any | *Not enumerated in the SDD's §16.2 schema list, but required by UI Bible §13's "evidence timeline" component — added here to satisfy that UI requirement. Files are stored as pointer + object-storage path, never as a DB blob, consistent with the DDD's earlier flagged object-storage gap.* |
| POST | `/incidents/{id}/evidence` | Upload/link evidence | IR+ | `multipart/form-data` |

### 7.5 Threat Intelligence (`/iocs`, `/cves`, `/threat-intel`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET / POST | `/iocs` | List / create IOCs | Any / BlueTeam+ | Given in SDD §21 catalog |
| GET / PATCH / DELETE | `/iocs/{id}` | Detail / edit / remove | Any / BlueTeam+ / BlueTeam+ | `ETag`/`If-Match` (§13) — IOC records are collaboratively edited |
| GET | `/iocs/{id}/matches` | Matched internal events | Any | Backs UI Bible §17 IOC detail drawer |
| GET | `/cves` | Search local CVE mirror | Any | `?q=&min_cvss=` |
| GET | `/cves/{cve_id}` | CVE detail | Any | Given in SDD §21 catalog verbatim |
| GET | `/threat-intel/feeds` | List configured feeds | SOCEng+ | |
| POST | `/threat-intel/feeds` | Add a feed | SOCEng+ | STIX/TAXII per FR-TI-1 |
| POST | `/threat-intel/feeds/{id}/sync` | Manual sync trigger | SOCEng+ | `202`, async Celery job |

### 7.6 Vulnerability Management (`/vulnerabilities`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| POST | `/vulnerabilities/scans` | Trigger a scan | SOCEng+ | Given in SDD §21 catalog verbatim; `202` + job id; honors `Idempotency-Key` (§13) |
| GET | `/vulnerabilities/scans/{id}` | Scan status/results | Any | Given in SDD §21 catalog verbatim |
| GET | `/vulnerabilities/scans` | Scan history | Any | |
| GET | `/vulnerabilities` | List findings | Any | Filters: `asset_id, status, severity`; backs UI Bible §16 |
| PATCH | `/vulnerabilities/{id}` | Status transition / assign owner | ITAdmin+ | `open→remediating→resolved\|accepted_risk` |

### 7.7 MITRE ATT&CK (`/mitre`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/mitre/techniques` | Navigator-style matrix data | Any | |
| GET | `/mitre/techniques/{technique_id}` | Technique detail | Any | |
| GET | `/mitre/coverage` | Aggregate detection coverage | Any | Backs Dashboard heatmap (UI Bible §9) |

### 7.8 Threat Hunting (`/hunts`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| POST | `/hunts/query` | Execute an ad hoc query | BlueTeam+ | Body `{query}` — NL or structured; NL queries route through the AI Analyst's search path (§7.9) before executing as a structured `/events`-equivalent query, per FR-AI-3 |
| GET / POST | `/hunts/saved` | List / save a query | Any / BlueTeam+ | |
| DELETE | `/hunts/saved/{id}` | Remove | Owner or SuperAdmin | |
| POST | `/hunts/saved/{id}/pin` | Pin to Dashboard | Any (own queries) | UI Bible §4 Threat Hunting flow |

### 7.9 AI Analyst (`/ai`) — conversation-shaped per §0 resolution #2
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| POST | `/ai/conversations` | Start a conversation | Any | Body `{context_type: incident\|alert\|asset\|none, context_id?, intent: explain\|summarize\|root_cause\|nl_search\|free}`. RAG-grounds against the referenced entity (SDD §14.2). Returns the conversation + first assistant message; streams via WS if the client subscribed first (§9, `ai:{conversation_id}`) |
| GET | `/ai/conversations` | List past conversations | Any | Filter `?context_id=` to get an incident's AI history |
| GET | `/ai/conversations/{id}` | Full thread | Any | |
| POST | `/ai/conversations/{id}/messages` | Continue the thread | Any | Body `{content}`; supports "regenerate" via `{regenerate_of: message_id}` (UI Bible §12) |
| POST | `/ai/conversations/{id}/messages/{message_id}/feedback` | Thumbs up/down | Any | UI Bible §12 |
| POST | `/ai/explain` | Convenience wrapper | Any | Given in SDD §21 catalog verbatim; body `{alert_id}` or `{incident_id}` — internally creates a conversation (`intent=explain`) and returns its first message. Exists for simple call sites that don't need the full thread. |
| POST | `/ai/search` | Convenience wrapper | Any | Given in SDD §21 catalog verbatim; same pattern, `intent=nl_search` |

Every response — via either the conversation endpoints or the convenience wrappers — carries `source_citations: [{entity_type, entity_id}]` and `confidence`, per SDD §14.3's "always labeled, always cites evidence" mandate. The AI Analyst has no endpoints that mutate SOC state; `/incidents/{id}/mitre` (§7.4) is a human-driven POST that may be *informed by* an AI suggestion but is never called by the AI subsystem itself (SDD §34.6).

### 7.10 Reports (`/reports`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET / POST | `/reports` | List / create | Any / SecMgr+ | |
| GET / PATCH / DELETE | `/reports/{id}` | Detail / edit / remove | Any / SecMgr+ / SecMgr+ | |
| GET / POST | `/reports/{id}/sections` | List / add a section | Any / SecMgr+ | `section_type: text\|chart\|table\|ai_generated` (UI Bible §19 builder) |
| PATCH | `/reports/{id}/sections/reorder` | Reorder | SecMgr+ | Body `{ordered_ids: []}` |
| POST | `/reports/{id}/sections/{section_id}/draft` | AI-draft this section | SecMgr+ | Delegates to `/ai/conversations` internally (`intent=free`, context=report), returns drafted content for review — never auto-finalized |
| POST | `/reports/executive` | One-shot executive report | SecMgr+ | Given in SDD §21 catalog verbatim; body `{date_range}` or `{incident_ids}`; `202`, async Celery (FR-AI-4) |
| POST | `/reports/{id}/export` | Export PDF/DOCX | SecMgr+ | `202` + job id; honors `Idempotency-Key` |
| GET | `/reports/{id}/exports/{export_id}` | Export status/download | Any | Returns a short-lived signed download URL, not the file inline |

### 7.11 Audit Log (`/audit-log`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/audit-log` | Query the audit log | SecMgr+ | Given in SDD §21 catalog verbatim. Cursor-paginated, filters `actor_id, action, entity_type, from, to`. Read-only by construction — the hash-chained, append-only log (SDD §34/§35) has no write endpoint; entries are produced internally by every other mutating endpoint. |

### 7.12 Notifications (`/notifications`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/notifications` | List (drawer feed) | Any | Own notifications only, always — never ABAC-scoped by building, scoped by `user_id` implicitly |
| PATCH | `/notifications/{id}` | Mark read | Any | |
| POST | `/notifications/mark-all-read` | Bulk mark read | Any | |
| GET / PATCH | `/notifications/preferences` | Channel/event-type preferences | Any | UI Bible §22, §25 |

### 7.13 Settings & Integrations (`/settings`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET / PATCH | `/settings/organization` | Notification channels, detection thresholds | SuperAdmin | FR-SET-1 |
| GET / POST | `/settings/integrations` | Manage external integrations | SuperAdmin | |

### 7.14 Global Search (`/search`)
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/search` | Scoped-aware global search | Any | `?q=`; server-side intent detection (IP/hash → IOC, `CVE-` prefix → CVE, else fuzzy cross-module) per UI Bible §23; results grouped by module, each group independently ABAC-filtered |

### 7.15 System
| Method | Path | Purpose | Role | Notes |
|---|---|---|---|---|
| GET | `/health` | Liveness/readiness | None (unauthenticated) | SDD §36 synthetic uptime check target |
| GET | `/metrics` | Prometheus scrape | Network-restricted, not user-auth | Not reachable from `edge-net` per SDD §40 segmentation — internal-network only |

## 8. WebSocket Specification

### 8.1 Connection Lifecycle
```mermaid
sequenceDiagram
    participant UI as Analyst UI
    participant REST as REST API
    participant WSG as WebSocket Gateway
    participant Redis as Redis Pub/Sub

    UI->>REST: POST /auth/ws-ticket
    REST-->>UI: {ticket, expires_at}  (30s TTL, single-use)
    UI->>WSG: WS connect ?ticket=...
    WSG->>WSG: Validate ticket, register connection
    WSG-->>UI: {type:"system.connected", topics_available:[...]}
    UI->>WSG: {type:"subscribe", topics:["alerts:building-3","incidents:inc_123"]}
    WSG->>WSG: Check each topic against caller RBAC/ABAC
    WSG-->>UI: {type:"system.subscribed", topics:[...]} or {type:"system.error", topic, reason}
    loop every 30s
        UI->>WSG: ping (protocol-level)
        WSG-->>UI: pong
    end
    Note over UI,WSG: On drop: reconnect with backoff 1s,2s,4s,8s,16s,30s(capped)+jitter,<br/>re-request a fresh ticket, re-subscribe to prior topic set
    Redis-->>WSG: publish (from any API instance)
    WSG-->>UI: matching messages only
```
Ticket-then-connect (not "connect with JWT directly") exists so the long-lived access token never needs to be embedded in a URL/query string, where it could leak into proxy/access logs — the ticket is single-use and expires in 30s, so a logged ticket is worthless shortly after (SDD §22, operationalized here with concrete numbers).

### 8.2 Message Envelope
Exact shape per SDD §22:
```json
{
  "type": "alert.created",
  "version": 1,
  "topic": "alerts:building-3",
  "payload": { "...": "..." },
  "ts": "2026-07-08T10:15:00Z"
}
```
`version` is the envelope schema version (currently `1`), independent of `/api/v1` — allows the message envelope itself to evolve without a full API version bump.

### 8.3 Client → Server Message Types
| Type | Purpose |
|---|---|
| `subscribe` | `{type:"subscribe", topics:[...]}` — server validates each topic against RBAC/ABAC individually; partial success is allowed (some topics accepted, others rejected with `system.error`) |
| `unsubscribe` | Same shape, removes topics |

No other client→server application messages exist — AI conversation input goes through REST (`POST /ai/conversations/{id}/messages`, §7.9); the WS channel only *streams the response*. This keeps the WS protocol read-mostly and the REST API the single place mutations are authorized and audited.

### 8.4 Topic Catalog
| Topic | Scope rule | Populated by |
|---|---|---|
| `alerts:{building_id}` | Caller must have ABAC access to that building | §7.4 ingestion/status changes |
| `alerts:*` | SecMgr/SuperAdmin, or Analyst with org-wide scope only | same |
| `incidents:{incident_id}` | Caller must have ABAC access to the incident's building(s) | §7.4 mutations |
| `incidents:*` | Same org-wide restriction as `alerts:*` | Dashboard feed |
| `twin:{building_id}` | ABAC building access | §7.2 telemetry ingestion |
| `ai:{conversation_id}` | Caller must own the conversation | §7.9 streaming |
| `scans:{scan_id}` | Caller must have `SOCEng+` or be the scan's initiator | §7.6 |
| `notifications:{user_id}` | Always the caller's own ID — **auto-subscribed on connect**, no explicit `subscribe` message needed | §7.12 |

### 8.5 Server → Client Message Types
| Type | Topic | Payload highlights |
|---|---|---|
| `system.connected` / `system.subscribed` / `system.error` | n/a | Protocol-level acks; `system.error` includes `{topic, reason}` so a rejected subscription is diagnosable, not silent (consistent with UI Bible §2's "no dead ends") |
| `alert.created` / `alert.status_changed` | `alerts:{building_id}` | Full alert summary matching `GET /alerts/{id}` shape |
| `incident.created` / `incident.updated` | `incidents:*`, `incidents:{id}` | |
| `incident.alert_attached` / `incident.alert_detached` | `incidents:{id}` | `{alert_id}` |
| `incident.note_added` | `incidents:{id}` | |
| `twin.object.status` | `twin:{building_id}` | `{object_id, status, health, risk_score}` — minimal delta, per SDD §15.3's "update exactly one keyed mesh" design |
| `ai.message.delta` | `ai:{conversation_id}` | Streaming token chunk |
| `ai.message.complete` | `ai:{conversation_id}` | Final message incl. `source_citations`, `confidence` |
| `scan.started` / `scan.progress` / `scan.completed` | `scans:{scan_id}` | `{percent}` on progress |
| `notification.created` | `notifications:{user_id}` | Matches `GET /notifications` item shape |

## 9. Event Flow Diagrams (concretized from SDD §23)

**Alert → Investigation → AI Explanation (ties §7.4 + §7.9 + §8 together):**
```mermaid
sequenceDiagram
    participant Agent as Detection Source
    participant API as REST: POST /events
    participant WSG as WS Gateway
    participant UI as Analyst UI

    Agent->>API: POST /events (System auth)
    API->>API: Normalize, score (ONNX)
    API->>API: Above threshold -> create Alert
    API->>WSG: publish alert.created on alerts:{building_id}
    WSG-->>UI: push (if subscribed)
    UI->>API: GET /alerts/{id}
    UI->>API: POST /ai/conversations {context_type:alert, context_id, intent:explain}
    API-->>UI: conversation + first message (also streams via ai:{conversation_id} if pre-subscribed)
    UI->>API: POST /incidents {alert_ids:[id]}   // analyst promotes to incident
    API->>WSG: publish incident.created on incidents:*
```

**Vulnerability Scan (ties §7.6 + §8 together):**
```mermaid
sequenceDiagram
    participant UI as Analyst UI
    participant API as REST
    participant Worker as Celery Worker
    participant WSG as WS Gateway

    UI->>API: POST /vulnerabilities/scans (Idempotency-Key)
    API-->>UI: 202 {scan_id}
    API->>Worker: enqueue
    Worker->>WSG: publish scan.started on scans:{scan_id}
    Worker->>Worker: run scan, match CVEs, recompute risk
    Worker->>WSG: publish scan.completed
    WSG-->>UI: push
    UI->>API: GET /vulnerabilities/scans/{id}
```

## 10. Error Handling
RFC 7807 on every error response. Common `type` values used across the API (all under `https://sentinel-x/errors/...`):
| `type` suffix | HTTP status | Meaning |
|---|---|---|
| `validation-error` | 422 | Pydantic schema validation failure; `detail` includes per-field errors |
| `not-found` | 404 | Resource doesn't exist **or** is outside caller's ABAC scope (§2 — deliberately indistinguishable) |
| `permission-denied` | 403 | Resource exists and is in scope, but the action itself isn't permitted (RBAC) |
| `conflict` | 409 | `If-Match` mismatch (§13) or a business-rule conflict (e.g., deleting a role still assigned to users) |
| `rate-limited` | 429 | See §12 |
| `mfa-required` | 401 | Returned by `/auth/login` when MFA must complete first |
| `upstream-unavailable` | 502/503 | LLM provider or scan engine unreachable — always includes `retry_after` where known |

## 11. Rate Limiting & Quotas
| Scope | Limit |
|---|---|
| `/auth/login`, `/auth/mfa/verify` | 5 attempts / 5 min / IP, then exponential lockout (SDD §18/§37) |
| Authenticated REST, general | 300 req/min/user |
| `POST /events`, `POST /twin/telemetry` (agent) | 1000 req/min/agent-key, burst-tolerant (Celery absorbs spikes, SDD §38) |
| `POST /ai/*` | 20 req/min/user (cost-bearing, LLM-backed) |
| WS connections | 5 concurrent/user; message subscribe/unsubscribe 60/min |

## 12. Idempotency & Concurrency
- **Idempotency-Key** (client-generated UUID header) required-if-present on `POST /vulnerabilities/scans`, `POST /reports/executive`, `POST /reports/{id}/export` — replays within a 24h window return the original `202` response rather than triggering a duplicate job. Prevents double-submit on flaky connections for expensive, side-effecting operations.
- **ETag / If-Match** on `incidents` and `iocs` — both are collaboratively edited (multiple analysts, per UI Bible §13's investigation workspace). `PATCH` without a current `If-Match` returns `409 conflict`; the UI is expected to refetch and re-render the conflict rather than silently overwrite (consistent with UI Bible §29 error-state principles).
- All other resources use **last-write-wins** — deliberately not over-engineered where genuine concurrent edit is rare (asset metadata, twin placement).

## 13. Versioning & Deprecation Policy
*Not explicitly specified in the SDD; standard practice added here to make the spec complete, not a new architectural decision.* `/api/v1` is additive-evolved (new optional fields, new endpoints) without a version bump; a breaking change (removed field, changed semantics) requires `/api/v2` running alongside `/v1` for a minimum deprecation window, announced via a `Deprecation`/`Sunset` header pair (RFC 8594) on the old version's responses. Matches SDD §46's MAJOR-version-for-breaking-changes rule at the API layer specifically.

## 14. Reserved Extension Points (not built now)
Per SDD §7/§8, these stay out of V1 scope but the resource map above leaves room without redesign:
- **Plugins:** a future `/plugins` resource family would reuse the same `permissions` vocabulary (§7.1) for scoping what a plugin can call — no new authz mechanism needed.
- **SOAR playbooks (SDD V2.1):** a natural `POST /incidents/{id}/playbooks/{id}/run` sitting alongside §7.4, still human-approval-gated per SDD §34.6's no-autonomous-action rule.
- **Red-team "exercise" namespace (SDD §20):** already implied by the roles table; when built, exercise-tagged data flows through the *same* endpoints in this document with an `is_exercise` flag, excluded from `*` topics/dashboards by default — not a parallel API surface.

---
*End of Phase 4: API & WebSocket Specification — SENTINEL-X v1.0*
