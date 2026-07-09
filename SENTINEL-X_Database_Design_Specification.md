# SENTINEL-X — Enterprise Database Design Specification

**Document Type:** Enterprise Database Design Specification  
**Version:** 1.0  
**Status:** Implementation-Ready Architecture  
**Project:** SENTINEL-X — AI-Powered Cybersecurity Situational Awareness Platform  
**Classification:** Internal Engineering — Confidential  
**Authors:** Chief Database Architect, Principal Data Engineer, PostgreSQL Expert  
**Date:** 2026-07-08  
**Companion Documents:** SENTINEL-X SDD v1.0, SENTINEL-X UI/UX Design Bible v1.0

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Database Architecture](#2-database-architecture)
3. [Database Selection](#3-database-selection)
4. [Entity Overview](#4-entity-overview)
5. [Complete Entity Relationship Diagram](#5-complete-entity-relationship-diagram)
6. [Table Specifications](#6-table-specifications)
7. [TimescaleDB Design](#7-timescaledb-design)
8. [Redis Design](#8-redis-design)
9. [Indexing Strategy](#9-indexing-strategy)
10. [Constraints](#10-constraints)
11. [Transactions](#11-transactions)
12. [Audit Strategy](#12-audit-strategy)
13. [Security](#13-security)
14. [Performance](#14-performance)
15. [Backup Strategy](#15-backup-strategy)
16. [Data Retention](#16-data-retention)
17. [Sample Queries](#17-sample-queries)
18. [Future Expansion](#18-future-expansion)
19. [Database Naming Standards](#19-database-naming-standards)
20. [Database Folder Structure](#20-database-folder-structure)

---

## 1. Executive Summary

### 1.1 Purpose

This document defines the complete enterprise database architecture for SENTINEL-X — an AI-Powered Cybersecurity Situational Awareness Platform that unifies a Security Operations Center (SOC) with a real-time 3D Digital Twin of a physical estate. It serves as the authoritative specification from which migration scripts, ORM models, and repository implementations will be derived. It is not implementation code, but rather the canonical architectural blueprint that engineering teams use to build, review, and maintain the data layer.

The database must handle:

- **High-velocity ingestion** — up to 5,000,000 security events per day (NFR-SCALE-3)
- **Real-time telemetry** — live device and sensor data streamed at sub-second intervals
- **Complex relational queries** — multi-join incident investigations correlating events, assets, IOCs, CVEs, and MITRE techniques
- **Spatial hierarchy** — a 5-level spatial tree (Site → Building → Floor → Room → Object) backing the Digital Twin
- **Strict auditability** — an immutable, hash-chained audit log recording every privileged action
- **Enterprise security** — encrypted at rest, RBAC/ABAC-enforced, GDPR-aware data handling

### 1.2 Database Philosophy

> **"Data integrity and query performance are not opposing forces — they are co-designed from the schema upward."**

The SENTINEL-X database philosophy is built on four pillars:

| Pillar | Principle |
|---|---|
| **Correctness First** | Every relationship is enforced by constraints, not just convention. Foreign keys, check constraints, and unique indexes are not optional. |
| **Performance by Design** | Indexes, partitioning, and TimescaleDB hypertables are designed alongside the schema — not added after slow queries are observed in production. |
| **Auditability as Architecture** | The audit log is a first-class architectural component, not a logging afterthought. Every mutation that matters is recorded. |
| **Extensibility Without Chaos** | JSONB metadata columns absorb heterogeneous, type-specific attributes; the relational core remains clean and normalized. |

### 1.3 Design Principles

1. **3NF Normalization** — all core entities are in Third Normal Form. Denormalization is applied deliberately and documented where it serves a specific, measured performance goal.
2. **Soft Deletes** — entities that participate in incident timelines or audit trails are never hard-deleted. A `deleted_at` timestamp soft-deletes them from normal queries while preserving forensic integrity.
3. **UUID Primary Keys** — all primary keys are UUID v4. This eliminates sequential ID enumeration attacks and supports future multi-tenant or federated deployments without key collision.
4. **TimescaleDB for Time-Series** — high-frequency, append-mostly data (telemetry, events) is stored in TimescaleDB hypertables with automated partitioning, compression, and retention policies.
5. **JSONB for Heterogeneous Metadata** — type-specific attributes for assets, twin objects, and plugins are stored in JSONB columns with GIN indexes, avoiding sparse table designs.
6. **Schema-Level Bounded Contexts** — tables are organized into PostgreSQL schemas mirroring the SDD's bounded contexts (`identity`, `twin`, `detection`, `ai`, `reporting`, `audit`). Cross-schema queries are explicit and documented.
7. **Defense in Depth** — application-level RBAC/ABAC is the primary access control; PostgreSQL Row-Level Security (RLS) is a secondary defense-in-depth layer on sensitive schemas.

### 1.4 Technology Stack

| Component | Technology | Version Target | Purpose |
|---|---|---|---|
| Primary Database | PostgreSQL | 16+ | Relational data store for all bounded contexts |
| Time-Series Extension | TimescaleDB | 2.x | High-frequency telemetry and event partitioning |
| Cache / Message Broker | Redis | 7.x | Session cache, pub/sub fan-out, rate limiting, WS state |
| Migration Engine | Alembic | Latest | Schema versioning and migration management |
| Connection Pooling | PgBouncer | Latest | Connection pool management for production deployments |
| Backup Engine | pgBackRest | Latest | Full, incremental, and PITR backup |
| Monitoring | pg_stat_statements + Prometheus postgres_exporter | Latest | Query performance monitoring and metrics export |

---

## 2. Database Architecture

### 2.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        SENTINEL-X APPLICATION                       │
│  React SPA  ←→  FastAPI (REST + WebSocket)  ←→  Celery Workers      │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
           ┌───────────────▼──────────────────┐
           │         REPOSITORY LAYER          │
           │  Abstract Repository Interfaces   │
           │  (Python Protocol / FastAPI DI)   │
           │  Bounded-context enforced imports │
           └──────┬──────────────┬────────────┘
                  │              │
     ┌────────────▼──┐     ┌─────▼──────────────────────┐
     │  REDIS 7.x     │     │       POSTGRESQL 16+        │
     │                │     │                             │
     │  • Sessions    │     │  Schema: identity           │
     │  • API cache   │     │  Schema: twin               │
     │  • Rate limits │     │  Schema: detection          │
     │  • WS pub/sub  │     │  Schema: ai                 │
     │  • Job queues  │     │  Schema: reporting          │
     │  • WS tickets  │     │  Schema: audit              │
     │  • Twin deltas │     │  Schema: plugins            │
     └────────────────┘     │  Schema: system             │
                            │                             │
                            │  ┌─────────────────────┐   │
                            │  │   TIMESCALEDB 2.x   │   │
                            │  │  (PostgreSQL ext.)  │   │
                            │  │                     │   │
                            │  │  • object_telemetry │   │
                            │  │  • security_events  │   │
                            │  │  • network_flows    │   │
                            │  │  • env_readings     │   │
                            │  │  • device_health    │   │
                            │  └─────────────────────┘   │
                            └─────────────────────────────┘
                                          │
                            ┌─────────────▼─────────────┐
                            │       PGBOUNCER            │
                            │  Connection Pool Manager   │
                            │  (Transaction pooling)     │
                            └───────────────────────────┘
```

### 2.2 Layer Responsibilities

| Layer | Responsibility |
|---|---|
| **Application Layer** | Business logic, orchestration, query construction via service/use-case classes |
| **Repository Layer** | Translates domain model operations into SQL via SQLAlchemy. Enforces ABAC data scoping at query time — every repository method adds the appropriate `WHERE` clauses for the authenticated user's building/asset-group scope before executing |
| **PostgreSQL** | Relational persistence, constraint enforcement, referential integrity, full ACID compliance, schema-level bounded context isolation, RLS as defense-in-depth |
| **TimescaleDB** | Transparent hypertable partitioning for high-frequency time-series data; automatic chunk management, compression, and continuous aggregates computed server-side |
| **Redis** | Volatile, high-throughput state: session tokens, API response cache, WebSocket pub/sub fan-out (enabling stateless horizontal API scaling), rate-limiting counters, Celery task broker and result backend |
| **PgBouncer** | Manages a pool of long-lived PostgreSQL connections reused across short-lived application requests; prevents connection exhaustion under load |

---

## 3. Database Selection

### 3.1 Why PostgreSQL

PostgreSQL was selected as the primary data store after evaluating five alternatives. The decision criteria were: ACID compliance, time-series extensibility, JSONB flexibility, enterprise operational maturity, ecosystem fit with FastAPI/SQLAlchemy, and single-technology operational cost.

### 3.2 Comparison Matrix

| Criterion | **PostgreSQL ✓** | MongoDB | MySQL | Neo4j | Cassandra | InfluxDB |
|---|---|---|---|---|---|---|
| **ACID Transactions** | Full, native | Multi-doc ACID (4.x+, limited) | Full | Full (ACID per query) | Eventual consistency default | No multi-series transactions |
| **Relational Joins** | Native, optimized | $lookup (slow at scale) | Native | Graph traversal only | No joins | No joins |
| **JSONB / Flexible Schema** | Native JSONB with GIN indexes | Native, primary model | JSON column (limited indexing) | Node properties | Collections | Tag/field model only |
| **Time-Series** | TimescaleDB extension (native SQL) | Time series collections (limited) | Partitioning only | No | Native (wide-row) | Purpose-built, best-in-class |
| **Full-Text Search** | Native tsvector | Native Atlas Search | Limited | Lucene integration | No | No |
| **Horizontal Scaling** | Read replicas + logical replication | Native sharding | Group replication | Cluster | Native | Cluster |
| **Geospatial** | PostGIS extension | Native | Limited | Native | No | No |
| **Row-Level Security** | Native PostgreSQL RLS | Collection-level only | Limited | No | No | No |
| **Ecosystem (Python)** | SQLAlchemy, Alembic, psycopg3 | PyMongo, Motor | SQLAlchemy | py2neo | Cassandra-driver | influxdb-client |
| **Operational Maturity** | 30+ years, battle-proven | ~15 years | 30+ years | Specialized | Specialized | Specialized |
| **Single-DB Strategy** | ✅ Handles all patterns | ⚠️ Not suitable for relational | ⚠️ Weaker JSONB | ❌ Graph-only | ❌ No relational | ❌ Time-series only |

### 3.3 Elimination Rationale

**MongoDB** — SENTINEL-X's core data model is fundamentally relational: events trigger alerts, alerts aggregate into incidents, incidents correlate with assets, assets map to twin objects, all governed by RBAC roles and permissions. MongoDB's document model would require denormalization of this relational graph, creating consistency problems when, for example, an asset is re-parented in the twin hierarchy. The relationship richness required does not suit a document store.

**MySQL** — MySQL is a capable relational store but lacks native JSONB (its JSON column has limited index support), lacks a time-series extension equivalent to TimescaleDB, and has weaker support for advanced PostgreSQL features relied upon throughout this design (CTEs, advisory locks, LISTEN/NOTIFY, RLS, partial indexes, generated columns). Given no compelling advantage over PostgreSQL in the SENTINEL-X context, it is rejected.

**Neo4j** — SENTINEL-X does use graph-like structures (network topology, attack path correlation), but these are a subset of a much larger relational model. A graph database as the primary store would require either duplicating all relational data or building a complex polyglot architecture. The graph queries required (attack path traversal) are expressible in recursive PostgreSQL CTEs or via an optional future graph extension. A dedicated graph database is deferred to a roadmap exploration, not required for V1.

**Cassandra** — Cassandra's strengths (write-heavy workloads, linear horizontal scaling) are best suited to pure event-stream ingestion at extremely high volume (hundreds of millions of events/day). At SENTINEL-X V1's target volume (5M events/day), Cassandra's operational complexity, lack of joins, and eventual consistency model are disadvantages that outweigh its scaling advantages. TimescaleDB on PostgreSQL achieves sufficient time-series scale without a second database technology.

**InfluxDB** — InfluxDB is an excellent purpose-built time-series store. However, adopting it as a separate database for telemetry means operating a polyglot persistence layer: joining telemetry against asset records from PostgreSQL requires application-level assembly, not a SQL join. TimescaleDB's value proposition — "time-series performance inside PostgreSQL" — eliminates this join problem entirely while keeping the operational footprint at one database technology.

### 3.4 TimescaleDB Justification

TimescaleDB is selected as a PostgreSQL extension (not a separate service) specifically because:

1. Telemetry data (`object_telemetry`, `security_events`) must be joinable against relational asset and twin object records in single queries — impossible across separate databases.
2. Hypertable chunk exclusion provides transparent time-range query acceleration without manual partition management.
3. Native compression (columnar, achieving 90–95% compression on telemetry) keeps storage costs manageable at 5M+ events/day.
4. Continuous aggregates pre-compute dashboard rollups server-side, eliminating repeated full-scan aggregation queries from the application layer.
5. It is "just PostgreSQL" for backup, monitoring, and access control purposes — one technology to operate.

---

## 4. Entity Overview

### 4.1 Schema Domains and Entities

| Schema | Entity / Table | Purpose |
|---|---|---|
| **identity** | `users` | Human user accounts |
| | `roles` | Named permission bundles |
| `permissions` | Granular action rights |
| | `role_permissions` | Role → Permission mapping |
| | `user_roles` | User → Role assignment |
| | `user_building_scope` | ABAC building-level data scoping per user |
| | `sessions` | Active browser/app sessions |
| | `refresh_tokens` | Rotating refresh token store |
| | `mfa_credentials` | TOTP/MFA secrets per user |
| | `api_keys` | Long-lived API keys for service integrations |
| **twin** | `organizations` | Top-level tenant/org record |
| | `buildings` | Physical buildings in scope |
| | `floors` | Floors within buildings |
| | `rooms` | Rooms/zones within floors |
| | `twin_objects` | Every physical device/asset placed in the twin |
| | `object_telemetry` | Time-series telemetry from twin objects (hypertable) |
| | `environmental_readings` | Environmental sensor data: temp, humidity, motion (hypertable) |
| | `device_health` | Periodic health snapshots per device (hypertable) |
| | `mqtt_devices` | Future: MQTT-connected device registry |
| | `esp32_devices` | Future: ESP32 hardware device registry |
| **detection** | `assets` | Logical asset registry (may or may not have a twin object) |
| | `asset_types` | Controlled vocabulary of asset categories |
| | `security_events` | Normalized, enriched security events (hypertable) |
| | `alerts` | Threshold-crossing events requiring analyst attention |
| | `incidents` | Grouped set of related alerts forming an investigation unit |
| | `incident_notes` | Free-text analyst notes and comments on an incident |
| | `incident_timeline_entries` | Ordered, time-stamped entries in an incident's reconstruction |
| | `iocs` | Indicators of Compromise (hashes, IPs, domains) |
| | `ioc_matches` | Records of an IOC matching an observed event |
| | `mitre_techniques` | MITRE ATT&CK technique/tactic reference table |
| | `incident_mitre_mappings` | Incident → MITRE technique association |
| | `event_mitre_mappings` | Individual event → MITRE technique tag |
| | `vulnerabilities` | Vulnerability findings on specific assets |
| | `vulnerability_scans` | Scan job records (scheduled or on-demand) |
| | `cves` | Local NVD-synced CVE reference database |
| | `network_flows` | Aggregated network flow records (hypertable) |
| **ai** | `ai_conversations` | AI Analyst conversation threads |
| | `ai_messages` | Individual messages within a conversation |
| | `ai_reports` | AI-generated report drafts |
| **reporting** | `reports` | Finalized and in-progress analyst reports |
| | `report_sections` | Individual sections within a report |
| **system** | `notifications` | User-facing notification records |
| | `system_settings` | Key-value application configuration |
| | `threat_intel_feeds` | Configured threat intelligence feed sources |
| **plugins** | `plugin_registry` | Registered integration plugins |
| | `plugin_data` | Plugin-specific flexible data storage |
| **audit** | `audit_log` | Immutable, hash-chained record of all privileged actions |

### 4.2 Relationship Summary

| Relationship | Type | Notes |
|---|---|---|
| User → Roles | Many-to-Many | Via `user_roles` junction |
| Role → Permissions | Many-to-Many | Via `role_permissions` junction |
| User → Buildings (scope) | Many-to-Many | Via `user_building_scope` (ABAC) |
| Organization → Buildings | One-to-Many | An org owns its buildings |
| Building → Floors | One-to-Many | Spatial hierarchy |
| Floor → Rooms | One-to-Many | Spatial hierarchy |
| Room → Twin Objects | One-to-Many | Physical placement |
| Twin Object → Asset | One-to-One (optional) | A twin object may represent a logical asset; not all assets have a physical twin representation |
| Asset → Security Events | One-to-Many | Events are sourced from assets |
| Security Event → Alert | Many-to-One (optional) | Events may or may not cross the alert threshold |
| Alert → Incident | Many-to-Many | An alert can be re-assigned to an incident; incidents absorb multiple alerts |
| Incident → MITRE Techniques | Many-to-Many | Via `incident_mitre_mappings` |
| Security Event → IOC | Many-to-Many | Via `ioc_matches` |
| Asset → Vulnerabilities | One-to-Many | An asset may have many open vulnerabilities |
| Vulnerability → CVE | Many-to-One | A finding references a CVE record |
| User → AI Conversations | One-to-Many | A user initiates conversations |
| Incident → AI Conversation | One-to-Many | An incident may have multiple AI analysis threads |
| User → Audit Log | One-to-Many | Every privileged action is attributed to a user |

---

## 5. Complete Entity Relationship Diagram

```mermaid
erDiagram

    %% ── IDENTITY ──────────────────────────────────────────
    USERS ||--o{ USER_ROLES : "assigned"
    USERS ||--o{ SESSIONS : "has"
    USERS ||--o{ REFRESH_TOKENS : "holds"
    USERS ||--o{ MFA_CREDENTIALS : "configures"
    USERS ||--o{ API_KEYS : "owns"
    USERS ||--o{ USER_BUILDING_SCOPE : "scoped_to"
    USERS ||--o{ AUDIT_LOG : "performs"
    USERS ||--o{ AI_CONVERSATIONS : "initiates"
    USERS ||--o{ NOTIFICATIONS : "receives"
    ROLES ||--o{ USER_ROLES : "assigned_via"
    ROLES ||--o{ ROLE_PERMISSIONS : "grants"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "included_in"

    %% ── TWIN / SPATIAL ────────────────────────────────────
    ORGANIZATIONS ||--o{ BUILDINGS : "owns"
    BUILDINGS ||--o{ FLOORS : "contains"
    BUILDINGS ||--o{ USER_BUILDING_SCOPE : "scopes"
    FLOORS ||--o{ ROOMS : "contains"
    ROOMS ||--o{ TWIN_OBJECTS : "houses"
    TWIN_OBJECTS ||--o{ OBJECT_TELEMETRY : "emits"
    TWIN_OBJECTS ||--o{ DEVICE_HEALTH : "reports"
    TWIN_OBJECTS |o--o| ASSETS : "represents"
    ROOMS ||--o{ ENVIRONMENTAL_READINGS : "provides"

    %% ── DETECTION / SOC ───────────────────────────────────
    ASSETS ||--o{ SECURITY_EVENTS : "source_of"
    ASSETS ||--o{ VULNERABILITIES : "affected_by"
    ASSET_TYPES ||--o{ ASSETS : "classifies"
    SECURITY_EVENTS }o--o| ALERTS : "triggers"
    SECURITY_EVENTS }o--o{ IOC_MATCHES : "matched_via"
    SECURITY_EVENTS }o--o{ EVENT_MITRE_MAPPINGS : "tagged_with"
    ALERTS }o--o{ INCIDENTS : "grouped_into"
    INCIDENTS ||--o{ INCIDENT_NOTES : "annotated_by"
    INCIDENTS ||--o{ INCIDENT_TIMELINE_ENTRIES : "reconstructed_via"
    INCIDENTS }o--o{ INCIDENT_MITRE_MAPPINGS : "mapped_to"
    INCIDENTS ||--o{ AI_CONVERSATIONS : "discussed_in"
    MITRE_TECHNIQUES ||--o{ INCIDENT_MITRE_MAPPINGS : "used_in"
    MITRE_TECHNIQUES ||--o{ EVENT_MITRE_MAPPINGS : "applied_to"
    IOCS ||--o{ IOC_MATCHES : "detected_via"
    VULNERABILITIES }o--|| CVES : "references"
    VULNERABILITIES }o--|| VULNERABILITY_SCANS : "found_by"

    %% ── AI ────────────────────────────────────────────────
    AI_CONVERSATIONS ||--o{ AI_MESSAGES : "contains"
    AI_CONVERSATIONS |o--o| INCIDENTS : "analyzes"

    %% ── REPORTING ─────────────────────────────────────────
    REPORTS ||--o{ REPORT_SECTIONS : "structured_by"
    REPORTS |o--o| AI_REPORTS : "drafted_by"
    USERS ||--o{ REPORTS : "authored_by"

    %% ── PLUGINS ───────────────────────────────────────────
    PLUGIN_REGISTRY ||--o{ PLUGIN_DATA : "stores"

    %% ── FUTURE HARDWARE ───────────────────────────────────
    MQTT_DEVICES |o--o| TWIN_OBJECTS : "linked_to"
    ESP32_DEVICES |o--o| TWIN_OBJECTS : "linked_to"
```

---

## 6. Table Specifications

> **Notation:**  
> `PK` = Primary Key · `FK` = Foreign Key · `UQ` = Unique · `NN` = Not Null · `IDX` = Indexed

---

### Schema: `identity`

---

#### 6.1 `identity.users`

**Purpose:** Central user account store. Every human or service account that can authenticate to SENTINEL-X has a record here. Soft-deleted accounts are retained to preserve audit trail attribution.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN, DEFAULT gen_random_uuid()` | Surrogate primary key |
| `email` | `VARCHAR(320)` | `UQ, NN` | Login email (normalized to lowercase) |
| `email_verified` | `BOOLEAN` | `NN, DEFAULT false` | Whether email address has been confirmed |
| `password_hash` | `TEXT` | nullable | Argon2id hash; NULL for SSO-only accounts |
| `full_name` | `VARCHAR(255)` | `NN` | Display name |
| `avatar_url` | `TEXT` | nullable | Profile image URL |
| `is_active` | `BOOLEAN` | `NN, DEFAULT true` | Soft-disable without deleting |
| `is_sso_only` | `BOOLEAN` | `NN, DEFAULT false` | Prevents local password login for SSO-enforced users |
| `sso_provider` | `VARCHAR(64)` | nullable | e.g., `okta`, `azure_ad`, `google` |
| `sso_subject` | `VARCHAR(512)` | nullable | Opaque subject ID from the SSO provider |
| `last_login_at` | `TIMESTAMPTZ` | nullable | UTC timestamp of most recent successful login |
| `last_login_ip` | `INET` | nullable | IP address of most recent login |
| `failed_login_count` | `SMALLINT` | `NN, DEFAULT 0` | Consecutive failed login counter (brute-force protection) |
| `locked_until` | `TIMESTAMPTZ` | nullable | Account lockout expiry (NULL = not locked) |
| `timezone` | `VARCHAR(64)` | `NN, DEFAULT 'UTC'` | User's preferred timezone |
| `locale` | `VARCHAR(16)` | `NN, DEFAULT 'en'` | UI locale preference |
| `theme` | `VARCHAR(16)` | `NN, DEFAULT 'dark'` | UI theme preference |
| `dashboard_layout` | `JSONB` | nullable | Persisted dashboard widget layout (per SDD §9) |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |
| `deleted_at` | `TIMESTAMPTZ` | nullable | Soft-delete timestamp (NULL = active) |

**Primary Key:** `id`  
**Unique Keys:** `email`  
**Indexes:** `idx_users_email` (B-tree), `idx_users_sso_provider_subject` (B-tree, composite, partial WHERE `sso_provider IS NOT NULL`), `idx_users_deleted_at` (partial WHERE `deleted_at IS NULL`)  
**Relationships:** Referenced by `user_roles`, `sessions`, `refresh_tokens`, `mfa_credentials`, `api_keys`, `audit_log`, `ai_conversations`, `notifications`, `reports`

**Example Record:**
```
id:                 "a1b2c3d4-0001-0001-0001-000000000001"
email:              "alice.chen@acmecorp.com"
full_name:          "Alice Chen"
is_active:          true
sso_provider:       "okta"
last_login_at:      "2026-07-08T09:15:22Z"
theme:              "dark"
created_at:         "2025-01-15T08:00:00Z"
```

---

#### 6.2 `identity.roles`

**Purpose:** Named permission bundles aligned with the job functions defined in SDD §20. V1 ships with a fixed seed set; new roles are an additive data change.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN, DEFAULT gen_random_uuid()` | Surrogate primary key |
| `name` | `VARCHAR(64)` | `UQ, NN` | Machine-readable role slug (e.g., `security_analyst`) |
| `display_name` | `VARCHAR(128)` | `NN` | Human-readable role name |
| `description` | `TEXT` | nullable | Role purpose and scope explanation |
| `is_system_role` | `BOOLEAN` | `NN, DEFAULT false` | TRUE = seeded, not user-deletable |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Unique Keys:** `name`  
**Seed Roles:** `super_admin`, `security_analyst`, `soc_engineer`, `incident_responder`, `security_manager`, `network_engineer`, `it_administrator`, `red_team_operator`, `blue_team_operator`, `student`

---

#### 6.3 `identity.permissions`

**Purpose:** Granular action rights used in the RBAC matrix. Stored as data, not code, so adjusting a role's capabilities is a DB record change rather than a deployment.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `code` | `VARCHAR(128)` | `UQ, NN` | Dot-namespaced permission code, e.g., `incidents.create` |
| `module` | `VARCHAR(64)` | `NN` | Module group, e.g., `incidents`, `assets`, `twin` |
| `action` | `VARCHAR(32)` | `NN` | Action type: `read`, `create`, `update`, `delete`, `execute` |
| `description` | `TEXT` | nullable | Human-readable permission explanation |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |

**Primary Key:** `id`  
**Unique Keys:** `code`  
**Indexes:** `idx_permissions_module` (B-tree)

---

#### 6.4 `identity.role_permissions`

**Purpose:** Junction table mapping roles to their granted permissions.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `role_id` | `UUID` | `FK → roles.id ON DELETE CASCADE, NN` | Role reference |
| `permission_id` | `UUID` | `FK → permissions.id ON DELETE CASCADE, NN` | Permission reference |
| `granted_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | When this grant was recorded |
| `granted_by` | `UUID` | `FK → users.id ON DELETE SET NULL` | Admin who made the grant |

**Primary Key:** `(role_id, permission_id)` — composite  
**Indexes:** `idx_role_permissions_role_id` (B-tree), `idx_role_permissions_permission_id` (B-tree)

---

#### 6.5 `identity.user_roles`

**Purpose:** Assigns one or more roles to a user. A user may hold multiple roles simultaneously.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `user_id` | `UUID` | `FK → users.id ON DELETE CASCADE, NN` | User reference |
| `role_id` | `UUID` | `FK → roles.id ON DELETE CASCADE, NN` | Role reference |
| `assigned_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Assignment timestamp |
| `assigned_by` | `UUID` | `FK → users.id ON DELETE SET NULL` | Admin who made the assignment |
| `expires_at` | `TIMESTAMPTZ` | nullable | Optional time-bound role assignment |

**Primary Key:** `(user_id, role_id)` — composite  
**Indexes:** `idx_user_roles_user_id` (B-tree), `idx_user_roles_role_id` (B-tree)

---

#### 6.6 `identity.user_building_scope`

**Purpose:** ABAC fine-grained data scoping. Records which buildings a user is permitted to access. If a user has no rows here, they are implicitly scoped to all buildings (for global roles like `super_admin`). The repository layer enforces this at query time (SDD §19).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `user_id` | `UUID` | `FK → users.id ON DELETE CASCADE, NN` | User reference |
| `building_id` | `UUID` | `FK → twin.buildings.id ON DELETE CASCADE, NN` | Building reference |
| `granted_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | When scope was granted |
| `granted_by` | `UUID` | `FK → users.id ON DELETE SET NULL` | Admin who granted scope |

**Primary Key:** `(user_id, building_id)` — composite  
**Indexes:** `idx_user_building_scope_user_id` (B-tree)

---

#### 6.7 `identity.sessions`

**Purpose:** Tracks active browser/app sessions. A session is created on successful login and invalidated on logout or expiry.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Session identifier |
| `user_id` | `UUID` | `FK → users.id ON DELETE CASCADE, NN` | Owning user |
| `user_agent` | `TEXT` | nullable | Browser / client user-agent string |
| `ip_address` | `INET` | nullable | Client IP at session creation |
| `device_fingerprint` | `VARCHAR(128)` | nullable | Hashed device fingerprint |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Session start time |
| `last_seen_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last activity timestamp |
| `expires_at` | `TIMESTAMPTZ` | `NN` | Session hard expiry |
| `revoked_at` | `TIMESTAMPTZ` | nullable | Manual revocation timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_sessions_user_id` (B-tree), `idx_sessions_expires_at` (B-tree, partial WHERE `revoked_at IS NULL`)

---

#### 6.8 `identity.refresh_tokens`

**Purpose:** Rotating refresh token store (SDD §18). Each entry represents a single-use, httpOnly-cookie-bound refresh token. Rotation: on use, the current token is invalidated and a new one is issued.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Token identifier (stored in httpOnly cookie) |
| `user_id` | `UUID` | `FK → users.id ON DELETE CASCADE, NN` | Owning user |
| `session_id` | `UUID` | `FK → sessions.id ON DELETE CASCADE, NN` | Associated session |
| `token_hash` | `VARCHAR(128)` | `UQ, NN` | SHA-256 hash of the raw token value |
| `family_id` | `UUID` | `NN` | Token family for rotation-chain detection |
| `issued_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Issuance timestamp |
| `expires_at` | `TIMESTAMPTZ` | `NN` | Expiry (7-day default per SDD §18) |
| `used_at` | `TIMESTAMPTZ` | nullable | When this token was redeemed |
| `revoked_at` | `TIMESTAMPTZ` | nullable | Explicit revocation timestamp |
| `replaced_by` | `UUID` | `FK → refresh_tokens.id ON DELETE SET NULL` | Self-referential: successor token |

**Primary Key:** `id`  
**Unique Keys:** `token_hash`  
**Indexes:** `idx_refresh_tokens_user_id` (B-tree), `idx_refresh_tokens_family_id` (B-tree), `idx_refresh_tokens_expires_at` (partial WHERE `revoked_at IS NULL AND used_at IS NULL`)

---

#### 6.9 `identity.mfa_credentials`

**Purpose:** Stores TOTP MFA secrets per user. One active record per user; previous secrets are retained for audit.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Record identifier |
| `user_id` | `UUID` | `FK → users.id ON DELETE CASCADE, NN` | User reference |
| `totp_secret_encrypted` | `TEXT` | `NN` | Encrypted TOTP seed (AES-256-GCM, key from secrets manager) |
| `backup_codes_hash` | `JSONB` | nullable | Array of bcrypt-hashed backup codes |
| `is_active` | `BOOLEAN` | `NN, DEFAULT false` | Whether MFA is currently active for this user |
| `enrolled_at` | `TIMESTAMPTZ` | nullable | When MFA was completed by user |
| `last_used_at` | `TIMESTAMPTZ` | nullable | Last successful TOTP challenge |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_mfa_credentials_user_id` (B-tree, partial WHERE `is_active = true`)  
**Constraint:** At most one `is_active = true` record per `user_id` (partial unique index)

---

#### 6.10 `identity.api_keys`

**Purpose:** Long-lived API keys for service-to-service integrations (agents, scanners, SIEM connectors). The raw key is shown once at creation; only the hash is stored.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Record identifier |
| `user_id` | `UUID` | `FK → users.id ON DELETE CASCADE, NN` | Owning user / service account |
| `name` | `VARCHAR(128)` | `NN` | Human-readable key name (e.g., "Nessus Scanner Agent") |
| `key_prefix` | `VARCHAR(8)` | `NN` | First 8 chars of raw key (for identification in UI) |
| `key_hash` | `VARCHAR(128)` | `UQ, NN` | SHA-256 hash of full key value |
| `scopes` | `TEXT[]` | `NN` | Granted permission codes |
| `last_used_at` | `TIMESTAMPTZ` | nullable | Last API call timestamp |
| `expires_at` | `TIMESTAMPTZ` | nullable | Optional key expiry |
| `revoked_at` | `TIMESTAMPTZ` | nullable | Revocation timestamp |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Creation timestamp |

**Primary Key:** `id`  
**Unique Keys:** `key_hash`  
**Indexes:** `idx_api_keys_user_id` (B-tree), `idx_api_keys_key_prefix` (B-tree)

---

### Schema: `twin`

---

#### 6.11 `twin.organizations`

**Purpose:** Top-level tenant record. In V1, a single-tenant deployment has exactly one organization. This table is the foundation for the roadmap multi-tenant expansion (SDD §8).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `name` | `VARCHAR(255)` | `NN` | Organization name |
| `slug` | `VARCHAR(128)` | `UQ, NN` | URL-safe identifier |
| `domain` | `VARCHAR(255)` | nullable | Primary email domain for SSO auto-provisioning |
| `logo_url` | `TEXT` | nullable | Org logo URL |
| `plan` | `VARCHAR(32)` | `NN, DEFAULT 'enterprise'` | Subscription plan tier |
| `is_demo` | `BOOLEAN` | `NN, DEFAULT false` | TRUE = synthetic demo data namespace (Student persona) |
| `metadata` | `JSONB` | nullable | Flexible org-level configuration |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Unique Keys:** `slug`

---

#### 6.12 `twin.buildings`

**Purpose:** A physical building or site within the organization's estate. Top of the spatial hierarchy.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → organizations.id ON DELETE CASCADE, NN` | Owning organization |
| `name` | `VARCHAR(255)` | `NN` | Building name (e.g., "HQ — Tower A") |
| `address` | `TEXT` | nullable | Physical street address |
| `city` | `VARCHAR(128)` | nullable | City |
| `country_code` | `CHAR(2)` | nullable | ISO 3166-1 alpha-2 country code |
| `latitude` | `DOUBLE PRECISION` | nullable | GPS latitude for map overlay |
| `longitude` | `DOUBLE PRECISION` | nullable | GPS longitude for map overlay |
| `timezone` | `VARCHAR(64)` | `NN, DEFAULT 'UTC'` | Building's local timezone |
| `floor_count` | `SMALLINT` | `NN, DEFAULT 1` | Total number of floors |
| `thumbnail_url` | `TEXT` | nullable | Building preview image URL |
| `metadata` | `JSONB` | nullable | Flexible building attributes |
| `is_active` | `BOOLEAN` | `NN, DEFAULT true` | Whether building is actively monitored |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |
| `deleted_at` | `TIMESTAMPTZ` | nullable | Soft delete timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_buildings_organization_id` (B-tree), `idx_buildings_deleted_at` (partial WHERE `deleted_at IS NULL`)

---

#### 6.13 `twin.floors`

**Purpose:** A single floor or level within a building. Contains rooms and zone definitions.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `building_id` | `UUID` | `FK → buildings.id ON DELETE CASCADE, NN` | Parent building |
| `name` | `VARCHAR(128)` | `NN` | Floor display name (e.g., "Floor 3", "Basement B1") |
| `level_number` | `SMALLINT` | `NN` | Numeric floor level (0 = ground, negative = basement) |
| `floor_plan_url` | `TEXT` | nullable | URL to a 2D floor plan image |
| `glb_model_url` | `TEXT` | nullable | URL to Draco-compressed glTF 3D model file |
| `width_meters` | `NUMERIC(8,2)` | nullable | Physical floor width |
| `depth_meters` | `NUMERIC(8,2)` | nullable | Physical floor depth |
| `metadata` | `JSONB` | nullable | Flexible floor attributes |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |
| `deleted_at` | `TIMESTAMPTZ` | nullable | Soft delete timestamp |

**Primary Key:** `id`  
**Unique Keys:** `(building_id, level_number)` — a building cannot have two floors at the same level  
**Indexes:** `idx_floors_building_id` (B-tree)

---

#### 6.14 `twin.rooms`

**Purpose:** A room, zone, or defined area on a floor. The finest spatial granularity at which objects are placed and environmental/risk overlays are rendered.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `floor_id` | `UUID` | `FK → floors.id ON DELETE CASCADE, NN` | Parent floor |
| `name` | `VARCHAR(255)` | `NN` | Room name (e.g., "Server Room 3A", "Network Closet") |
| `room_type` | `VARCHAR(64)` | `NN` | Controlled vocabulary: `server_room`, `office`, `network_closet`, `iot_zone`, `parking`, `lab`, `data_center`, `reception`, `common_area`, `external` |
| `risk_score` | `NUMERIC(5,2)` | `NN, DEFAULT 0` | Aggregate risk score (0–100) for heatmap overlay |
| `position_x` | `NUMERIC(8,2)` | nullable | Room origin X on floor plan (meters from origin) |
| `position_y` | `NUMERIC(8,2)` | nullable | Room origin Y on floor plan |
| `width_meters` | `NUMERIC(8,2)` | nullable | Physical room width |
| `depth_meters` | `NUMERIC(8,2)` | nullable | Physical room depth |
| `badge_access_required` | `BOOLEAN` | `NN, DEFAULT false` | Whether badge access controls room entry |
| `metadata` | `JSONB` | nullable | Flexible room attributes |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |
| `deleted_at` | `TIMESTAMPTZ` | nullable | Soft delete timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_rooms_floor_id` (B-tree), `idx_rooms_room_type` (B-tree), `idx_rooms_risk_score` (B-tree)  
**Check Constraint:** `risk_score BETWEEN 0 AND 100`

---

#### 6.15 `twin.twin_objects`

**Purpose:** Every physical device, system, or object placed in the Digital Twin. This is the core entity of the spatial layer. Its status and risk fields drive the 3D scene's visual state in real time.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `room_id` | `UUID` | `FK → rooms.id ON DELETE SET NULL` | Parent room (nullable: an object may be "unplaced" |
| `asset_id` | `UUID` | `FK → detection.assets.id ON DELETE SET NULL` | Optional link to logical asset record |
| `name` | `VARCHAR(255)` | `NN` | Object display name |
| `object_type` | `VARCHAR(64)` | `NN` | Controlled vocabulary: `server`, `workstation`, `firewall`, `switch`, `router`, `access_point`, `iot_device`, `sensor`, `camera`, `printer`, `display`, `rack`, `ups`, `hvac`, `door_controller`, `generic` |
| `manufacturer` | `VARCHAR(128)` | nullable | Hardware manufacturer |
| `model` | `VARCHAR(128)` | nullable | Hardware model number |
| `serial_number` | `VARCHAR(128)` | nullable | Hardware serial number |
| `mac_address` | `MACADDR` | nullable | Primary MAC address |
| `ip_address` | `INET` | nullable | Primary IP address |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'unknown'` | Current operational status: `online`, `offline`, `degraded`, `unknown`, `maintenance` |
| `health_score` | `NUMERIC(5,2)` | `NN, DEFAULT 100` | Health 0–100 |
| `risk_score` | `NUMERIC(5,2)` | `NN, DEFAULT 0` | Security risk 0–100 (composite: vuln + exposure + criticality) |
| `power_state` | `VARCHAR(16)` | `NN, DEFAULT 'unknown'` | `on`, `off`, `standby`, `unknown` |
| `criticality` | `VARCHAR(16)` | `NN, DEFAULT 'medium'` | `critical`, `high`, `medium`, `low` |
| `has_active_alert` | `BOOLEAN` | `NN, DEFAULT false` | Denormalized flag for fast 3D scene status queries |
| `alert_severity` | `VARCHAR(16)` | nullable | Highest active alert severity: `critical`, `high`, `medium`, `low` |
| `position_x` | `NUMERIC(8,2)` | nullable | X coordinate within room (meters) |
| `position_y` | `NUMERIC(8,2)` | nullable | Y coordinate within room |
| `position_z` | `NUMERIC(8,2)` | nullable | Z/height coordinate within room |
| `rotation_y` | `NUMERIC(6,2)` | nullable | Y-axis rotation (degrees) |
| `telemetry_stale` | `BOOLEAN` | `NN, DEFAULT false` | True if last telemetry update > configured stale threshold |
| `last_seen_at` | `TIMESTAMPTZ` | nullable | Most recent telemetry or heartbeat timestamp |
| `firmware_version` | `VARCHAR(64)` | nullable | Installed firmware or OS version |
| `metadata` | `JSONB` | nullable | Type-specific attributes (e.g., camera resolution, switch port count) |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |
| `deleted_at` | `TIMESTAMPTZ` | nullable | Soft delete timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_twin_objects_room_id` (B-tree), `idx_twin_objects_asset_id` (B-tree), `idx_twin_objects_status` (B-tree), `idx_twin_objects_object_type` (B-tree), `idx_twin_objects_has_active_alert` (partial WHERE `has_active_alert = true`), `idx_twin_objects_metadata_gin` (GIN on `metadata`)  
**Check Constraints:** `health_score BETWEEN 0 AND 100`, `risk_score BETWEEN 0 AND 100`

**Example Record:**
```
id:               "b2c3d4e5-0001-0001-0001-000000000001"
room_id:          "c3d4e5f6-..."
name:             "Core Switch SW-F3-01"
object_type:      "switch"
manufacturer:     "Cisco"
model:            "Catalyst 9300"
ip_address:       "10.10.3.1"
status:           "online"
health_score:     94.5
risk_score:       22.0
criticality:      "high"
has_active_alert: false
last_seen_at:     "2026-07-08T10:00:00Z"
```

---

#### 6.16 `twin.object_telemetry` *(TimescaleDB Hypertable)*

**Purpose:** High-frequency time-series telemetry emitted by twin objects. CPU, memory, bandwidth, temperature, error counts — any numeric metric published by a device agent. Partitioned by `time` via TimescaleDB.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `time` | `TIMESTAMPTZ` | `NN` | Measurement timestamp (hypertable partition key) |
| `object_id` | `UUID` | `FK → twin_objects.id ON DELETE CASCADE, NN` | Source device |
| `metric_name` | `VARCHAR(128)` | `NN` | Metric identifier (e.g., `cpu_utilization`, `rx_bytes`, `temperature_c`) |
| `metric_value` | `DOUBLE PRECISION` | `NN` | Numeric metric value |
| `unit` | `VARCHAR(32)` | nullable | Unit of measure (e.g., `percent`, `bytes`, `celsius`) |
| `source_agent` | `VARCHAR(128)` | nullable | Agent or integration that published this reading |

**Primary Key:** `(time, object_id, metric_name)` — composite  
**Hypertable Partition:** by `time`, 1-day chunks  
**Indexes:** `idx_object_telemetry_object_id_time` (B-tree, composite), `idx_object_telemetry_metric_name` (B-tree)  
**Compression:** Enabled after 7 days, columnar compression  
**Retention Policy:** 90 days raw; continuous aggregates retained indefinitely

---

#### 6.17 `twin.environmental_readings` *(TimescaleDB Hypertable)*

**Purpose:** Environmental sensor readings (temperature, humidity, CO2, motion, occupancy count) associated with rooms. Designed to accept V2 ESP32 sensor data when that hardware integration ships.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `time` | `TIMESTAMPTZ` | `NN` | Measurement timestamp |
| `room_id` | `UUID` | `FK → rooms.id ON DELETE CASCADE, NN` | Measured room |
| `sensor_id` | `UUID` | nullable | FK → `twin_objects.id` (if the sensor is a placed object) |
| `metric_name` | `VARCHAR(64)` | `NN` | e.g., `temperature_c`, `humidity_pct`, `occupancy_count`, `motion_detected`, `co2_ppm` |
| `metric_value` | `DOUBLE PRECISION` | `NN` | Sensor reading value |
| `unit` | `VARCHAR(32)` | nullable | Unit of measure |

**Primary Key:** `(time, room_id, metric_name)`  
**Hypertable Partition:** by `time`, 1-day chunks  
**Retention Policy:** 180 days raw

---

#### 6.18 `twin.device_health` *(TimescaleDB Hypertable)*

**Purpose:** Periodic health snapshots capturing the overall health state of a device at a point in time. Supports trend analysis and health-score history in the Device Details panel.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `time` | `TIMESTAMPTZ` | `NN` | Snapshot timestamp |
| `object_id` | `UUID` | `FK → twin_objects.id ON DELETE CASCADE, NN` | Device reference |
| `health_score` | `NUMERIC(5,2)` | `NN` | Health score 0–100 at this point in time |
| `status` | `VARCHAR(32)` | `NN` | Operational status at snapshot time |
| `alert_count` | `SMALLINT` | `NN, DEFAULT 0` | Active alert count at snapshot time |
| `cpu_avg_pct` | `DOUBLE PRECISION` | nullable | Average CPU utilization |
| `memory_used_pct` | `DOUBLE PRECISION` | nullable | Memory utilization |
| `disk_used_pct` | `DOUBLE PRECISION` | nullable | Disk utilization |
| `uptime_seconds` | `BIGINT` | nullable | Device uptime |

**Hypertable Partition:** by `time`, 1-hour chunks  
**Retention Policy:** 365 days

---

#### 6.19 `twin.mqtt_devices`

**Purpose:** Registry of future MQTT-connected hardware devices. Designed now (per SDD §15.5) so the V2 hardware integration populates existing columns rather than requiring a schema migration that touches the Object model.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `twin_object_id` | `UUID` | `FK → twin_objects.id ON DELETE SET NULL` | Optional link to twin representation |
| `mqtt_client_id` | `VARCHAR(128)` | `UQ, NN` | MQTT broker client identifier |
| `mqtt_topic_prefix` | `VARCHAR(256)` | `NN` | Base MQTT topic for this device |
| `broker_host` | `VARCHAR(255)` | `NN` | MQTT broker hostname |
| `broker_port` | `SMALLINT` | `NN, DEFAULT 1883` | MQTT broker port |
| `tls_enabled` | `BOOLEAN` | `NN, DEFAULT false` | Whether TLS is used for broker connection |
| `last_connected_at` | `TIMESTAMPTZ` | nullable | Last successful broker connection |
| `firmware_version` | `VARCHAR(64)` | nullable | Device firmware version |
| `is_active` | `BOOLEAN` | `NN, DEFAULT true` | Whether device is currently managed |
| `metadata` | `JSONB` | nullable | Device-specific configuration |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |

**Primary Key:** `id`  
**Unique Keys:** `mqtt_client_id`

---

#### 6.20 `twin.esp32_devices`

**Purpose:** Registry of future ESP32 microcontroller-based IoT devices (occupancy, environmental sensors per SDD §8 roadmap).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `twin_object_id` | `UUID` | `FK → twin_objects.id ON DELETE SET NULL` | Twin placement reference |
| `device_token_hash` | `VARCHAR(128)` | `UQ, NN` | Hashed device authentication token |
| `chip_id` | `VARCHAR(64)` | `UQ, NN` | ESP32 chip hardware ID |
| `firmware_version` | `VARCHAR(64)` | nullable | Installed firmware version |
| `provisioned_at` | `TIMESTAMPTZ` | nullable | Device provisioning timestamp |
| `last_ping_at` | `TIMESTAMPTZ` | nullable | Last heartbeat timestamp |
| `sensor_types` | `TEXT[]` | nullable | e.g., `['temperature', 'humidity', 'motion']` |
| `room_id` | `UUID` | `FK → rooms.id ON DELETE SET NULL` | Physical room placement |
| `is_active` | `BOOLEAN` | `NN, DEFAULT true` | Device active status |
| `metadata` | `JSONB` | nullable | Device-specific configuration and calibration |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |

**Primary Key:** `id`  
**Unique Keys:** `chip_id`, `device_token_hash`

---

### Schema: `detection`

---

#### 6.21 `detection.asset_types`

**Purpose:** Controlled vocabulary for classifying assets and twin objects into meaningful categories.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `name` | `VARCHAR(64)` | `UQ, NN` | Type slug, e.g., `network_switch`, `linux_server` |
| `display_name` | `VARCHAR(128)` | `NN` | Human-readable type name |
| `category` | `VARCHAR(64)` | `NN` | Broad category: `network`, `compute`, `iot`, `physical_security`, `endpoint`, `cloud`, `saas`, `ot` |
| `icon_name` | `VARCHAR(64)` | nullable | Lucide icon identifier (per Design Bible §43) |
| `default_criticality` | `VARCHAR(16)` | `NN, DEFAULT 'medium'` | Default criticality for new assets of this type |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |

**Primary Key:** `id`  
**Unique Keys:** `name`

---

#### 6.22 `detection.assets`

**Purpose:** The authoritative logical asset registry. Every managed device, system, or software asset in scope. An asset may or may not have a physical twin representation.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id ON DELETE CASCADE, NN` | Owning organization |
| `twin_object_id` | `UUID` | `FK → twin.twin_objects.id ON DELETE SET NULL` | Optional physical twin representation |
| `asset_type_id` | `UUID` | `FK → asset_types.id ON DELETE SET NULL` | Asset type classification |
| `name` | `VARCHAR(255)` | `NN` | Asset display name |
| `hostname` | `VARCHAR(255)` | nullable | Primary hostname |
| `fqdn` | `VARCHAR(512)` | nullable | Fully qualified domain name |
| `ip_addresses` | `INET[]` | nullable | All known IP addresses |
| `mac_addresses` | `MACADDR[]` | nullable | All known MAC addresses |
| `os_name` | `VARCHAR(128)` | nullable | Operating system name |
| `os_version` | `VARCHAR(64)` | nullable | OS version string |
| `owner_user_id` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Responsible owner |
| `department` | `VARCHAR(128)` | nullable | Business department |
| `criticality` | `VARCHAR(16)` | `NN, DEFAULT 'medium'` | `critical`, `high`, `medium`, `low` |
| `risk_score` | `NUMERIC(5,2)` | `NN, DEFAULT 0` | Composite risk score (0–100) |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'active'` | `active`, `decommissioned`, `pending`, `unknown` |
| `last_seen_at` | `TIMESTAMPTZ` | nullable | Last observed activity |
| `first_seen_at` | `TIMESTAMPTZ` | nullable | First observed activity |
| `source` | `VARCHAR(64)` | nullable | Discovery source: `manual`, `csv_import`, `agent`, `scan` |
| `tags` | `TEXT[]` | nullable | Analyst-applied searchable tags |
| `metadata` | `JSONB` | nullable | Type-specific attributes, custom fields |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |
| `deleted_at` | `TIMESTAMPTZ` | nullable | Soft delete timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_assets_organization_id` (B-tree), `idx_assets_twin_object_id` (B-tree), `idx_assets_hostname` (B-tree), `idx_assets_ip_addresses_gin` (GIN on `ip_addresses`), `idx_assets_tags_gin` (GIN on `tags`), `idx_assets_metadata_gin` (GIN on `metadata`), `idx_assets_risk_score` (B-tree), `idx_assets_deleted_at` (partial WHERE `deleted_at IS NULL`)  
**Check Constraint:** `risk_score BETWEEN 0 AND 100`, `criticality IN ('critical','high','medium','low')`

---

#### 6.23 `detection.security_events` *(TimescaleDB Hypertable)*

**Purpose:** The central, normalized event store. All security telemetry from all sources (SIEM, EDR, network sensors, agents) is normalized into this schema before detection scoring. At 5M events/day, this is the highest-volume table in the system.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `NN` | Event identifier |
| `time` | `TIMESTAMPTZ` | `NN` | Event occurrence timestamp (hypertable key) |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `source_asset_id` | `UUID` | `FK → assets.id ON DELETE SET NULL` | Asset the event originated from |
| `source_ip` | `INET` | nullable | Source IP address |
| `destination_ip` | `INET` | nullable | Destination IP address |
| `source_port` | `INTEGER` | nullable | Source port |
| `destination_port` | `INTEGER` | nullable | Destination port |
| `protocol` | `VARCHAR(16)` | nullable | Network protocol |
| `event_type` | `VARCHAR(64)` | `NN` | Normalized event category (e.g., `auth.failure`, `network.scan`, `malware.detected`) |
| `event_source` | `VARCHAR(64)` | `NN` | Ingestion source system (e.g., `syslog`, `crowdstrike`, `snort`) |
| `severity` | `VARCHAR(16)` | `NN, DEFAULT 'info'` | `critical`, `high`, `medium`, `low`, `info` |
| `risk_score` | `NUMERIC(5,2)` | `NN, DEFAULT 0` | ML-assigned event risk score (0–100) |
| `message` | `TEXT` | nullable | Human-readable event description |
| `raw_log` | `TEXT` | nullable | Original unparsed log line (truncated at 8KB) |
| `process_name` | `VARCHAR(255)` | nullable | Associated process name |
| `user_name` | `VARCHAR(255)` | nullable | Associated username |
| `file_hash` | `VARCHAR(128)` | nullable | Associated file hash (MD5/SHA256) |
| `file_path` | `TEXT` | nullable | Associated file path |
| `url` | `TEXT` | nullable | Associated URL |
| `domain` | `VARCHAR(512)` | nullable | Associated domain |
| `alert_id` | `UUID` | nullable | FK → `alerts.id` (set when this event triggers an alert) |
| `mitre_tactic` | `VARCHAR(64)` | nullable | Primary MITRE tactic tag |
| `mitre_technique_id` | `VARCHAR(16)` | nullable | Primary MITRE technique ID (e.g., `T1059`) |
| `enrichment` | `JSONB` | nullable | AI/enrichment pipeline output (IOC matches, context) |
| `ingested_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Pipeline ingestion timestamp |

**Primary Key:** `(time, id)` — composite (required for TimescaleDB hypertable)  
**Hypertable Partition:** by `time`, 1-day chunks  
**Indexes:** `idx_security_events_asset_id_time` (B-tree), `idx_security_events_severity_time` (B-tree), `idx_security_events_event_type` (B-tree), `idx_security_events_source_ip` (B-tree), `idx_security_events_alert_id` (B-tree), `idx_security_events_file_hash` (partial WHERE `file_hash IS NOT NULL`), `idx_security_events_domain` (partial WHERE `domain IS NOT NULL`)  
**Compression:** Enabled after 3 days  
**Retention:** 90 days raw; continuous aggregates (hourly/daily counts by severity/type) retained indefinitely

---

#### 6.24 `detection.alerts`

**Purpose:** Threshold-crossing security events that require analyst attention. Generated when a security event's risk score exceeds a configurable threshold. The primary driver of the SOC dashboard's live feed.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `triggering_event_id` | `UUID` | nullable | Primary triggering security event |
| `source_asset_id` | `UUID` | `FK → assets.id ON DELETE SET NULL` | Asset the alert concerns |
| `title` | `VARCHAR(512)` | `NN` | Alert headline |
| `description` | `TEXT` | nullable | Detailed alert description |
| `severity` | `VARCHAR(16)` | `NN` | `critical`, `high`, `medium`, `low` |
| `risk_score` | `NUMERIC(5,2)` | `NN` | Alert risk score (0–100) |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'open'` | `open`, `acknowledged`, `in_progress`, `resolved`, `false_positive` |
| `assigned_to` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Assigned analyst |
| `incident_id` | `UUID` | `FK → incidents.id ON DELETE SET NULL` | Associated incident (set when grouped) |
| `rule_id` | `VARCHAR(128)` | nullable | Detection rule or policy that triggered this alert |
| `mitre_tactic` | `VARCHAR(64)` | nullable | MITRE ATT&CK tactic |
| `mitre_technique_id` | `VARCHAR(16)` | nullable | MITRE ATT&CK technique ID |
| `acknowledged_at` | `TIMESTAMPTZ` | nullable | Acknowledgement timestamp |
| `acknowledged_by` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Acknowledging analyst |
| `resolved_at` | `TIMESTAMPTZ` | nullable | Resolution timestamp |
| `resolved_by` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Resolving analyst |
| `resolution_note` | `TEXT` | nullable | Analyst resolution notes |
| `false_positive_reason` | `TEXT` | nullable | Reason for FP classification |
| `first_seen_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Alert first occurrence |
| `last_seen_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Most recent occurrence (for grouped/repeated alerts) |
| `occurrence_count` | `INTEGER` | `NN, DEFAULT 1` | How many times this pattern has been seen |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_alerts_organization_id_status` (B-tree, composite), `idx_alerts_severity` (B-tree), `idx_alerts_source_asset_id` (B-tree), `idx_alerts_incident_id` (B-tree), `idx_alerts_assigned_to` (B-tree), `idx_alerts_open` (partial WHERE `status = 'open'`), `idx_alerts_created_at` (B-tree)  
**Check Constraint:** `severity IN ('critical','high','medium','low')`, `status IN ('open','acknowledged','in_progress','resolved','false_positive')`, `risk_score BETWEEN 0 AND 100`

---

#### 6.25 `detection.incidents`

**Purpose:** A named investigation unit representing one or more correlated alerts forming a security incident. The unit of work for incident responders from detection to resolution.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `title` | `VARCHAR(512)` | `NN` | Incident title |
| `description` | `TEXT` | nullable | Incident description and scope |
| `severity` | `VARCHAR(16)` | `NN` | `critical`, `high`, `medium`, `low` |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'open'` | `open`, `in_progress`, `contained`, `resolved`, `closed`, `post_mortem` |
| `priority` | `SMALLINT` | `NN, DEFAULT 3` | Priority 1 (highest) through 5 (lowest) |
| `assigned_to` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Primary incident owner |
| `team` | `TEXT[]` | nullable | Additional responder user IDs |
| `detection_time` | `TIMESTAMPTZ` | nullable | When the underlying event first occurred |
| `acknowledged_at` | `TIMESTAMPTZ` | nullable | When an analyst first acknowledged the incident |
| `contained_at` | `TIMESTAMPTZ` | nullable | When the threat was contained |
| `resolved_at` | `TIMESTAMPTZ` | nullable | When the incident was fully resolved |
| `closed_at` | `TIMESTAMPTZ` | nullable | When the record was closed |
| `mttd_seconds` | `INTEGER` | nullable | Computed: detection_time → acknowledged_at (MTTD) |
| `mttr_seconds` | `INTEGER` | nullable | Computed: detection_time → resolved_at (MTTR) |
| `attack_vector` | `VARCHAR(64)` | nullable | Initial access vector |
| `root_cause` | `TEXT` | nullable | Root cause analysis narrative |
| `lessons_learned` | `TEXT` | nullable | Post-mortem lessons |
| `affected_asset_count` | `INTEGER` | `NN, DEFAULT 0` | Denormalized count of affected assets |
| `is_drill` | `BOOLEAN` | `NN, DEFAULT false` | True for Red Team exercise incidents |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_incidents_organization_id_status` (B-tree), `idx_incidents_severity` (B-tree), `idx_incidents_assigned_to` (B-tree), `idx_incidents_detection_time` (B-tree), `idx_incidents_status_open` (partial WHERE `status NOT IN ('closed','resolved')`)

---

#### 6.26 `detection.incident_notes`

**Purpose:** Free-text analyst notes and comments attached to an incident. Forms the collaborative annotation layer of the investigation workspace.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `incident_id` | `UUID` | `FK → incidents.id ON DELETE CASCADE, NN` | Parent incident |
| `author_id` | `UUID` | `FK → identity.users.id ON DELETE SET NULL, NN` | Note author |
| `content` | `TEXT` | `NN` | Note content (Markdown) |
| `is_system` | `BOOLEAN` | `NN, DEFAULT false` | True for auto-generated system notes (status changes, assignments) |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Note creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last edit timestamp |
| `deleted_at` | `TIMESTAMPTZ` | nullable | Soft delete (analyst can retract a note) |

**Primary Key:** `id`  
**Indexes:** `idx_incident_notes_incident_id` (B-tree)

---

#### 6.27 `detection.incident_timeline_entries`

**Purpose:** The ordered, time-stamped reconstruction of an incident's attack progression. Each entry represents a significant event in the incident narrative. Powers the Incident Timeline view (Design Bible §18).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `incident_id` | `UUID` | `FK → incidents.id ON DELETE CASCADE, NN` | Parent incident |
| `event_id` | `UUID` | nullable | Linked security event (from `security_events`) |
| `alert_id` | `UUID` | `FK → alerts.id ON DELETE SET NULL` | Linked alert |
| `asset_id` | `UUID` | `FK → assets.id ON DELETE SET NULL` | Involved asset |
| `title` | `VARCHAR(512)` | `NN` | Timeline entry headline |
| `description` | `TEXT` | nullable | Detailed description |
| `occurred_at` | `TIMESTAMPTZ` | `NN` | When this event occurred |
| `entry_type` | `VARCHAR(32)` | `NN` | `event`, `analyst_action`, `mitre_tag`, `status_change`, `ai_finding` |
| `mitre_tactic` | `VARCHAR(64)` | nullable | Associated MITRE tactic |
| `mitre_technique_id` | `VARCHAR(16)` | nullable | Associated MITRE technique |
| `added_by` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Who added this entry (NULL = system) |
| `is_ai_generated` | `BOOLEAN` | `NN, DEFAULT false` | True if AI Analyst generated this entry |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record insertion timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_incident_timeline_incident_id_occurred_at` (B-tree, composite)

---

#### 6.28 `detection.iocs`

**Purpose:** Indicators of Compromise — hashes, IP addresses, domains, URLs, email addresses. Sourced from threat intel feeds and manually added by analysts.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `ioc_type` | `VARCHAR(32)` | `NN` | `md5`, `sha1`, `sha256`, `ipv4`, `ipv6`, `domain`, `url`, `email`, `cidr`, `mutex`, `registry_key` |
| `value` | `TEXT` | `NN` | The IOC value (normalized: lowercase for domains/IPs) |
| `value_hash` | `VARCHAR(128)` | `NN` | SHA-256 hash of `value` for fast equality lookup |
| `threat_type` | `VARCHAR(64)` | nullable | e.g., `malware`, `ransomware`, `c2`, `phishing`, `apt` |
| `malware_family` | `VARCHAR(128)` | nullable | Associated malware family name |
| `confidence` | `SMALLINT` | `NN, DEFAULT 50` | Confidence score 0–100 |
| `severity` | `VARCHAR(16)` | nullable | `critical`, `high`, `medium`, `low` |
| `source` | `VARCHAR(128)` | `NN` | Source of this IOC (feed name or `manual`) |
| `feed_id` | `UUID` | `FK → system.threat_intel_feeds.id ON DELETE SET NULL` | Source feed reference |
| `description` | `TEXT` | nullable | IOC context/description |
| `tags` | `TEXT[]` | nullable | Analyst tags |
| `is_active` | `BOOLEAN` | `NN, DEFAULT true` | Whether this IOC is currently active |
| `first_seen_at` | `TIMESTAMPTZ` | nullable | First observation date |
| `last_seen_at` | `TIMESTAMPTZ` | nullable | Most recent observation date |
| `expires_at` | `TIMESTAMPTZ` | nullable | IOC expiry (TTL from feed) |
| `matched_event_count` | `INTEGER` | `NN, DEFAULT 0` | Denormalized count of internal matches |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Unique Keys:** `(organization_id, ioc_type, value_hash)` — deduplication  
**Indexes:** `idx_iocs_value_hash` (B-tree), `idx_iocs_ioc_type` (B-tree), `idx_iocs_threat_type` (B-tree), `idx_iocs_active` (partial WHERE `is_active = true AND (expires_at IS NULL OR expires_at > now())`)  
**Check Constraint:** `confidence BETWEEN 0 AND 100`

---

#### 6.29 `detection.ioc_matches`

**Purpose:** Records every instance of an IOC matching an observed security event. Enables "how many internal systems have communicated with this C2 IP?" queries.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `ioc_id` | `UUID` | `FK → iocs.id ON DELETE CASCADE, NN` | Matched IOC |
| `event_time` | `TIMESTAMPTZ` | `NN` | Matching event timestamp |
| `event_id` | `UUID` | `NN` | Matching security event ID |
| `asset_id` | `UUID` | `FK → assets.id ON DELETE SET NULL` | Asset involved in the match |
| `match_field` | `VARCHAR(64)` | `NN` | Which event field matched: `source_ip`, `domain`, `file_hash`, etc. |
| `matched_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | When the match was detected by the enrichment pipeline |

**Primary Key:** `id`  
**Indexes:** `idx_ioc_matches_ioc_id` (B-tree), `idx_ioc_matches_asset_id` (B-tree), `idx_ioc_matches_event_time` (B-tree)

---

#### 6.30 `detection.mitre_techniques`

**Purpose:** MITRE ATT&CK framework reference data — tactics, techniques, and sub-techniques. Kept in sync with the upstream ATT&CK STIX feed.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `technique_id` | `VARCHAR(16)` | `UQ, NN` | ATT&CK ID, e.g., `T1059`, `T1059.001` |
| `name` | `VARCHAR(256)` | `NN` | Technique name |
| `tactic` | `VARCHAR(64)` | `NN` | Parent tactic: `initial_access`, `execution`, `persistence`, `privilege_escalation`, `defense_evasion`, `credential_access`, `discovery`, `lateral_movement`, `collection`, `command_and_control`, `exfiltration`, `impact` |
| `tactic_display` | `VARCHAR(64)` | `NN` | Human-readable tactic label |
| `parent_technique_id` | `VARCHAR(16)` | nullable | Parent technique ID for sub-techniques |
| `description` | `TEXT` | nullable | ATT&CK technique description |
| `platforms` | `TEXT[]` | nullable | Applicable platforms (e.g., `Windows`, `Linux`, `macOS`) |
| `data_sources` | `TEXT[]` | nullable | ATT&CK data source references |
| `url` | `TEXT` | nullable | MITRE ATT&CK Navigator URL |
| `stix_id` | `VARCHAR(128)` | nullable | STIX object identifier for feed sync |
| `is_active` | `BOOLEAN` | `NN, DEFAULT true` | Whether technique is current in ATT&CK |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last sync from MITRE feed |

**Primary Key:** `id`  
**Unique Keys:** `technique_id`  
**Indexes:** `idx_mitre_tactic` (B-tree), `idx_mitre_parent_technique_id` (B-tree)

---

#### 6.31 `detection.incident_mitre_mappings`

**Purpose:** Associates an incident with one or more MITRE ATT&CK techniques as identified during investigation.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `incident_id` | `UUID` | `FK → incidents.id ON DELETE CASCADE, NN` | Incident reference |
| `technique_id` | `UUID` | `FK → mitre_techniques.id ON DELETE CASCADE, NN` | MITRE technique reference |
| `confidence` | `SMALLINT` | `NN, DEFAULT 70` | Analyst/AI confidence in this mapping (0–100) |
| `is_ai_suggested` | `BOOLEAN` | `NN, DEFAULT false` | True if AI Analyst suggested this mapping |
| `is_confirmed` | `BOOLEAN` | `NN, DEFAULT false` | True if an analyst has explicitly confirmed it |
| `mapped_by` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | User who mapped it (NULL = AI) |
| `mapped_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Mapping timestamp |

**Primary Key:** `(incident_id, technique_id)` — composite

---

#### 6.32 `detection.event_mitre_mappings`

**Purpose:** Machine-tagged MITRE technique associations at the individual event level, added by the detection pipeline or AI Analyst.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `event_id` | `UUID` | `NN` | Security event ID |
| `event_time` | `TIMESTAMPTZ` | `NN` | Event timestamp (needed for hypertable reference) |
| `technique_id` | `UUID` | `FK → mitre_techniques.id ON DELETE CASCADE, NN` | MITRE technique |
| `confidence` | `SMALLINT` | `NN, DEFAULT 60` | Detection confidence (0–100) |
| `tagged_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | When the tag was applied |

**Primary Key:** `(event_id, event_time, technique_id)` — composite

---

#### 6.33 `detection.cves`

**Purpose:** Local NVD-synced CVE reference database. Synced by Celery Beat on a daily schedule.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `cve_id` | `VARCHAR(32)` | `UQ, NN` | CVE identifier, e.g., `CVE-2024-12345` |
| `description` | `TEXT` | nullable | CVE description from NVD |
| `cvss_v3_score` | `NUMERIC(4,1)` | nullable | CVSS v3 base score (0.0–10.0) |
| `cvss_v3_vector` | `VARCHAR(128)` | nullable | CVSS v3 vector string |
| `cvss_v2_score` | `NUMERIC(4,1)` | nullable | CVSS v2 base score (legacy) |
| `severity` | `VARCHAR(16)` | nullable | `critical`, `high`, `medium`, `low`, `none` |
| `cwe_ids` | `TEXT[]` | nullable | Associated CWE identifiers |
| `affected_products` | `JSONB` | nullable | CPE-based affected product list |
| `exploit_available` | `BOOLEAN` | `NN, DEFAULT false` | Whether a public exploit is known |
| `exploit_maturity` | `VARCHAR(32)` | nullable | `proof_of_concept`, `weaponized`, `in_the_wild` |
| `patch_available` | `BOOLEAN` | `NN, DEFAULT false` | Whether a vendor patch exists |
| `references` | `JSONB` | nullable | Reference URLs and descriptions |
| `published_at` | `TIMESTAMPTZ` | nullable | NVD publication date |
| `last_modified_at` | `TIMESTAMPTZ` | nullable | NVD last modification date |
| `synced_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last sync from NVD |

**Primary Key:** `id`  
**Unique Keys:** `cve_id`  
**Indexes:** `idx_cves_cvss_v3_score` (B-tree), `idx_cves_severity` (B-tree), `idx_cves_exploit_available` (partial WHERE `exploit_available = true`), `idx_cves_affected_products_gin` (GIN on `affected_products`)

---

#### 6.34 `detection.vulnerability_scans`

**Purpose:** Tracks scan job lifecycle (scheduled and on-demand). Each scan is a Celery task; this record tracks its status and results summary.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `scan_type` | `VARCHAR(32)` | `NN` | `scheduled`, `on_demand`, `authenticated`, `unauthenticated` |
| `target_scope` | `JSONB` | `NN` | Scan target definition: IP ranges, asset IDs, or building scope |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'queued'` | `queued`, `running`, `completed`, `failed`, `cancelled` |
| `celery_task_id` | `VARCHAR(128)` | nullable | Celery task identifier for job tracking |
| `initiated_by` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | User who triggered the scan |
| `started_at` | `TIMESTAMPTZ` | nullable | Scan start timestamp |
| `completed_at` | `TIMESTAMPTZ` | nullable | Scan completion timestamp |
| `assets_scanned` | `INTEGER` | nullable | Count of assets scanned |
| `findings_count` | `INTEGER` | nullable | Total vulnerabilities found |
| `critical_count` | `SMALLINT` | nullable | Critical severity findings |
| `high_count` | `SMALLINT` | nullable | High severity findings |
| `error_message` | `TEXT` | nullable | Error details if scan failed |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_vulnerability_scans_organization_id` (B-tree), `idx_vulnerability_scans_status` (B-tree)

---

#### 6.35 `detection.vulnerabilities`

**Purpose:** Individual vulnerability findings on specific assets, linking to CVE records. Each finding has a lifecycle status from discovery through remediation.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `asset_id` | `UUID` | `FK → assets.id ON DELETE CASCADE, NN` | Affected asset |
| `cve_id` | `UUID` | `FK → cves.id ON DELETE SET NULL` | Referenced CVE |
| `scan_id` | `UUID` | `FK → vulnerability_scans.id ON DELETE SET NULL` | Discovery scan |
| `title` | `VARCHAR(512)` | `NN` | Vulnerability title |
| `description` | `TEXT` | nullable | Finding-specific description |
| `severity` | `VARCHAR(16)` | `NN` | `critical`, `high`, `medium`, `low`, `info` |
| `cvss_score` | `NUMERIC(4,1)` | nullable | Score at time of finding (may differ from NVD if CVE updated) |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'open'` | `open`, `in_remediation`, `patched`, `risk_accepted`, `false_positive`, `not_applicable` |
| `remediation_owner` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Assigned remediation owner |
| `due_date` | `DATE` | nullable | Remediation target date |
| `affected_component` | `VARCHAR(255)` | nullable | Specific component/package/service affected |
| `affected_version` | `VARCHAR(64)` | nullable | Vulnerable version string |
| `fix_version` | `VARCHAR(64)` | nullable | Version that resolves the finding |
| `remediation_notes` | `TEXT` | nullable | Analyst remediation guidance |
| `first_seen_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | When this finding was first identified |
| `last_seen_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Most recent scan confirming finding |
| `resolved_at` | `TIMESTAMPTZ` | nullable | When the finding was resolved |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Unique Keys:** `(asset_id, cve_id, affected_component)` — prevents duplicate findings for the same asset/CVE/component combination  
**Indexes:** `idx_vulnerabilities_asset_id` (B-tree), `idx_vulnerabilities_cve_id` (B-tree), `idx_vulnerabilities_severity_status` (B-tree, composite), `idx_vulnerabilities_open` (partial WHERE `status = 'open'`), `idx_vulnerabilities_remediation_owner` (B-tree)  
**Check Constraint:** `cvss_score BETWEEN 0 AND 10`

---

#### 6.36 `detection.network_flows` *(TimescaleDB Hypertable)*

**Purpose:** Aggregated network flow records (not full packet capture — aggregated per SDD FR-NET-2). Powers the Network Visualization timeline scrubber and traffic anomaly detection.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `time` | `TIMESTAMPTZ` | `NN` | Flow start timestamp |
| `source_asset_id` | `UUID` | `FK → assets.id ON DELETE SET NULL` | Source device |
| `destination_asset_id` | `UUID` | `FK → assets.id ON DELETE SET NULL` | Destination device |
| `source_ip` | `INET` | `NN` | Source IP |
| `destination_ip` | `INET` | `NN` | Destination IP |
| `source_port` | `INTEGER` | nullable | Source port |
| `destination_port` | `INTEGER` | nullable | Destination port |
| `protocol` | `VARCHAR(16)` | nullable | Transport protocol |
| `bytes_sent` | `BIGINT` | `NN, DEFAULT 0` | Bytes sent in this window |
| `bytes_received` | `BIGINT` | `NN, DEFAULT 0` | Bytes received |
| `packet_count` | `INTEGER` | `NN, DEFAULT 0` | Packet count |
| `is_anomalous` | `BOOLEAN` | `NN, DEFAULT false` | ML-flagged as anomalous flow |
| `anomaly_score` | `NUMERIC(5,2)` | nullable | Anomaly detection score (0–100) |
| `duration_ms` | `INTEGER` | nullable | Flow duration in milliseconds |

**Primary Key:** `(time, source_ip, destination_ip, destination_port)`  
**Hypertable Partition:** by `time`, 1-hour chunks  
**Retention:** 30 days raw; continuous aggregates (hourly per-pair volume) retained 180 days

---

### Schema: `ai`

---

#### 6.37 `ai.ai_conversations`

**Purpose:** AI Analyst conversation threads. A conversation is either contextually linked to an incident or free-standing (analyst asking general questions). Preserves the full session for audit and model improvement.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `user_id` | `UUID` | `FK → identity.users.id ON DELETE CASCADE, NN` | Conversation owner |
| `incident_id` | `UUID` | `FK → detection.incidents.id ON DELETE SET NULL` | Optional incident context |
| `alert_id` | `UUID` | `FK → detection.alerts.id ON DELETE SET NULL` | Optional alert context |
| `title` | `VARCHAR(512)` | nullable | Conversation title (auto-generated from first message) |
| `context_type` | `VARCHAR(32)` | `NN, DEFAULT 'free'` | `incident`, `alert`, `asset`, `hunting`, `free` |
| `context_object_id` | `UUID` | nullable | ID of the primary context object (incident, asset, etc.) |
| `model_provider` | `VARCHAR(32)` | nullable | LLM provider used: `openai`, `anthropic`, `ollama`, etc. |
| `model_name` | `VARCHAR(64)` | nullable | Specific model name/version |
| `message_count` | `INTEGER` | `NN, DEFAULT 0` | Denormalized message count |
| `is_archived` | `BOOLEAN` | `NN, DEFAULT false` | Archived conversations hidden from active list |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last message timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_ai_conversations_user_id` (B-tree), `idx_ai_conversations_incident_id` (B-tree)

---

#### 6.38 `ai.ai_messages`

**Purpose:** Individual messages within an AI conversation. Stores both the analyst's prompt and the AI's response, along with source citations and confidence metadata.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `conversation_id` | `UUID` | `FK → ai_conversations.id ON DELETE CASCADE, NN` | Parent conversation |
| `role` | `VARCHAR(16)` | `NN` | `user`, `assistant`, `system` |
| `content` | `TEXT` | `NN` | Message content |
| `content_type` | `VARCHAR(32)` | `NN, DEFAULT 'text'` | `text`, `markdown`, `structured_json` |
| `sources` | `JSONB` | nullable | Array of cited source objects (event IDs, asset IDs, IOC IDs etc.) used for grounding |
| `confidence` | `SMALLINT` | nullable | AI confidence in this response (0–100) |
| `is_low_confidence` | `BOOLEAN` | `NN, DEFAULT false` | True if AI flagged limited data |
| `mitre_suggestions` | `JSONB` | nullable | Suggested MITRE mappings from this response |
| `feedback` | `VARCHAR(16)` | nullable | Analyst feedback: `thumbs_up`, `thumbs_down` |
| `feedback_note` | `TEXT` | nullable | Analyst feedback text |
| `tokens_prompt` | `INTEGER` | nullable | Token count for the prompt |
| `tokens_completion` | `INTEGER` | nullable | Token count for the completion |
| `latency_ms` | `INTEGER` | nullable | Response latency in milliseconds |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Message timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_ai_messages_conversation_id` (B-tree)

---

#### 6.39 `ai.ai_reports`

**Purpose:** AI-generated draft reports before analyst review and export. Paired with a `reporting.reports` record once the analyst finalizes.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `conversation_id` | `UUID` | `FK → ai_conversations.id ON DELETE SET NULL` | Source conversation |
| `report_id` | `UUID` | `FK → reporting.reports.id ON DELETE SET NULL` | Linked finalized report |
| `report_type` | `VARCHAR(64)` | `NN` | `executive_summary`, `incident_postmortem`, `vulnerability_posture`, `threat_hunt` |
| `draft_content` | `TEXT` | `NN` | AI-drafted report content (Markdown) |
| `generation_context` | `JSONB` | nullable | Parameters used for generation (date range, incident IDs, etc.) |
| `model_provider` | `VARCHAR(32)` | nullable | LLM provider |
| `model_name` | `VARCHAR(64)` | nullable | Model used |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'draft'` | `generating`, `draft`, `reviewed`, `exported` |
| `generated_at` | `TIMESTAMPTZ` | nullable | Generation completion timestamp |
| `celery_task_id` | `VARCHAR(128)` | nullable | Async generation task ID |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |

**Primary Key:** `id`

---

### Schema: `reporting`

---

#### 6.40 `reporting.reports`

**Purpose:** Finalized reports (AI-assisted or manually authored). Tracks draft/final lifecycle and export state.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `author_id` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Report author |
| `title` | `VARCHAR(512)` | `NN` | Report title |
| `report_type` | `VARCHAR(64)` | `NN` | `executive_summary`, `incident_postmortem`, `vulnerability_posture`, `threat_hunt`, `custom` |
| `status` | `VARCHAR(32)` | `NN, DEFAULT 'draft'` | `draft`, `in_review`, `final`, `exported`, `archived` |
| `period_start` | `DATE` | nullable | Reporting period start |
| `period_end` | `DATE` | nullable | Reporting period end |
| `incident_ids` | `UUID[]` | nullable | Incidents covered in this report |
| `export_url` | `TEXT` | nullable | URL to exported PDF artifact |
| `exported_at` | `TIMESTAMPTZ` | nullable | Export timestamp |
| `export_format` | `VARCHAR(16)` | nullable | `pdf`, `docx` |
| `version` | `INTEGER` | `NN, DEFAULT 1` | Report version number |
| `is_ai_assisted` | `BOOLEAN` | `NN, DEFAULT false` | Whether AI Analyst drafted this report |
| `ai_report_id` | `UUID` | `FK → ai.ai_reports.id ON DELETE SET NULL` | Source AI draft |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Indexes:** `idx_reports_organization_id` (B-tree), `idx_reports_author_id` (B-tree), `idx_reports_status` (B-tree)

---

#### 6.41 `reporting.report_sections`

**Purpose:** Individual sections within a report, each independently editable and AI-draftable.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `report_id` | `UUID` | `FK → reports.id ON DELETE CASCADE, NN` | Parent report |
| `section_type` | `VARCHAR(64)` | `NN` | `executive_summary`, `timeline`, `findings`, `recommendations`, `mitre_coverage`, `custom` |
| `title` | `VARCHAR(255)` | `NN` | Section title |
| `content` | `TEXT` | nullable | Section content (Markdown) |
| `order_index` | `SMALLINT` | `NN` | Display order within report |
| `is_ai_drafted` | `BOOLEAN` | `NN, DEFAULT false` | Whether AI drafted this section |
| `widget_config` | `JSONB` | nullable | Embedded chart/widget configuration |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Unique Keys:** `(report_id, order_index)`

---

### Schema: `system`

---

#### 6.42 `system.notifications`

**Purpose:** User-facing in-app notifications. Drives the notification bell/drawer (Design Bible §25). Separate from email/webhook delivery, which is handled by Celery workers.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `user_id` | `UUID` | `FK → identity.users.id ON DELETE CASCADE, NN` | Recipient user |
| `title` | `VARCHAR(512)` | `NN` | Notification headline |
| `message` | `TEXT` | nullable | Full notification message |
| `notification_type` | `VARCHAR(64)` | `NN` | `alert_created`, `incident_assigned`, `scan_complete`, `report_ready`, `system_warning` |
| `severity` | `VARCHAR(16)` | nullable | `critical`, `high`, `medium`, `low`, `info` |
| `source_module` | `VARCHAR(32)` | nullable | Which module generated this notification |
| `deep_link_path` | `VARCHAR(512)` | nullable | Frontend route to navigate to on click |
| `deep_link_object_id` | `UUID` | nullable | ID of the linked object (alert, incident, report, etc.) |
| `is_read` | `BOOLEAN` | `NN, DEFAULT false` | Whether the user has read this notification |
| `read_at` | `TIMESTAMPTZ` | nullable | When notification was marked read |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Notification creation timestamp |
| `expires_at` | `TIMESTAMPTZ` | nullable | Optional notification TTL |

**Primary Key:** `id`  
**Indexes:** `idx_notifications_user_id_is_read` (B-tree, composite), `idx_notifications_created_at` (B-tree), `idx_notifications_unread` (partial WHERE `is_read = false`)

---

#### 6.43 `system.system_settings`

**Purpose:** Key-value store for application-wide configuration that operators can adjust without a deployment. Detection thresholds, notification channels, integration endpoints, UI defaults.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id ON DELETE CASCADE, NN` | Owning organization |
| `key` | `VARCHAR(255)` | `NN` | Setting key (namespaced: `detection.alert_threshold`, `ai.provider`) |
| `value` | `JSONB` | `NN` | Setting value (JSONB supports strings, numbers, booleans, arrays) |
| `description` | `TEXT` | nullable | Setting documentation |
| `is_secret` | `BOOLEAN` | `NN, DEFAULT false` | Whether value contains sensitive data (excluded from UI display) |
| `updated_by` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Last editor |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Unique Keys:** `(organization_id, key)`

---

#### 6.44 `system.threat_intel_feeds`

**Purpose:** Configuration registry for external threat intelligence feed sources. Feed health and sync status are tracked here.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `name` | `VARCHAR(128)` | `NN` | Feed display name |
| `feed_type` | `VARCHAR(32)` | `NN` | `stix_taxii`, `misp`, `csv`, `json_api`, `manual` |
| `source_url` | `TEXT` | nullable | Feed endpoint URL |
| `api_key_reference` | `VARCHAR(128)` | nullable | Reference to API key in secrets manager |
| `polling_interval_seconds` | `INTEGER` | `NN, DEFAULT 3600` | How often to poll for updates |
| `is_active` | `BOOLEAN` | `NN, DEFAULT true` | Whether this feed is currently syncing |
| `last_sync_at` | `TIMESTAMPTZ` | nullable | Most recent successful sync |
| `last_sync_status` | `VARCHAR(32)` | nullable | `success`, `partial`, `failed` |
| `last_sync_count` | `INTEGER` | nullable | IOC count from last sync |
| `error_message` | `TEXT` | nullable | Last sync error message |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`

---

### Schema: `plugins`

---

#### 6.45 `plugins.plugin_registry`

**Purpose:** Registry of installed integration plugins. In V1, covers native integrations (SIEM connectors, EDR agents, ticketing systems). Extensible to a marketplace model in V3.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `organization_id` | `UUID` | `FK → twin.organizations.id, NN` | Owning organization |
| `name` | `VARCHAR(128)` | `NN` | Plugin name |
| `slug` | `VARCHAR(64)` | `NN` | URL-safe machine identifier |
| `version` | `VARCHAR(32)` | `NN` | Plugin version |
| `plugin_type` | `VARCHAR(64)` | `NN` | `data_source`, `ticketing`, `notification`, `scanner`, `siem_connector`, `edr_connector` |
| `vendor` | `VARCHAR(128)` | nullable | Plugin vendor name |
| `description` | `TEXT` | nullable | Plugin description |
| `config_schema` | `JSONB` | nullable | JSON Schema definition of required plugin configuration |
| `config` | `JSONB` | nullable | Encrypted plugin configuration (non-secret portion) |
| `is_active` | `BOOLEAN` | `NN, DEFAULT false` | Whether plugin is currently active |
| `health_status` | `VARCHAR(32)` | `NN, DEFAULT 'unknown'` | `healthy`, `degraded`, `down`, `unknown` |
| `last_health_check_at` | `TIMESTAMPTZ` | nullable | Last health check timestamp |
| `installed_by` | `UUID` | `FK → identity.users.id ON DELETE SET NULL` | Installing administrator |
| `installed_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Installation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |

**Primary Key:** `id`  
**Unique Keys:** `(organization_id, slug)`

---

#### 6.46 `plugins.plugin_data`

**Purpose:** Flexible storage for plugin-specific runtime data that doesn't fit the core schema. Allows plugins to persist state without requiring schema migrations.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Surrogate primary key |
| `plugin_id` | `UUID` | `FK → plugin_registry.id ON DELETE CASCADE, NN` | Owning plugin |
| `entity_type` | `VARCHAR(64)` | `NN` | Entity type this data relates to (e.g., `asset`, `incident`) |
| `entity_id` | `UUID` | nullable | Related entity ID |
| `data_key` | `VARCHAR(128)` | `NN` | Data identifier within plugin namespace |
| `data_value` | `JSONB` | `NN` | Stored data |
| `created_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Last update timestamp |
| `expires_at` | `TIMESTAMPTZ` | nullable | Optional TTL for transient plugin data |

**Primary Key:** `id`  
**Unique Keys:** `(plugin_id, entity_type, entity_id, data_key)`  
**Indexes:** `idx_plugin_data_plugin_id_entity` (B-tree, composite)

---

### Schema: `audit`

---

#### 6.47 `audit.audit_log`

**Purpose:** Immutable, hash-chained record of every privileged action in the system (SDD §34, §35). Written by every bounded context. Never updated or deleted. Each row's `row_hash` is computed from the previous row's hash plus this row's content, making tampering detectable.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PK, NN` | Record identifier |
| `sequence_number` | `BIGSERIAL` | `UQ, NN` | Monotonically increasing sequence (for hash chain ordering) |
| `organization_id` | `UUID` | `NN` | Organization context |
| `actor_id` | `UUID` | nullable | User who performed the action (NULL = system) |
| `actor_email` | `VARCHAR(320)` | nullable | Denormalized actor email at time of action |
| `actor_role` | `VARCHAR(64)` | nullable | Actor's highest role at time of action |
| `action` | `VARCHAR(128)` | `NN` | Action code (e.g., `incident.created`, `user.role_assigned`, `scan.triggered`) |
| `resource_type` | `VARCHAR(64)` | nullable | Affected resource type (e.g., `incident`, `user`, `asset`) |
| `resource_id` | `UUID` | nullable | Affected resource ID |
| `resource_name` | `VARCHAR(255)` | nullable | Denormalized resource name at time of action |
| `before_state` | `JSONB` | nullable | State snapshot before the action (for mutations) |
| `after_state` | `JSONB` | nullable | State snapshot after the action |
| `ip_address` | `INET` | nullable | Client IP address |
| `user_agent` | `TEXT` | nullable | Client user-agent string |
| `session_id` | `UUID` | nullable | Session ID (not FK — sessions can be deleted) |
| `request_id` | `VARCHAR(128)` | nullable | Correlation ID from the request pipeline |
| `outcome` | `VARCHAR(16)` | `NN, DEFAULT 'success'` | `success`, `failure`, `blocked` |
| `failure_reason` | `TEXT` | nullable | Reason for failure/block |
| `metadata` | `JSONB` | nullable | Additional context specific to the action type |
| `prev_row_hash` | `VARCHAR(128)` | nullable | SHA-256 hash of the previous row (NULL for first row) |
| `row_hash` | `VARCHAR(128)` | `NN` | SHA-256 hash of this row's content + prev_row_hash |
| `occurred_at` | `TIMESTAMPTZ` | `NN, DEFAULT now()` | Action timestamp |

**Primary Key:** `id`  
**Unique Keys:** `sequence_number`  
**Indexes:** `idx_audit_log_organization_id_occurred_at` (B-tree, composite), `idx_audit_log_actor_id` (B-tree), `idx_audit_log_resource_type_id` (B-tree, composite), `idx_audit_log_action` (B-tree)  
**Immutability:** No `UPDATE` or `DELETE` privilege granted to the application DB role. An append-only policy enforced at the PostgreSQL role level. Periodic hash-chain verification can be run as a Celery job to detect tampering.

**Example Record:**
```
sequence_number:  4291
actor_email:      "alice.chen@acmecorp.com"
actor_role:       "incident_responder"
action:           "incident.status_changed"
resource_type:    "incident"
resource_id:      "d4e5f6a7-..."
before_state:     {"status": "open"}
after_state:      {"status": "contained"}
ip_address:       "10.0.1.42"
outcome:          "success"
occurred_at:      "2026-07-08T14:22:05Z"
row_hash:         "a3f9c2d1..."
```

---

## 7. TimescaleDB Design

### 7.1 Hypertables

TimescaleDB hypertables replace plain PostgreSQL tables for high-frequency time-series data. The following tables are designated as hypertables:

| Table | Time Column | Chunk Interval | Rationale |
|---|---|---|---|
| `twin.object_telemetry` | `time` | 1 day | Device metric streams; queries typically span hours |
| `twin.environmental_readings` | `time` | 1 day | Sensor data; low to medium frequency |
| `twin.device_health` | `time` | 1 hour | Health snapshots; moderate frequency |
| `detection.security_events` | `time` | 1 day | 5M events/day — the highest-volume table |
| `detection.network_flows` | `time` | 1 hour | Flow aggregates; high frequency during incidents |

**Chunk creation command pattern (not implementation, for architect reference):**

Each hypertable is created by converting an existing table with `SELECT create_hypertable(table_name, time_column_name, chunk_time_interval)`. Chunk intervals are chosen to ensure each chunk holds approximately 500MB–2GB of uncompressed data for optimum compression and query plan performance.

### 7.2 Compression Policies

Columnar compression is enabled on all hypertables after a configurable "recent data" window. Compression ratios of 90–95% are typical for telemetry data with repeated metric names and limited cardinality.

| Table | Compression After | Target Ratio | Segment By | Order By |
|---|---|---|---|---|
| `object_telemetry` | 7 days | ~92% | `object_id` | `time DESC` |
| `environmental_readings` | 7 days | ~90% | `room_id` | `time DESC` |
| `device_health` | 3 days | ~88% | `object_id` | `time DESC` |
| `security_events` | 3 days | ~85% | `source_asset_id`, `severity` | `time DESC` |
| `network_flows` | 1 day | ~88% | `source_ip`, `destination_ip` | `time DESC` |

`SEGMENT BY` is chosen on the most common query filter (e.g., filter by `object_id` for device telemetry, filter by `severity` for events). This allows the decompressor to skip segments that don't match the query filter, dramatically reducing I/O.

### 7.3 Retention Policies

Automated chunk-drop policies remove old data without manual DBA intervention. All raw data is archived to cold storage before deletion.

| Table | Raw Retention | Action After Expiry |
|---|---|---|
| `object_telemetry` | 90 days | Chunk dropped (aggregates available indefinitely) |
| `environmental_readings` | 180 days | Chunk dropped |
| `device_health` | 365 days | Chunk dropped |
| `security_events` | 90 days | Chunk dropped (compliance aggregates retained) |
| `network_flows` | 30 days | Chunk dropped (hourly aggregates retained 180 days) |

### 7.4 Continuous Aggregates

Continuous aggregates pre-compute commonly queried rollups server-side, eliminating expensive full-scan aggregations from the application layer. They are maintained automatically as new data arrives.

| Aggregate Name | Source Table | Bucket | Computed Metrics | Use Case |
|---|---|---|---|---|
| `cagg_events_hourly` | `security_events` | 1 hour | count, max/avg risk_score, count by severity, count by event_type | Dashboard KPI: alerts/24h widget |
| `cagg_events_daily` | `security_events` | 1 day | Same as hourly + count by source | Long-term trend charts in Reports |
| `cagg_telemetry_5min` | `object_telemetry` | 5 minutes | avg/min/max per metric per object | Device Details sparkline charts |
| `cagg_telemetry_hourly` | `object_telemetry` | 1 hour | avg/min/max per metric per object | Telemetry history tab (last 7 days) |
| `cagg_flows_hourly` | `network_flows` | 1 hour | sum bytes, count packets, count anomalous | Network graph timeline scrubber |
| `cagg_vuln_daily` | (from vulnerabilities + cves joins) | 1 day | count by severity/status | Vulnerability posture dashboard |

Continuous aggregates are created with `WITH NO DATA` initially and refreshed by Celery workers on a schedule, not blocking the ingestion pipeline.

### 7.5 Telemetry Ingestion Strategy

The ingestion pipeline follows this path to maximize throughput:

1. **Batch inserts** — telemetry agents batch readings into configurable windows (default: 1-second or 100-sample windows) before submitting to the API. Single-row inserts are rejected for bulk telemetry.
2. **COPY vs. INSERT** — the ingestion endpoint uses PostgreSQL `COPY` protocol for bulk batches (fastest supported method) rather than `INSERT INTO ... VALUES`.
3. **Hypertable chunk affinity** — TimescaleDB automatically routes each batch to the correct chunk based on the `time` value; application code does not need to be aware of partitioning.
4. **Redis buffer for burst ingestion** — during alert storms, the ingestion API places events into a Redis stream. A dedicated Celery consumer drains the stream to PostgreSQL asynchronously, preventing database connection exhaustion during peak load.

---

## 8. Redis Design

Redis 7.x is the volatile high-throughput layer. It is never the source of truth for persistent data — it accelerates reads and manages ephemeral state.

### 8.1 Key Namespace Schema

All Redis keys follow a strict namespace convention to prevent collisions:

```
sentinel:{organization_id}:{namespace}:{identifier}
```

| Namespace | Key Pattern | Data Type | Purpose |
|---|---|---|---|
| `session` | `sentinel:{org}:session:{session_id}` | Hash | Active session data (user_id, roles, scope, last_seen) |
| `ws_ticket` | `sentinel:{org}:ws_ticket:{ticket_id}` | String | Short-lived WebSocket authentication ticket (30s TTL) |
| `cache:asset` | `sentinel:{org}:cache:asset:{asset_id}` | Hash | Asset record cache |
| `cache:assets_list` | `sentinel:{org}:cache:assets_list:{hash}` | String (JSON) | Paginated asset list cache |
| `cache:cve` | `sentinel:{org}:cache:cve:{cve_id}` | String (JSON) | CVE detail cache |
| `cache:dashboard` | `sentinel:{org}:cache:dashboard:{user_id}` | String (JSON) | Dashboard KPI cache |
| `rate:login` | `sentinel:global:rate:login:{ip}` | String (counter) | Login rate limiter |
| `rate:api` | `sentinel:{org}:rate:api:{user_id}` | String (counter) | API rate limiter |
| `ws:connections` | `sentinel:{org}:ws:conn:{topic}` | Set | Active WS connection IDs per topic |
| `twin:delta` | `sentinel:{org}:twin:delta:{building_id}` | Stream | Real-time twin state delta stream |
| `alert:feed` | `sentinel:{org}:alert:feed` | Stream | Live alert feed stream |
| `job:status` | `sentinel:{org}:job:{celery_task_id}` | Hash | Celery job status for polling |

### 8.2 Caching Strategy

| Cached Resource | TTL | Invalidation Trigger | Rationale |
|---|---|---|---|
| Session data | 15 minutes (rolling) | Logout, revocation | Avoids DB hit on every authenticated request |
| WS ticket | 30 seconds | Single use | Prevents ticket replay |
| Asset record | 5 minutes | Asset `PUT`/`PATCH` | Asset inventory is read-heavy; frequently queried by dashboard and twin |
| Asset list pages | 2 minutes | Any asset mutation in the org | Paginated lists read frequently; short TTL acceptable for near-real-time freshness |
| CVE detail | 24 hours | CVE sync job | CVE data changes rarely; long TTL is appropriate |
| Dashboard KPIs | 30 seconds | Alert `INSERT`, new incident | Dashboard data is "near-real-time" by design; 30s stale is acceptable |
| MITRE technique list | 1 hour | ATT&CK sync job | Reference data; stable |

### 8.3 Session Storage

Sessions are stored in Redis Hashes alongside the PostgreSQL `sessions` record. Redis provides fast lookup for every authenticated request; PostgreSQL is the authoritative record for audit and revocation.

Session Hash fields: `user_id`, `session_id`, `roles` (JSON array), `building_scope` (JSON array), `org_id`, `created_at`, `expires_at`.

On token refresh: the Redis session is updated atomically with the new `last_seen_at`. If the Redis session is missing (evicted), the API falls back to PostgreSQL and re-populates Redis.

### 8.4 Pub/Sub Design (WebSocket Fan-Out)

Redis Pub/Sub channels enable stateless horizontal API scaling (SDD §22, §38). Any API instance can publish; all instances subscribing to the matching channel deliver to their locally-held WebSocket connections.

| Channel Pattern | Publisher | Subscribers | Payload |
|---|---|---|---|
| `sentinel:{org}:alerts:*` | Ingestion API (on alert creation) | All API instances | Alert created/updated message envelope |
| `sentinel:{org}:twin:{building_id}` | Ingestion API (on telemetry status change) | API instances with building-scoped WS connections | Twin object status delta |
| `sentinel:{org}:incidents:{incident_id}` | Any incident mutation endpoint | API instances holding that incident's WS subscribers | Incident updated message |
| `sentinel:{org}:jobs:{task_id}` | Celery worker (on job completion) | API instance holding the requesting user's WS | Job completion notification |

### 8.5 Rate Limiting

Rate limiting uses the **sliding window counter** pattern implemented with Redis atomic increment + expire operations.

| Endpoint Category | Limit | Window | Key |
|---|---|---|---|
| `POST /auth/login` | 10 attempts | 15 minutes | Per IP address |
| `POST /auth/refresh` | 60 requests | 1 minute | Per user ID |
| General API endpoints | 600 requests | 1 minute | Per user ID |
| AI Analyst endpoints | 30 requests | 1 minute | Per user ID |
| Report generation | 5 requests | 10 minutes | Per user ID |
| Telemetry ingestion | 10,000 samples | 1 minute | Per API key |

Rate limit headers (`X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`) are included on every response.

### 8.6 TTL Strategy Summary

| Data Type | TTL | Justification |
|---|---|---|
| Sessions | 15 min (rolling) | JWT access token lifetime |
| WS tickets | 30 seconds | Single-use authentication |
| Dashboard cache | 30 seconds | Near-real-time UX requirement |
| Asset cache | 5 minutes | Acceptable stale window for SOC use |
| CVE cache | 24 hours | Reference data, low mutation rate |
| Rate limit counters | Window duration | Auto-expire with the window |
| Job status | 30 minutes | Long enough for UI polling |
| Twin delta stream | 1 hour | In-memory buffer; persisted in DB |

---

## 9. Indexing Strategy

### 9.1 Index Design Principles

1. **Index to answer queries, not entities** — indexes are chosen based on the dashboard filter patterns, API query parameters, and WS message routing in the SDD, not based on which columns "look important."
2. **Partial indexes over full indexes** — when queries are consistently filtered by a common condition (`status = 'open'`, `deleted_at IS NULL`), a partial index covering only that subset is smaller, faster, and cheaper to maintain than a full-column index.
3. **Composite index column order matters** — the highest-selectivity or most-frequently-filtered column goes first. For time-series queries (`WHERE object_id = X AND time > Y`), the non-time column goes first to maximize chunk exclusion effectiveness.
4. **GIN indexes for arrays and JSONB** — `TEXT[]`, `INET[]`, and `JSONB` columns used in containment or key-existence queries require GIN indexes to avoid full table scans.
5. **Covering indexes** — for the highest-frequency queries (dashboard alert feed, twin status polling), covering indexes that include all selected columns avoid heap fetches entirely.

### 9.2 Primary Indexes

All UUID primary keys have a default B-tree index. All unique constraints create implicit unique B-tree indexes.

### 9.3 Critical Composite Indexes

| Table | Index Name | Columns | Type | Purpose |
|---|---|---|---|---|
| `security_events` | `idx_sec_events_asset_time` | `(source_asset_id, time DESC)` | B-tree | Per-asset event history queries |
| `security_events` | `idx_sec_events_severity_time` | `(severity, time DESC)` | B-tree | Dashboard severity-filtered feed |
| `alerts` | `idx_alerts_org_status_sev` | `(organization_id, status, severity)` | B-tree | Dashboard alert queue |
| `alerts` | `idx_alerts_org_created` | `(organization_id, created_at DESC)` | B-tree | Live alert feed ordering |
| `object_telemetry` | `idx_telemetry_obj_time` | `(object_id, time DESC)` | B-tree | Device telemetry history |
| `incidents` | `idx_incidents_org_status` | `(organization_id, status, severity)` | B-tree | Incident queue |
| `vulnerabilities` | `idx_vuln_asset_status` | `(asset_id, status)` | B-tree | Per-asset vulnerability list |
| `audit_log` | `idx_audit_org_time` | `(organization_id, occurred_at DESC)` | B-tree | Audit log queries |
| `audit_log` | `idx_audit_actor_action` | `(actor_id, action)` | B-tree | Per-user action history |

### 9.4 Partial Indexes

| Table | Index Name | Filter Condition | Columns | Benefit |
|---|---|---|---|---|
| `alerts` | `idx_alerts_open` | `WHERE status = 'open'` | `(organization_id, severity, created_at)` | Dashboard live alert feed |
| `assets` | `idx_assets_active` | `WHERE deleted_at IS NULL` | `(organization_id, risk_score DESC)` | Top risk assets widget |
| `users` | `idx_users_active` | `WHERE deleted_at IS NULL AND is_active = true` | `email` | Login lookup |
| `twin_objects` | `idx_objects_alerted` | `WHERE has_active_alert = true` | `(room_id, alert_severity)` | Twin heatmap: rooms with alerts |
| `iocs` | `idx_iocs_active` | `WHERE is_active = true AND (expires_at IS NULL OR expires_at > now())` | `(ioc_type, value_hash)` | IOC matching pipeline |
| `refresh_tokens` | `idx_rt_valid` | `WHERE revoked_at IS NULL AND used_at IS NULL` | `(user_id, expires_at)` | Token validation |
| `vulnerabilities` | `idx_vuln_open` | `WHERE status = 'open'` | `(asset_id, severity)` | Open vulnerability count |

### 9.5 GIN Indexes

| Table | Column | Purpose |
|---|---|---|
| `assets` | `ip_addresses` | Reverse lookup: which asset has this IP? |
| `assets` | `tags` | Tag-based asset filtering |
| `assets` | `metadata` | JSONB key/value search |
| `twin_objects` | `metadata` | Type-specific attribute queries |
| `iocs` | (none — value_hash B-tree preferred) | — |
| `cves` | `affected_products` | "Which CVEs affect product X?" |
| `security_events` (enrichment) | `enrichment` | Enrichment pipeline output search |

### 9.6 Index Maintenance

- Indexes are analyzed via `pg_stat_user_indexes` monthly to identify unused indexes (never scanned) for removal.
- `REINDEX CONCURRENTLY` is scheduled quarterly for high-write indexes (`security_events`, `object_telemetry`) to prevent index bloat.
- `pg_stat_statements` is used to identify sequential scans on large tables that indicate missing indexes.

---

## 10. Constraints

### 10.1 Check Constraints

Check constraints are defined at the column level and enforced by PostgreSQL on every write, regardless of which application code path executes the insert or update.

| Table | Constraint Name | Condition | Rationale |
|---|---|---|---|
| `twin_objects` | `chk_health_score` | `health_score BETWEEN 0 AND 100` | Prevents invalid health values corrupting risk overlays |
| `twin_objects` | `chk_risk_score` | `risk_score BETWEEN 0 AND 100` | Same |
| `twin_objects` | `chk_criticality` | `criticality IN ('critical','high','medium','low')` | Enforces controlled vocabulary |
| `assets` | `chk_risk_score` | `risk_score BETWEEN 0 AND 100` | Same as above |
| `alerts` | `chk_severity` | `severity IN ('critical','high','medium','low')` | Severity vocabulary |
| `alerts` | `chk_status` | `status IN ('open','acknowledged','in_progress','resolved','false_positive')` | Status vocabulary |
| `vulnerabilities` | `chk_cvss` | `cvss_score BETWEEN 0.0 AND 10.0` | CVSS score range |
| `rooms` | `chk_risk_score` | `risk_score BETWEEN 0 AND 100` | Room risk for heatmap |
| `iocs` | `chk_confidence` | `confidence BETWEEN 0 AND 100` | Confidence range |
| `floors` | `chk_level_number` | `level_number BETWEEN -10 AND 200` | Reasonable floor level range |
| `refresh_tokens` | `chk_not_used_and_revoked` | `NOT (used_at IS NOT NULL AND revoked_at IS NOT NULL)` | Prevents simultaneous used+revoked state |

### 10.2 Unique Constraints

Beyond primary key uniqueness, the following compound unique constraints prevent logical duplicates:

| Table | Unique Constraint | Columns | Business Rule |
|---|---|---|---|
| `identity.users` | `uq_users_email` | `email` | One account per email |
| `identity.users` | `uq_users_sso` | `(sso_provider, sso_subject)` | One account per SSO identity |
| `twin.floors` | `uq_floor_level` | `(building_id, level_number)` | No two floors at same level |
| `detection.iocs` | `uq_ioc_value` | `(organization_id, ioc_type, value_hash)` | No duplicate IOCs per org |
| `detection.vulnerabilities` | `uq_vuln_asset_cve` | `(asset_id, cve_id, affected_component)` | No duplicate findings |
| `system.system_settings` | `uq_setting_key` | `(organization_id, key)` | One value per setting key |
| `plugins.plugin_registry` | `uq_plugin_slug` | `(organization_id, slug)` | One plugin instance per type per org |
| `reporting.report_sections` | `uq_section_order` | `(report_id, order_index)` | No two sections at same position |

### 10.3 Foreign Key Cascade Rules

The cascade behavior of foreign keys is deliberate and documented:

| Cascade Rule | Used When | Rationale |
|---|---|---|
| `ON DELETE CASCADE` | Child rows are meaningless without the parent (e.g., `incident_notes` without the incident, session records without the user) | Prevents orphan rows; data is naturally owned by the parent |
| `ON DELETE SET NULL` | The FK is an optional reference; the child may exist independently (e.g., `alerts.source_asset_id` — an alert about a since-deleted asset is still valid) | Preserves the child record's existence; analyst can see "asset was deleted" |
| `ON DELETE RESTRICT` | Preventing accidental deletion of a referenced parent (e.g., roles referenced by active user_roles) | Forces explicit cleanup before parent deletion |
| No action (default) | Symmetric with `RESTRICT` in PostgreSQL; deferred checks not currently used | Default safety behavior |

### 10.4 Soft Delete Pattern

The following tables implement soft deletes via a `deleted_at TIMESTAMPTZ` column:

`users`, `buildings`, `floors`, `rooms`, `twin_objects`, `assets`, `incident_notes`

**Soft delete convention:**
- Default query scope: `WHERE deleted_at IS NULL`
- Partial indexes on `deleted_at IS NULL` for each table ensure soft-delete filtering adds no query cost
- Deleted records remain in the database indefinitely for audit trail and forensic reference
- Hard delete is never performed from application code; only via a documented, admin-only DBA procedure with a prior audit log entry

### 10.5 Not-Null Discipline

Not-null constraints (`NN`) are applied aggressively. The rule: a column is nullable only if there is a genuine, documented business reason for the absence of data (e.g., `asset_id` on an alert is nullable because a system-generated alert may not map to a known asset yet). Columns that are "theoretically optional but always populated in practice" are marked `NN` — this prevents `NULL` from silently propagating into dashboards, risk calculations, and aggregations.

---

## 11. Transactions

### 11.1 Isolation Level

SENTINEL-X uses **Read Committed** as the default PostgreSQL transaction isolation level. This is the PostgreSQL default and appropriate for the majority of CRUD operations.

**When to escalate:**

| Operation | Recommended Isolation | Rationale |
|---|---|---|
| Risk score calculation (reading + writing asset/room risk) | `REPEATABLE READ` | Prevents a concurrent risk update from being read mid-calculation |
| Incident correlation (grouping multiple alerts) | `SERIALIZABLE` | Ensures two concurrent correlation attempts don't create duplicate incidents |
| Audit log hash chain writes | `SERIALIZABLE` | Guarantees strictly sequential `prev_row_hash` → `row_hash` chain with no gaps |
| Token rotation (used + new issuance) | `READ COMMITTED` + `SELECT FOR UPDATE` on the token row | Row-level locking is sufficient |

### 11.2 Atomic Operations

The following operations must always execute as atomic transactions. Partial completion is a data integrity failure:

1. **Alert promotion to incident** — create incident + update `alerts.incident_id` + create `incident_timeline_entries` entry + create `incident_notes` system note + write `audit_log` entry — all in one transaction.
2. **User role assignment** — insert `user_roles` + write `audit_log` entry — one transaction.
3. **Token rotation** — mark `refresh_tokens.used_at` + insert new refresh_token row — one transaction. If the insert fails, the old token remains valid for retry.
4. **Asset risk score update** — update `assets.risk_score` + update the linked `twin_objects.risk_score` (if it exists) + update the parent `rooms.risk_score` — one transaction.
5. **Vulnerability finding creation** — insert `vulnerabilities` + increment `assets.risk_score` recalculation trigger — one transaction.

### 11.3 Deadlock Prevention

Deadlocks arise when two transactions acquire row locks in inconsistent orders. SENTINEL-X mitigates this by:

1. **Consistent lock acquisition order** — when multiple tables are updated in a transaction, they are always locked in the same canonical order: `organizations → buildings → assets → twin_objects → alerts → incidents`. This is enforced as a coding standard in the repository layer.
2. **Short transaction scope** — transactions are kept as narrow as possible. Complex read-then-write patterns fetch all needed data before opening the write transaction; they do not hold locks during external calls (AI inference, Celery task enqueueing).
3. **Optimistic concurrency for infrequent conflicts** — `updated_at` timestamp checks ("update WHERE updated_at = :expected") are used for low-conflict resources (settings, report sections) rather than `SELECT FOR UPDATE` locking.
4. **Lock timeouts** — `lock_timeout = '5s'` is set at the session level to prevent indefinite blocking; a lock timeout raises an exception that the service layer retries with exponential backoff.

### 11.4 Consistency Guarantees

All writes to the `audit_log` schema occur within the same transaction as the action they record. A committed action without an audit log entry is a transaction that was rolled back — it is not possible for an action to succeed while its audit record fails.

---

## 12. Audit Strategy

### 12.1 Architecture

The audit log is a first-class security component, not an application feature. Its design is informed by the fact that SENTINEL-X is a security product — a tampered audit log is a threat to the platform's core value proposition.

**Design decisions:**

| Decision | Choice | Rationale |
|---|---|---|
| Storage | Dedicated `audit.audit_log` table in PostgreSQL | Keeps audit data in the same encrypted, backed-up, access-controlled store as operational data |
| Immutability | No `UPDATE`/`DELETE` privilege for the application DB role | Database-level enforcement, not just application-level convention |
| Tamper detection | Hash chain (SHA-256 of prev_row_hash + row content) | Detects any row modification, deletion, or insertion between existing rows |
| Appended by | Every bounded context's service layer, within the same transaction as the action | Guarantees audit entry exists if and only if the action succeeded |

### 12.2 What Is Audited

Every action in the following categories generates an audit log entry:

| Category | Examples |
|---|---|
| **Authentication** | Login (success/failure), logout, MFA enroll/disable, SSO link, password change |
| **Authorization** | Role assignment/removal, building scope change, API key creation/revocation |
| **Incident Management** | Incident create/close/resolve, status change, note add, timeline entry add, MITRE mapping |
| **Asset Management** | Asset create/update/delete, twin object placement/remove, criticality change |
| **Vulnerability** | Scan trigger, finding status change, risk acceptance |
| **Threat Intelligence** | IOC create/update/delete, feed enable/disable |
| **AI Analyst** | Conversation create, report generate, MITRE suggestion accept/reject |
| **Reports** | Report create, export, share |
| **Administration** | User create/deactivate, system setting change, plugin install/remove |
| **Security Events** | Alert acknowledge/resolve/false-positive |

### 12.3 Audit Record Fields

Each audit entry captures:

- **Who:** `actor_id`, `actor_email` (denormalized — not lost if user is deleted), `actor_role`
- **What:** `action` (namespaced code), `resource_type`, `resource_id`, `resource_name`, `before_state`, `after_state`
- **When:** `occurred_at` (UTC, immutable)
- **From where:** `ip_address`, `user_agent`, `session_id` (reference only — not FK), `request_id`
- **Outcome:** `outcome` (`success`, `failure`, `blocked`), `failure_reason`

### 12.4 Hash Chain Integrity

The audit log's hash chain works as follows:

1. When inserting row N, the application reads `row_hash` from row N-1 (by `MAX(sequence_number)`).
2. It computes `SHA256(prev_row_hash || action || resource_id || actor_id || occurred_at || ...)` as `row_hash` for row N.
3. To verify integrity, a Celery job re-computes every hash in the chain and confirms each matches the stored value.

Any deletion, modification, or insertion of a row between existing rows is detectable because subsequent hashes will not match.

### 12.5 GDPR Compliance in Audit Logs

Audit logs are access-restricted (only `super_admin` and `security_manager` can query them, per SDD §20). PII in `before_state`/`after_state` is:

- **Retained** in the audit log for the full retention period (the forensic value depends on it)
- **Access-controlled** at the schema level (PostgreSQL schema permission)
- **Not exposed** through the application API to non-privileged roles

---

## 13. Security

### 13.1 Encryption at Rest

All PostgreSQL data volumes and backup files are encrypted using AES-256-GCM at the infrastructure level (LUKS for on-premise; cloud provider-native encryption for cloud deployments). This protects against physical disk theft and backup exfiltration.

Sensitive fields with additional application-layer encryption (encrypted before storage, so DB compromise does not expose plaintext values):

| Table | Column | Encryption | Key Source |
|---|---|---|---|
| `mfa_credentials` | `totp_secret_encrypted` | AES-256-GCM | Secrets manager (Vault or AWS KMS) |
| `api_keys` | (raw key never stored) | — | Only SHA-256 hash stored |
| `refresh_tokens` | (raw token never stored) | — | Only SHA-256 hash stored |
| `system_settings` | `value` (IS_SECRET=true rows) | AES-256-GCM | Secrets manager |
| `plugin_registry` | `config` | AES-256-GCM | Secrets manager |

### 13.2 Password Hashing

All local passwords are hashed with **Argon2id** (memory-hard, OWASP-recommended): `time=2`, `memory=64MB`, `parallelism=1`. The hash includes a per-password salt generated via a CSPRNG. No MD5, SHA-1, or unsalted SHA-256 hashes are stored anywhere in the system.

### 13.3 Secrets Management

- No secrets (passwords, API keys, encryption keys, connection strings) are stored in the database in plaintext, in code, or in Docker images.
- Secrets are injected at runtime via environment variables sourced from a secrets manager (HashiCorp Vault, AWS Secrets Manager, or equivalent).
- A pre-commit secret scanner and CI gate prevent accidental secret commits.

### 13.4 PII Handling

SENTINEL-X processes PII in the following forms:

| PII Category | Where Stored | Protection |
|---|---|---|
| User email address | `users.email` | Access-controlled; redacted in `INFO`-level logs |
| IP addresses (login) | `users.last_login_ip`, `sessions.ip_address`, `audit_log.ip_address` | Stored; access-restricted; potentially GDPR-relevant for EU deployments |
| Occupancy data | `environmental_readings` | Aggregate zone-level only (no individual tracking per SDD §34.8) |
| Security event usernames | `security_events.user_name` | May contain domain usernames; treated as sensitive event data |

### 13.5 GDPR Considerations

For EU deployments, the following considerations apply:

1. **Right to Erasure (Article 17):** User PII can be anonymized (not hard-deleted) from `users`, `sessions`, `refresh_tokens` on a verified erasure request. Audit log records are exempted from erasure under the "legitimate interest" exception for security incident investigation.
2. **Data Minimization (Article 5):** `security_events.raw_log` is truncated at 8KB and only stored when required for investigation. It is not retained beyond the 90-day policy.
3. **Data Portability (Article 20):** Users can export their profile, notification history, and AI conversation history via an API endpoint.
4. **Breach Notification:** The immutable audit log and structured event records provide the evidence needed for the 72-hour breach notification requirement under GDPR Article 33.

### 13.6 OWASP ASVS Level 2 Controls

The database design addresses the following OWASP ASVS V2+ controls directly:

| ASVS Control | Database Implementation |
|---|---|
| V2.1 — Password Security | Argon2id, minimum length enforced at application layer |
| V2.2 — General Authenticator | Refresh token rotation; single-use tokens |
| V3.3 — Session Termination | `sessions.revoked_at` + Redis session invalidation |
| V4.1 — Access Control Design | Repository-layer ABAC scope enforcement |
| V7.1 — Log Content | Structured JSON audit log with required fields |
| V7.2 — Log Processing | Append-only table; hash chain for integrity |
| V8.1 — Sensitive Data | Encryption at rest; secrets manager; no plaintext keys |
| V10.3 — Deployed Application Integrity | CI container scanning; image signing |

### 13.7 PostgreSQL Row-Level Security (RLS)

RLS policies are defined on the most sensitive schemas as a defense-in-depth second layer behind application-level ABAC enforcement (SDD §19). They are not the primary enforcement mechanism, but they prevent a misconfigured repository method from accidentally leaking cross-org data.

The application DB role does not have `BYPASSRLS` privilege. Policies on `detection.security_events`, `detection.incidents`, `twin.twin_objects`, and `audit.audit_log` filter by `organization_id = current_setting('app.current_org_id')`, which is set at session start.

---

## 14. Performance

### 14.1 Partitioning Strategy

Partitioning is handled entirely by TimescaleDB for time-series tables (see §7). Relational tables do not use native PostgreSQL declarative partitioning in V1, but the following tables are designed to support it when scale demands:

| Table | Future Partition Key | Trigger Condition |
|---|---|---|
| `detection.security_events` | Already partitioned via TimescaleDB | — |
| `audit.audit_log` | `occurred_at` (range partitioning by month) | When audit log exceeds 100M rows |
| `detection.alerts` | `created_at` (range by month) | When alerts table exceeds 50M rows |

### 14.2 Query Optimization Patterns

**Dashboard queries** are the most frequent and most latency-sensitive. They must complete in under 300ms (NFR-PERF-2). Optimizations:

1. **Count queries use dedicated counters** — `alerts.occurrence_count` and `incidents.affected_asset_count` are maintained as denormalized columns rather than computed with `COUNT(*)` joins at query time.
2. **Risk score is pre-computed** — `assets.risk_score`, `rooms.risk_score`, and `twin_objects.risk_score` are updated asynchronously when inputs change (new vulnerability found, alert closed) via Celery tasks. Dashboard queries read these pre-computed values.
3. **Continuous aggregates serve the KPI widgets** — the "alerts in last 24 hours" KPI queries `cagg_events_hourly` (a continuous aggregate), not `security_events` directly.
4. **Covering indexes for the live alert feed** — `idx_alerts_org_status_sev` is a covering index including `id, title, severity, created_at` to satisfy the live feed query from the index alone without a heap fetch.

### 14.3 Pagination

All list endpoints use **cursor-based pagination** (not offset pagination):

- Cursor is an opaque, signed token encoding the last-seen `id` and `created_at` of the previous page
- Queries use `WHERE (created_at, id) < (cursor_time, cursor_id) ORDER BY created_at DESC, id DESC LIMIT N`
- This pattern is stable under concurrent inserts (unlike `OFFSET N` which shifts when new rows are added)
- Applied to: security events, alerts, incidents, audit log, asset list, AI messages, notifications

### 14.4 Connection Pooling

PgBouncer in **transaction-mode pooling** is placed between the FastAPI application and PostgreSQL:

- Application connects to PgBouncer (default: pool of 20 connections per API instance)
- PgBouncer maintains a smaller pool of persistent PostgreSQL connections (default: 80 total)
- Transaction-mode pooling is used rather than session-mode to support the horizontal API scaling requirement (SDD §38)
- Session-level settings (`app.current_org_id` for RLS) are set via a dedicated session setup query executed after each connection acquisition

### 14.5 Archiving Strategy

After the data retention policies in §16 expire raw data, it is archived to cold storage before chunk drops:

1. Celery Beat job initiates archival N days before retention expiry
2. Data is exported to Parquet format via `COPY TO PROGRAM` → compressed to object storage (S3/GCS/MinIO)
3. Archive metadata (time range, row count, storage path, checksum) is recorded in `system.system_settings`
4. Archived data is queryable via an optional datalake integration (not V1 scope; design-ready)

---

## 15. Backup Strategy

### 15.1 Backup Architecture

All backups are managed by **pgBackRest** configured for the production PostgreSQL instance. pgBackRest supports full, incremental, and differential backups, plus point-in-time recovery (PITR) from WAL streams.

| Backup Type | Schedule | Retention | Encryption |
|---|---|---|---|
| Full backup | Weekly (Sunday 02:00 UTC) | 4 weeks | AES-256 (pgBackRest built-in) |
| Incremental backup | Daily (02:00 UTC) | 4 weeks | AES-256 |
| WAL archive | Continuous (on segment completion) | 7 days (sufficient for 3-day RPO) | AES-256 |

### 15.2 Point-in-Time Recovery (PITR)

WAL archiving enables recovery to any second within the 7-day WAL retention window. This supports:

- **Recovery Point Objective (RPO):** 0 seconds (uncommitted transactions are the only loss)
- **Recovery Time Objective (RTO):** < 2 hours for a full restore from the most recent full backup + WAL replay (dependent on backup size; target for V1 scale)

PITR procedure:
1. Stop the application service
2. Restore the most recent full backup to the recovery target host
3. Configure `recovery_target_time` or `recovery_target_lsn` in `recovery.conf`
4. Start PostgreSQL; WAL replay proceeds automatically
5. Validate data integrity via row counts and hash chain check on `audit_log`
6. Redirect application to the recovered instance

### 15.3 Backup Verification

A weekly automated Celery job:
1. Restores the most recent backup to an isolated verification container
2. Runs `pg_dump --table-data-only` on critical tables and validates row counts
3. Runs the `audit_log` hash chain verification
4. Reports pass/fail to the platform health dashboard (§36)

### 15.4 Disaster Recovery

For production deployments, a PostgreSQL streaming replica (hot standby) is strongly recommended as the primary DR mechanism. Promotion is manual (human-in-the-loop) in V1 to avoid split-brain scenarios; automated failover via `Patroni` or `pg_auto_failover` is a V2 operational enhancement.

---

## 16. Data Retention

### 16.1 Retention Policy Table

| Data Category | Table(s) | Raw Retention | Archive | Justification |
|---|---|---|---|---|
| Security events (raw) | `detection.security_events` | 90 days | Parquet to object storage | Incident investigation lookback; 90 days covers typical investigation lifecycles |
| Security events (aggregated) | `cagg_events_hourly`, `cagg_events_daily` | Indefinite | N/A | Aggregated data is small; needed for long-term trend reports |
| Alerts | `detection.alerts` | 2 years | Archive after 2 years | Alert history needed for pattern analysis and compliance review |
| Incidents | `detection.incidents`, `incident_notes`, `incident_timeline_entries` | Indefinite | N/A | Incidents are permanent records; post-mortem and compliance value |
| Object telemetry (raw) | `twin.object_telemetry` | 90 days | Parquet to object storage | Device history lookback; beyond 90 days only trends are needed |
| Object telemetry (hourly agg) | `cagg_telemetry_hourly` | 2 years | — | Long-term device trend analysis |
| Environmental readings | `twin.environmental_readings` | 180 days | Parquet to object storage | Longer retention for compliance environments (HVAC, safety) |
| Device health | `twin.device_health` | 365 days | Parquet to object storage | Annual device lifecycle analysis |
| Network flows (raw) | `detection.network_flows` | 30 days | Parquet to object storage | Short-term forensic lookback |
| Network flows (hourly agg) | `cagg_flows_hourly` | 180 days | — | Traffic baseline modeling |
| Audit log | `audit.audit_log` | Indefinite | Annual export to WORM storage | Audit logs must never be deleted; they are legal records |
| AI conversations | `ai.ai_conversations`, `ai.ai_messages` | 1 year | Archive after 1 year | Model quality improvement; investigative reference |
| AI reports | `ai.ai_reports` | 2 years | Archive after 2 years | Report provenance |
| Reports | `reporting.reports`, `report_sections` | Indefinite | — | Reports are organizational records |
| Notifications | `system.notifications` | 90 days | Dropped after 90 days | Short-lived communication records |
| Sessions | `identity.sessions` | 30 days after expiry | Dropped | Short-lived authentication state |
| Refresh tokens | `identity.refresh_tokens` | 30 days after expiry | Dropped | Short-lived authentication state |
| Vulnerability scans | `detection.vulnerability_scans` | 2 years | Archive | Compliance audit trail for scan cadence |
| Vulnerabilities | `detection.vulnerabilities` | Indefinite | — | Vulnerability lifecycle records are permanent |

### 16.2 Retention Enforcement

Retention policies are enforced by:

1. **TimescaleDB retention policies** — automated chunk drops for hypertables (§7.3)
2. **Celery Beat cleanup jobs** — for non-hypertable tables with retention policies (notifications, sessions, refresh tokens), scheduled nightly `DELETE WHERE created_at < NOW() - INTERVAL` with batched deletes (max 10,000 rows per job run to avoid table bloat and lock contention)
3. **Archive jobs** — run before cleanup to push expiring data to object storage

---

## 17. Sample Queries

The following queries are provided as reference patterns for the engineering team. They are not implementation code — they demonstrate the query patterns that the repository layer must be designed to support efficiently.

### 17.1 Incident Lookup with Full Context

**Use case:** Investigation Workspace opens an incident and loads its context: alerts, timeline, MITRE mappings, involved assets.

**Query pattern:**
```
-- 1. Fetch incident header
SELECT id, title, severity, status, detection_time, assigned_to, mttd_seconds, mttr_seconds
FROM detection.incidents
WHERE id = :incident_id AND organization_id = :org_id;

-- 2. Fetch associated alerts (via alerts.incident_id)
SELECT id, title, severity, status, source_asset_id, created_at, risk_score
FROM detection.alerts
WHERE incident_id = :incident_id
ORDER BY created_at DESC;

-- 3. Fetch timeline entries
SELECT occurred_at, title, entry_type, mitre_tactic, mitre_technique_id, is_ai_generated
FROM detection.incident_timeline_entries
WHERE incident_id = :incident_id
ORDER BY occurred_at ASC;

-- 4. Fetch MITRE mappings with technique names
SELECT t.technique_id, t.name, t.tactic_display, m.confidence, m.is_confirmed
FROM detection.incident_mitre_mappings m
JOIN detection.mitre_techniques t ON t.id = m.technique_id
WHERE m.incident_id = :incident_id;
```

**Index path:** All queries hit primary key or composite foreign key indexes. Expected latency: < 50ms combined.

### 17.2 Threat Intelligence IOC Search

**Use case:** Analyst searches for all internal activity matching a specific domain IOC.

**Query pattern:**
```
-- 1. Find IOC record
SELECT id, ioc_type, value, threat_type, severity, confidence
FROM detection.iocs
WHERE organization_id = :org_id
  AND ioc_type = 'domain'
  AND value_hash = SHA256(:domain_value)
  AND is_active = true;

-- 2. Find all internal events that matched this IOC
SELECT e.time, e.source_asset_id, a.name AS asset_name, e.event_type, e.severity
FROM detection.ioc_matches m
JOIN detection.security_events e ON e.id = m.event_id AND e.time = m.event_time
JOIN detection.assets a ON a.id = m.asset_id
WHERE m.ioc_id = :ioc_id
ORDER BY m.matched_at DESC
LIMIT 100;
```

**Index path:** `idx_iocs_active` partial index for IOC lookup; `idx_ioc_matches_ioc_id` for event join.

### 17.3 Asset Search with Risk Context

**Use case:** Asset Inventory loads a filtered, sorted page of assets with their risk and location.

**Query pattern:**
```
SELECT
  a.id, a.name, a.hostname, a.criticality, a.risk_score, a.status, a.last_seen_at,
  at.display_name AS asset_type_name,
  r.name AS room_name, fl.name AS floor_name, b.name AS building_name,
  COUNT(v.id) FILTER (WHERE v.status = 'open' AND v.severity = 'critical') AS critical_vuln_count,
  to.has_active_alert
FROM detection.assets a
LEFT JOIN detection.asset_types at ON at.id = a.asset_type_id
LEFT JOIN twin.twin_objects to ON to.id = a.twin_object_id
LEFT JOIN twin.rooms r ON r.id = to.room_id
LEFT JOIN twin.floors fl ON fl.id = r.floor_id
LEFT JOIN twin.buildings b ON b.id = fl.building_id
LEFT JOIN detection.vulnerabilities v ON v.asset_id = a.id
WHERE a.organization_id = :org_id
  AND a.deleted_at IS NULL
  AND (:criticality IS NULL OR a.criticality = :criticality)
  AND (:status IS NULL OR a.status = :status)
GROUP BY a.id, at.display_name, r.name, fl.name, b.name, to.has_active_alert
ORDER BY a.risk_score DESC
LIMIT :limit
```

**Cursor pagination replaces LIMIT/OFFSET:**
```
AND (a.risk_score, a.id) < (:cursor_risk_score, :cursor_id)
```

### 17.4 Telemetry History for Device Details Panel

**Use case:** Device Details panel loads a 24-hour CPU sparkline for a specific device.

**Query pattern (uses continuous aggregate):**
```
SELECT
  bucket AS time,
  avg_value AS avg_cpu,
  max_value AS max_cpu,
  min_value AS min_cpu
FROM cagg_telemetry_5min
WHERE object_id = :object_id
  AND metric_name = 'cpu_utilization'
  AND bucket >= NOW() - INTERVAL '24 hours'
ORDER BY bucket ASC;
```

**Index path:** TimescaleDB continuous aggregate, indexed on `(object_id, metric_name, bucket)`. Expected latency: < 20ms.

### 17.5 Composite Risk Score Calculation

**Use case:** Celery worker recalculates an asset's composite risk score after a new vulnerability is found.

**Risk score formula (documented, not SQL):**

```
composite_risk_score = 
  (vuln_score × 0.40)          -- weighted by CVSS severity and exploit availability
  + (exposure_score × 0.30)    -- based on active alerts and IOC matches in last 30 days
  + (criticality_weight × 0.30)  -- derived from asset.criticality enum value

vuln_score = 
  Σ (CVSSv3 × exploit_multiplier × age_decay) for all open vulns
  normalized to 0–100

exposure_score =
  (active_alert_count × severity_weight + ioc_match_count_30d × 5)
  capped at 100

criticality_weight =
  { critical: 30, high: 22, medium: 15, low: 8 }
```

After computing `composite_risk_score`, the Celery worker:
1. Updates `assets.risk_score`
2. Updates the linked `twin_objects.risk_score` (if exists)
3. Re-aggregates the parent `rooms.risk_score` as `MAX(risk_score) of active twin_objects in room`

### 17.6 Dashboard Statistics Query

**Use case:** Dashboard loads on login; fetches all KPI widget data for the authenticated user's building scope.

**Query pattern (hitting continuous aggregates and denormalized counters):**
```
-- KPI: Active open alerts by severity (from pre-computed index, not COUNT(*))
SELECT severity, COUNT(*) FROM detection.alerts
WHERE organization_id = :org_id AND status = 'open'
GROUP BY severity;
-- Uses: idx_alerts_open partial index

-- KPI: Events in last 24 hours by severity (from continuous aggregate)
SELECT severity, SUM(count) AS total
FROM cagg_events_hourly
WHERE organization_id = :org_id
  AND bucket >= NOW() - INTERVAL '24 hours'
GROUP BY severity;

-- KPI: Open incidents by status
SELECT status, COUNT(*) FROM detection.incidents
WHERE organization_id = :org_id
  AND status NOT IN ('closed', 'resolved')
GROUP BY status;
-- Uses: idx_incidents_status_open partial index

-- Twin mini-map: Buildings with risk summary
SELECT b.id, b.name,
  MAX(to.risk_score) AS max_risk,
  SUM(CASE WHEN to.has_active_alert THEN 1 ELSE 0 END) AS alerted_objects
FROM twin.buildings b
JOIN twin.floors fl ON fl.building_id = b.id
JOIN twin.rooms r ON r.floor_id = fl.id
JOIN twin.twin_objects to ON to.room_id = r.id
WHERE b.organization_id = :org_id AND b.deleted_at IS NULL
GROUP BY b.id, b.name;
```

---

## 18. Future Expansion

### 18.1 Multi-Tenant Support (Roadmap V2.2)

The current schema is designed for single-tenant deployment with future multi-tenant readiness:

**Already in place:**
- Every table in `detection`, `twin`, `ai`, `reporting`, and `system` schemas has an `organization_id` foreign key
- ABAC scoping at the repository layer enforces `organization_id` on every query
- RLS policies filter by `organization_id` as a secondary defense
- The `organizations` table exists as the tenant anchor entity

**To enable multi-tenancy:**
1. Extend the `identity.user_building_scope` ABAC mechanism to a full organization-scope model
2. Add PostgreSQL schema-per-tenant isolation (for the highest data isolation tier) — the schema-based bounded-context design already supports this pattern; adding a tenant-namespace prefix to schema names is the primary change
3. Extend the authentication system's JWT claims to carry `organization_id`
4. The `system_settings` key-value store already supports per-organization settings via `(organization_id, key)` unique constraint

### 18.2 ESP32 / MQTT Hardware Integration (Roadmap V2.0)

**Already in place:**
- `twin.mqtt_devices` and `twin.esp32_devices` tables exist with the full data model
- `twin.environmental_readings` hypertable accepts `sensor_id` (FK to twin_objects) for sensor-specific readings
- `twin_objects.metadata` JSONB column accepts calibration data, sensor configuration
- The telemetry ingestion pipeline is schema-agnostic — adding a new metric_name to `object_telemetry` requires no migration

**To activate:**
1. Implement the MQTT broker integration in the ingestion API (new Celery consumer)
2. Add device provisioning endpoint for ESP32 authentication token issuance
3. Populate `mqtt_devices` / `esp32_devices` records via device registration
4. Telemetry flows immediately into the existing `environmental_readings` hypertable

### 18.3 Plugin Storage Expansion

The `plugins.plugin_data` table provides schema-free storage for any plugin. As new plugins are added:

- No schema migrations are required for the plugin itself — data is stored as JSONB with a `(plugin_id, entity_type, entity_id, data_key)` key
- Complex plugin data models can define their own PostgreSQL schemas (prefixed `plugin_{slug}`) managed by the plugin's own migrations
- The `plugin_registry` table's `config_schema` JSONB column contains the plugin's configuration contract, enabling the UI to dynamically render configuration forms

### 18.4 Digital Twin Expansion

**BIM/IFC Import (Roadmap V3):**
- `twin.floors.floor_plan_url` and `glb_model_url` will accept BIM-derived geometry
- `twin.rooms` geometry columns (`position_x`, `position_y`, `width_meters`, `depth_meters`) are BIM-compatible
- A PostGIS extension could be added to the `twin` schema for 2D polygon room boundaries without disrupting existing columns

**Historical Twin Replay (Roadmap V1.1):**
- `twin.device_health` hypertable already stores point-in-time snapshots
- Adding `twin_state_snapshots` (a periodic full-state JSONB snapshot of all twin object statuses) would enable the scrubber to replay the exact visual state of the twin at any past moment
- This is an additive table; no existing schema changes required

**Occupancy and Access Control (Roadmap V2+):**
- `twin.environmental_readings` accepts `occupancy_count` and `motion_detected` metrics today (aggregate/zone level)
- Individual identity-linked occupancy tracking is explicitly deferred per SDD §34.8 and would require a dedicated privacy review and a new `occupancy_events` table design

### 18.5 SOAR Playbook Integration (Roadmap V2.1)

The `detection.incidents` and `detection.alerts` tables already have the hooks needed for SOAR integration:

- `incidents.status` includes the `in_progress` and `contained` states that playbook automation would drive
- `incident_timeline_entries.entry_type = 'analyst_action'` can be extended to `'automated_action'`
- A new `playbooks` table and `playbook_executions` table would be added to the `detection` schema, referencing incidents and requiring the same audit log pattern

---

## 19. Database Naming Standards

Consistent, predictable naming eliminates ambiguity and makes query authoring, code review, and schema navigation faster.

### 19.1 General Conventions

| Element | Convention | Example |
|---|---|---|
| Tables | `snake_case`, plural nouns | `security_events`, `twin_objects` |
| Columns | `snake_case` | `created_at`, `organization_id` |
| Primary keys | Always `id` (UUID) | `id` |
| Foreign keys | `{referenced_table_singular}_id` | `incident_id`, `user_id` |
| Timestamp columns | `{action}_at` (TIMESTAMPTZ) | `created_at`, `resolved_at`, `deleted_at` |
| Boolean columns | `is_{state}` or `has_{state}` | `is_active`, `has_active_alert`, `is_ai_generated` |
| Count columns | `{thing}_count` | `alert_count`, `occurrence_count` |
| Score columns | `{dimension}_score` | `risk_score`, `health_score`, `cvss_score` |
| Array columns | Plural noun | `tags`, `ip_addresses`, `sensor_types` |
| JSONB metadata | `metadata` (generic) or `{specific}_config` | `metadata`, `config_schema`, `widget_config` |
| Enum-like varchar columns | Named by their value set | `severity`, `status`, `criticality` |

### 19.2 Schema Names

PostgreSQL schemas use `snake_case` and mirror SDD bounded contexts:

`identity`, `twin`, `detection`, `ai`, `reporting`, `system`, `plugins`, `audit`

### 19.3 Index Names

```
idx_{table_name}_{column1}[_{column2}...]
idx_{table_name}_{purpose}   (for partial or GIN indexes)
```

Examples: `idx_alerts_org_status_sev`, `idx_assets_ip_addresses_gin`, `idx_iocs_active`

### 19.4 Constraint Names

```
pk_{table_name}              -- Primary key
uq_{table_name}_{columns}   -- Unique constraint
fk_{table_name}_{column}_{ref_table}   -- Foreign key
chk_{table_name}_{column}   -- Check constraint
```

Examples: `uq_users_email`, `fk_alerts_source_asset_id_assets`, `chk_assets_risk_score`

### 19.5 View Names

```
v_{descriptive_name}
```

Examples: `v_open_alerts_with_assets`, `v_incident_summary`

### 19.6 Function and Stored Procedure Names

```
fn_{verb}_{noun}
```

Examples: `fn_compute_asset_risk_score`, `fn_verify_audit_hash_chain`

### 19.7 Trigger Names

```
trg_{table_name}_{timing}_{action}
```

Examples: `trg_twin_objects_after_insert_update_risk`, `trg_assets_before_delete_audit`

### 19.8 Migration Files

```
{YYYY_MM_DD_HHmm}_{sequential_number}_{description}.py
```

Examples: `2026_07_08_0001_create_identity_schema.py`, `2026_07_08_0002_create_twin_schema.py`

One migration file per PR that changes schema. Migrations are never edited after merging; a new migration corrects mistakes.

---

## 20. Database Folder Structure

The recommended monorepo folder structure mirrors the bounded-context schema design and supports the Alembic migration workflow, seed data management, and repository layer code.

```
sentinel-x/
│
├── apps/
│   └── api/
│       └── src/
│           │
│           ├── shared/
│           │   ├── database.py           # SQLAlchemy engine, session factory, PgBouncer config
│           │   ├── base_repository.py    # Abstract repository protocol (interface)
│           │   ├── base_model.py         # Declarative base, UUID PK mixin, soft-delete mixin
│           │   └── pagination.py         # Cursor pagination utilities
│           │
│           ├── identity/
│           │   ├── models/
│           │   │   ├── user.py
│           │   │   ├── role.py
│           │   │   ├── permission.py
│           │   │   ├── session.py
│           │   │   └── refresh_token.py
│           │   └── repositories/
│           │       ├── user_repository.py
│           │       ├── role_repository.py
│           │       └── session_repository.py
│           │
│           ├── twin/
│           │   ├── models/
│           │   │   ├── organization.py
│           │   │   ├── building.py
│           │   │   ├── floor.py
│           │   │   ├── room.py
│           │   │   ├── twin_object.py
│           │   │   ├── object_telemetry.py   # TimescaleDB hypertable model
│           │   │   ├── environmental_reading.py
│           │   │   ├── device_health.py
│           │   │   ├── mqtt_device.py
│           │   │   └── esp32_device.py
│           │   └── repositories/
│           │       ├── building_repository.py
│           │       ├── twin_object_repository.py
│           │       └── telemetry_repository.py
│           │
│           ├── detection/
│           │   ├── models/
│           │   │   ├── asset.py
│           │   │   ├── asset_type.py
│           │   │   ├── security_event.py  # TimescaleDB hypertable model
│           │   │   ├── alert.py
│           │   │   ├── incident.py
│           │   │   ├── incident_note.py
│           │   │   ├── incident_timeline_entry.py
│           │   │   ├── ioc.py
│           │   │   ├── ioc_match.py
│           │   │   ├── mitre_technique.py
│           │   │   ├── cve.py
│           │   │   ├── vulnerability.py
│           │   │   ├── vulnerability_scan.py
│           │   │   └── network_flow.py
│           │   └── repositories/
│           │       ├── asset_repository.py
│           │       ├── event_repository.py
│           │       ├── alert_repository.py
│           │       ├── incident_repository.py
│           │       ├── ioc_repository.py
│           │       ├── cve_repository.py
│           │       └── vulnerability_repository.py
│           │
│           ├── ai/
│           │   ├── models/
│           │   │   ├── ai_conversation.py
│           │   │   ├── ai_message.py
│           │   │   └── ai_report.py
│           │   └── repositories/
│           │       ├── conversation_repository.py
│           │       └── ai_report_repository.py
│           │
│           ├── reporting/
│           │   ├── models/
│           │   │   ├── report.py
│           │   │   └── report_section.py
│           │   └── repositories/
│           │       └── report_repository.py
│           │
│           ├── audit/
│           │   ├── models/
│           │   │   └── audit_log.py
│           │   └── repositories/
│           │       └── audit_log_repository.py   # append-only; no update/delete methods
│           │
│           └── system/
│               ├── models/
│               │   ├── notification.py
│               │   ├── system_setting.py
│               │   ├── threat_intel_feed.py
│               │   ├── plugin_registry.py
│               │   └── plugin_data.py
│               └── repositories/
│                   ├── notification_repository.py
│                   ├── settings_repository.py
│                   └── plugin_repository.py
│
├── database/
│   │
│   ├── migrations/                        # Alembic migration scripts
│   │   ├── env.py                         # Alembic environment configuration
│   │   ├── alembic.ini                    # Alembic configuration file
│   │   ├── script.py.mako                 # Migration file template
│   │   └── versions/
│   │       ├── 2026_07_08_0001_create_schemas.py
│   │       ├── 2026_07_08_0002_identity_schema.py
│   │       ├── 2026_07_08_0003_twin_schema.py
│   │       ├── 2026_07_08_0004_detection_schema.py
│   │       ├── 2026_07_08_0005_ai_schema.py
│   │       ├── 2026_07_08_0006_reporting_schema.py
│   │       ├── 2026_07_08_0007_audit_schema.py
│   │       ├── 2026_07_08_0008_system_schema.py
│   │       ├── 2026_07_08_0009_plugins_schema.py
│   │       ├── 2026_07_08_0010_timescaledb_hypertables.py
│   │       ├── 2026_07_08_0011_indexes.py
│   │       ├── 2026_07_08_0012_rls_policies.py
│   │       └── 2026_07_08_0013_continuous_aggregates.py
│   │
│   ├── seeds/                             # Seed data for development and test environments
│   │   ├── base/                          # Always-applied seed data
│   │   │   ├── 01_roles.py               # Seed the fixed role set (§20 SDD)
│   │   │   ├── 02_permissions.py         # Seed all permission codes
│   │   │   ├── 03_role_permissions.py    # Seed the permission matrix
│   │   │   ├── 04_mitre_techniques.py    # Seed MITRE ATT&CK reference data
│   │   │   ├── 05_asset_types.py         # Seed asset type vocabulary
│   │   │   └── 06_super_admin.py         # Seed default super admin account
│   │   │
│   │   └── demo/                         # Demo mode / Student persona synthetic data
│   │       ├── 10_demo_organization.py
│   │       ├── 11_demo_buildings.py
│   │       ├── 12_demo_floors_rooms.py
│   │       ├── 13_demo_twin_objects.py
│   │       ├── 14_demo_assets.py
│   │       ├── 15_demo_security_events.py
│   │       ├── 16_demo_alerts_incidents.py
│   │       ├── 17_demo_vulnerabilities.py
│   │       ├── 18_demo_iocs.py
│   │       └── 19_demo_ai_conversations.py
│   │
│   ├── schemas/                           # SQL DDL reference files (generated from migrations)
│   │   ├── identity.sql
│   │   ├── twin.sql
│   │   ├── detection.sql
│   │   ├── ai.sql
│   │   ├── reporting.sql
│   │   ├── audit.sql
│   │   ├── system.sql
│   │   └── plugins.sql
│   │
│   ├── fixtures/                          # Test fixtures for automated testing (§42 SDD)
│   │   ├── factories/                     # Factory-based fixture generators
│   │   │   ├── user_factory.py
│   │   │   ├── asset_factory.py
│   │   │   ├── incident_factory.py
│   │   │   ├── alert_factory.py
│   │   │   └── twin_object_factory.py
│   │   └── snapshots/                    # Static fixture JSON for deterministic tests
│   │       ├── auth_test_users.json
│   │       └── sample_incidents.json
│   │
│   ├── backups/                          # Backup configuration and scripts
│   │   ├── pgbackrest.conf               # pgBackRest configuration
│   │   ├── backup_full.sh                # Full backup script
│   │   ├── backup_incremental.sh         # Incremental backup script
│   │   └── restore_pitr.sh               # PITR restore procedure script
│   │
│   └── docs/
│       ├── erd/                          # ERD diagram sources
│       │   └── sentinel_x_erd.mermaid
│       ├── query_patterns.md             # Documented query patterns (from §17)
│       ├── retention_policy.md           # Data retention policy registry (from §16)
│       └── index_review_log.md           # Quarterly index review findings
```

---

## Appendix A: Schema Summary Quick Reference

| Schema | Tables | Primary Purpose |
|---|---|---|
| `identity` | users, roles, permissions, role_permissions, user_roles, user_building_scope, sessions, refresh_tokens, mfa_credentials, api_keys | Authentication, authorization, session management |
| `twin` | organizations, buildings, floors, rooms, twin_objects, object_telemetry*, environmental_readings*, device_health*, mqtt_devices, esp32_devices | Digital Twin spatial hierarchy and telemetry |
| `detection` | assets, asset_types, security_events*, alerts, incidents, incident_notes, incident_timeline_entries, iocs, ioc_matches, mitre_techniques, incident_mitre_mappings, event_mitre_mappings, cves, vulnerability_scans, vulnerabilities, network_flows* | SOC detection, investigation, threat intelligence |
| `ai` | ai_conversations, ai_messages, ai_reports | AI Analyst session and output storage |
| `reporting` | reports, report_sections | Report lifecycle management |
| `system` | notifications, system_settings, threat_intel_feeds | Platform configuration and user communication |
| `plugins` | plugin_registry, plugin_data | Integration plugin management |
| `audit` | audit_log | Immutable, hash-chained action audit trail |

*\* = TimescaleDB hypertable*

**Total Tables: 47**  
**TimescaleDB Hypertables: 5**  
**Total Continuous Aggregates: 6**

---

*End of SENTINEL-X Enterprise Database Design Specification — Version 1.0*  
*Document compiled by: Chief Database Architect, Principal Data Engineer, PostgreSQL Expert*  
*Companion documents: SENTINEL-X SDD v1.0 · SENTINEL-X UI/UX Design Bible v1.0*
