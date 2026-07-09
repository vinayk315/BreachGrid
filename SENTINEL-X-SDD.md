# SENTINEL-X
### Software Design Document

**AI-Powered Cybersecurity Situational Awareness Platform**
*A unified Security Operations Center and real-time Digital Twin*

| | |
|---|---|
| **Document Type** | Software Design Document (SDD) |
| **Version** | 1.0 — Draft for Engineering Review |
| **Status** | Pre-Implementation / Architecture Phase |
| **Scope** | Version 1 (MVP) architecture, with roadmap beyond |

---

## Table of Contents

**Part I — Strategy**
1. [Executive Summary](#1-executive-summary)
2. [Product Vision](#2-product-vision)
3. [Business Goals](#3-business-goals)
4. [User Personas](#4-user-personas)
5. [Functional Requirements](#5-functional-requirements)
6. [Non-Functional Requirements](#6-non-functional-requirements)
7. [Version 1 MVP Scope](#7-version-1-mvp-scope)
8. [Future Roadmap](#8-future-roadmap)

**Part II — Core Architecture**
9. [System Architecture](#9-system-architecture)
10. [High-Level Architecture Diagram](#10-high-level-architecture-diagram)
11. [Component Diagram](#11-component-diagram)
12. [Frontend Architecture](#12-frontend-architecture)
13. [Backend Architecture](#13-backend-architecture)
14. [AI Architecture](#14-ai-architecture)
15. [Digital Twin Architecture](#15-digital-twin-architecture)

**Part III — Data & API**
16. [Database Design](#16-database-design)
17. [ER Diagram](#17-er-diagram)
18. [Authentication Strategy](#18-authentication-strategy)
19. [Authorization Strategy](#19-authorization-strategy)
20. [User Roles](#20-user-roles)
21. [API Design](#21-api-design)
22. [WebSocket Design](#22-websocket-design)
23. [Event Flow](#23-event-flow)
24. [State Management Strategy](#24-state-management-strategy)
25. [Folder Structure](#25-folder-structure)
26. [Coding Standards](#26-coding-standards)

**Part IV — Design System**
27. [UI Design System](#27-ui-design-system)
28. [Color Palette](#28-color-palette)
29. [Typography](#29-typography)
30. [Iconography](#30-iconography)
31. [Motion & Animation Guidelines](#31-motion--animation-guidelines)
32. [Three.js Scene Architecture](#32-threejs-scene-architecture)
33. [Data Flow](#33-data-flow)

**Part V — Security & Operations**
34. [Security Architecture](#34-security-architecture)
35. [Logging Strategy](#35-logging-strategy)
36. [Monitoring Strategy](#36-monitoring-strategy)
37. [Performance Strategy](#37-performance-strategy)
38. [Scalability Strategy](#38-scalability-strategy)

**Part VI — Delivery**
39. [Deployment Architecture](#39-deployment-architecture)
40. [Docker Architecture](#40-docker-architecture)
41. [CI/CD Pipeline](#41-cicd-pipeline)
42. [Testing Strategy](#42-testing-strategy)
43. [Documentation Standards](#43-documentation-standards)
44. [Git Workflow](#44-git-workflow)
45. [Branching Strategy](#45-branching-strategy)
46. [Release Strategy](#46-release-strategy)

**Part VII — Closing the Loop**
47. [Risk Assessment](#47-risk-assessment)
48. [Open Source Libraries](#48-open-source-libraries)
49. [Design Tradeoffs](#49-design-tradeoffs)
50. [Implementation Milestones](#50-implementation-milestones)

Appendix A. [Glossary](#appendix-a-glossary)

---

## 1. Executive Summary

SENTINEL-X is a converged cybersecurity situational-awareness platform that fuses a modern **AI-assisted Security Operations Center (SOC)** with a **real-time Digital Twin** of the physical environment the organization operates in. Where conventional SOC tooling reduces an enterprise to tables, log lines, and static dashboards, SENTINEL-X represents it as a navigable, living model — buildings, floors, rooms, and the assets inside them — overlaid with live security state, so an analyst can move from "an alert fired" to "this switch, in this network closet, on this floor, is compromised" in a single glance rather than several queries.

The platform is built around two tightly integrated pillars:

- **Pillar 1 — AI Security Operations Center**: threat detection, incident response, asset inventory, vulnerability management, threat intelligence, network monitoring, and an AI Analyst that explains, summarizes, and helps investigate security events in natural language.
- **Pillar 2 — Digital Twin**: a spatial, interactive 3D representation of the organization's physical footprint, mapping every monitored asset to a real-world location and exposing environmental and occupancy context alongside its security posture.

Version 1 targets a single-tenant, on-premise-or-private-cloud deployment for a mid-to-large enterprise security team (roughly 5–50 SOC seats), built on a modular-monolith backend (FastAPI/PostgreSQL/Redis/Celery) and a feature-based React/TypeScript frontend using React Three Fiber for the twin. The architecture is deliberately **"microservices-ready, not microservices-first"**: bounded contexts are enforced in code from day one so the highest-scaling-differential component — the AI inference subsystem — can be extracted into a standalone service without a rewrite.

This document is the architectural blueprint for that build: requirements, system design, data model, API and event contracts, design system, security posture, delivery pipeline, and a phased implementation plan. It intentionally contains **no application code** — its purpose is to be reviewed, challenged, and signed off by an engineering team before a single line of implementation is written.

## 2. Product Vision

**Vision statement:** *Security operations should feel like exploring a place, not reading a report.*

Traditional SOC platforms (SIEMs, XDR consoles, ticket-based case management) are built around the query — the analyst asks a question, gets a table back, and must mentally reconstruct "where" the answer lives in the real organization. This is cognitively expensive and a major contributor to alert fatigue and slow mean-time-to-respond (MTTR): a switch flagged as compromised is just a hostname and an IP until someone remembers, or looks up, that it sits in the Floor 3 network closet next to the server room with restricted badge access.

SENTINEL-X inverts this. The **Digital Twin is the primary navigation surface**, and the SOC's data — assets, alerts, vulnerabilities, network topology, threat intelligence — is projected onto it as an overlay. An analyst does not start by searching logs; they start by looking at the building, seeing which floor is "glowing red," and drilling in. The SOC's analytical depth (MITRE ATT&CK mapping, IOC correlation, investigation workspaces, AI-assisted root cause analysis) remains fully available underneath — the twin is a *lens*, not a replacement for rigorous SOC workflows.

**Guiding principles for every feature decision:**

| Principle | What it means in practice |
|---|---|
| Real-time first | State changes (a new alert, a device going offline) should be visible within ~1 second, not on next page refresh. |
| Beautiful but practical | Every visual element must answer a question faster than a table would, or it doesn't belong (see §31, §32). |
| Enterprise-grade | RBAC, audit trails, and data integrity are core features, not add-ons. |
| Scalable & modular | New building types, sensor types, or detection models are additive, not architectural surgery. |
| Secure by design | SENTINEL-X is a security product; a vulnerability in SENTINEL-X itself is a worst-case scenario (see §34). |
| AI-assisted, not AI-dependent | The platform is fully usable with AI features disabled; AI accelerates analysts, it does not replace their judgment or act autonomously without approval. |

The two pillars are designed so neither is a "skin" on the other: the Digital Twin has genuine security telemetry driving it, and the SOC has genuine spatial context enriching it. Removing either pillar should degrade the product, not merely its aesthetics.

## 3. Business Goals

| Goal | Description | Primary Metric |
|---|---|---|
| Reduce Mean Time to Detect / Respond | Spatial context and AI triage should shorten the path from "signal fires" to "analyst takes correct action." | MTTD, MTTR (baseline vs. post-adoption) |
| Unify physical and digital security context | Break the silo between IT/network security teams and facilities/physical security teams by sharing one situational picture. | % of incidents with physical-context data attached |
| Lower analyst cognitive load | AI-assisted summarization and a spatial UI should reduce manual queries needed per investigation. | Avg. clicks/queries per incident resolved |
| Widen the audience for security posture | Give non-specialists (executives, facilities managers) a legible view of risk without requiring SIEM query literacy. | Stakeholder-reported comprehension (survey) |
| Build a modular, industry-adaptable platform | The same core should serve data centers, corporate campuses, and light industrial/OT sites with different room/asset taxonomies. | Time to onboard a new site type |
| Differentiate in a crowded SOC/XDR market | Compete on experience and unification, not just detection coverage, where most incumbents already compete. | Win/loss commentary in evaluations |

These goals directly shape scope decisions throughout this document — most visibly the MVP cut in §7, which prioritizes features that most directly serve MTTD/MTTR and unification over novel-but-lower-leverage capabilities (full BIM import, AR walkthroughs) deferred to §8.

## 4. User Personas

Each persona maps to a role in §20 and drove the functional requirements in §5.

**Security Analyst (Tier 1/2 SOC) — "First responder to the queue"**
- Goals: Triage the alert queue quickly, avoid false-positive chasing, escalate correctly.
- Primary modules: Dashboard, Security Events, AI Analyst, Digital Twin (asset location lookup).
- Success looks like: fewer minutes per alert triaged, fewer missed escalations.

**SOC Engineer — "Keeps the platform itself healthy"**
- Goals: Tune detection rules, manage integrations/data sources, keep ingestion pipelines healthy.
- Primary modules: Settings, Network Monitoring, Audit Logs, Monitoring dashboards (Grafana).
- Success looks like: low false-positive rate, high data-source uptime.

**Incident Responder — "Owns the incident from open to closed"**
- Goals: Reconstruct attack timelines, coordinate response, document root cause.
- Primary modules: Incident Timeline, Investigation Workspace, MITRE ATT&CK Mapping, AI Analyst (root cause / attack chain explanation).
- Success looks like: complete, defensible incident timelines; fast root-cause identification.

**Security Manager / CISO — "Needs the picture, not the pixels"**
- Goals: Understand organizational risk posture, report upward, justify budget/headcount.
- Primary modules: Dashboard, Reporting (executive report generation), Risk overlays on the Digital Twin.
- Success looks like: can answer "are we OK?" in one glance and justify it in one exported report.

**Network Engineer — "Owns the wires and the packets"**
- Goals: Validate topology, correlate security alerts with network health, spot misconfigurations.
- Primary modules: Network Monitoring, Network Graph, Animated Packet Flow, Asset Inventory.

**IT Administrator — "Keeps assets accounted for"**
- Goals: Maintain accurate asset inventory, manage user accounts and access, patch compliance.
- Primary modules: Asset Inventory, User Management/RBAC, CVE Database, Vulnerability Scanner.

**Red Team Operator — "Simulates the adversary"**
- Goals: Validate detection coverage, see what the SOC would (or wouldn't) catch.
- Primary modules: MITRE ATT&CK Mapping, IOC Management, Threat Hunting, Security Events (as a validation surface).

**Blue Team Operator — "Hunts and hardens"**
- Goals: Proactively hunt for undetected threats, harden based on findings.
- Primary modules: Threat Hunting, Investigation Workspace, CVE Database, Vulnerability Scanner.

**Student (Demo Mode) — "Learning the SOC analyst workflow"**
- Goals: Explore realistic SOC and digital-twin workflows without touching production data.
- Primary modules: All modules, backed by a sandboxed synthetic dataset (§7, §42) rather than live infrastructure.
- Constraint: strictly read-only outside their own sandbox; cannot affect real assets or other tenants' data.

## 5. Functional Requirements

Requirements use MoSCoW prioritization (**M**ust / **S**hould / **C**ould / **W**on't-this-version). IDs are stable identifiers for traceability into test plans and the milestone plan in §50.

### 5.1 SOC Modules

| ID | Requirement | Priority |
|---|---|---|
| FR-DASH-1 | System shall present a role-aware landing dashboard summarizing open alerts, incident count by severity, asset health, and top risk areas of the Digital Twin. | M |
| FR-DASH-2 | Dashboard widgets shall be re-arrangeable and persist layout per user. | C |
| FR-ASSET-1 | System shall maintain a searchable inventory of all digital and physical assets with type, owner, location, and risk score. | M |
| FR-ASSET-2 | Asset records shall auto-link to their Digital Twin placement (building/floor/room). | M |
| FR-ASSET-3 | System shall support bulk import of assets (CSV) and manual CRUD. | M |
| FR-TI-1 | System shall ingest and normalize external threat intelligence feeds (STIX/TAXII-compatible). | M |
| FR-TI-2 | System shall correlate ingested IOCs against observed events in near real time. | M |
| FR-VULN-1 | System shall run and schedule vulnerability scans against registered assets. | M |
| FR-VULN-2 | Vulnerability findings shall be enriched with CVE/CVSS data and mapped to affected assets. | M |
| FR-VULN-3 | System shall compute a composite risk score per asset from vulnerability + exposure + criticality. | M |
| FR-NET-1 | System shall visualize live network topology as an interactive graph. | M |
| FR-NET-2 | System shall animate packet/flow volume between nodes (aggregated, not full packet capture, in V1). | S |
| FR-MITRE-1 | Detected techniques shall be mapped to MITRE ATT&CK tactics/techniques and shown on a navigator-style matrix. | M |
| FR-IOC-1 | System shall provide CRUD and search over Indicators of Compromise with source attribution and confidence. | M |
| FR-CVE-1 | System shall provide a searchable local CVE database, kept in sync with NVD. | M |
| FR-EVT-1 | System shall ingest, normalize, and store security events from multiple sources with a common schema. | M |
| FR-EVT-2 | Events exceeding a configurable risk threshold shall generate Alerts. | M |
| FR-INC-1 | Alerts shall be groupable into Incidents with a reconstructed, time-ordered timeline. | M |
| FR-INV-1 | System shall provide an Investigation Workspace correlating events, assets, IOCs, and AI findings for a given incident. | M |
| FR-HUNT-1 | System shall support ad hoc, saved, and scheduled threat-hunting queries across historical event data. | S |
| FR-AI-1 | AI Analyst shall generate a natural-language explanation of any alert or incident on request. | M |
| FR-AI-2 | AI Analyst shall propose (not execute) a MITRE ATT&CK mapping and root-cause hypothesis for incidents. | M |
| FR-AI-3 | AI Analyst shall support natural-language search over events/assets ("show failed logins from Building 2 in the last hour"). | S |
| FR-AI-4 | AI Analyst shall generate a draft executive report from a date range or incident set, subject to analyst review before export. | S |
| FR-REP-1 | System shall export PDF/Word incident and executive reports. | S |
| FR-AUDIT-1 | Every privileged action (user/role change, scan trigger, IOC edit, report export) shall be recorded in an immutable audit log. | M |
| FR-UM-1 | Administrators shall manage users, roles, and permission assignments. | M |
| FR-SET-1 | Administrators shall configure integrations, notification channels, and detection thresholds. | M |

### 5.2 Digital Twin Modules

| ID | Requirement | Priority |
|---|---|---|
| FR-DT-1 | System shall model a spatial hierarchy: Building → Floor → Room/Zone (server room, office, network closet, IoT zone, parking, lab, data center). | M |
| FR-DT-2 | Each Room shall contain placed Objects (servers, workstations, firewalls, switches, routers, APs, IoT devices, sensors, cameras, printers, displays) with position within the room. | M |
| FR-DT-3 | Every Object shall expose metadata: status, health, power state, risk score, network status, connected users/devices, active alerts, and telemetry/sensor history. | M |
| FR-DT-4 | Users shall navigate the 3D building interactively (orbit, floor isolation/toggle, top-down floor-plan mode). | M |
| FR-DT-5 | Object color/state in the 3D view shall reflect live security/health status (e.g., pulsing red for active alert). | M |
| FR-DT-6 | System shall support multiple buildings/sites within one organization. | S |
| FR-DT-7 | System shall expose a historical "timeline replay" of twin state for a selected time window. | S |
| FR-DT-8 | System shall support environmental/occupancy overlays where sensor data exists (V1: ingested/simulated; live ESP32 ingestion is roadmap, see §8). | C |

### 5.3 Visualization

| ID | Requirement | Priority |
|---|---|---|
| FR-VIS-1 | System shall render an interactive 3D building view (React Three Fiber). | M |
| FR-VIS-2 | System shall render an interactive network graph (force-directed, D3.js). | M |
| FR-VIS-3 | System shall render threat heatmaps over floor plans. | S |
| FR-VIS-4 | System shall provide historical analytics charts (trend lines, distributions) for events/vulnerabilities. | M |
| FR-VIS-5 | System shall provide a scrubbable timeline-replay control for both SOC events and twin state. | S |

Full requirement-to-test traceability is maintained outside this document in the QA test-plan register; this SDD fixes IDs and priority only.

## 6. Non-Functional Requirements

| ID | Category | Requirement | Target |
|---|---|---|---|
| NFR-PERF-1 | Performance | Dashboard initial load (cached auth) | < 2.0s p95 |
| NFR-PERF-2 | Performance | REST API response time | < 300ms p95 (excl. long-running scans/reports) |
| NFR-PERF-3 | Performance | WebSocket event delivery (server publish → client receive) | < 200ms p95 |
| NFR-PERF-4 | Performance | Digital Twin frame rate, single-floor view, typical asset density | 60fps target, 30fps floor |
| NFR-SCALE-1 | Scalability | Concurrent SOC seats supported (V1) | 50 concurrent users |
| NFR-SCALE-2 | Scalability | Assets/devices modeled per deployment (V1) | 10,000 |
| NFR-SCALE-3 | Scalability | Security events ingested per day (V1) | 5,000,000 |
| NFR-AVAIL-1 | Availability | Core SOC (non-twin) functionality uptime | 99.5% (V1), 99.9% (V2 w/ HA, see §38) |
| NFR-AVAIL-2 | Availability | Graceful degradation | Digital Twin failure must not block SOC dashboard/alerting |
| NFR-SEC-1 | Security | Alignment with OWASP ASVS Level 2 controls | Full alignment by V1 GA |
| NFR-SEC-2 | Security | Data encrypted in transit | TLS 1.2+ everywhere, no exceptions |
| NFR-SEC-3 | Security | Data encrypted at rest | DB volume + backup encryption |
| NFR-USE-1 | Usability/Accessibility | WCAG conformance | WCAG 2.1 AA for all SOC screens (twin exempt from color-contrast rules that would break status-color semantics, see §28) |
| NFR-MAINT-1 | Maintainability | Backend test coverage (unit+integration) | ≥ 80% |
| NFR-MAINT-2 | Maintainability | Frontend test coverage (critical paths) | ≥ 70% |
| NFR-OBS-1 | Observability | Golden-signal metrics exported for every service | 100% of services instrumented (§36) |
| NFR-COMPL-1 | Compliance (aspirational, V1 posture only) | Architecture should not preclude future SOC 2 Type II / ISO 27001 certification | Design review checklist, not certification itself |

Non-functional requirements are treated as **first-class acceptance criteria** — a feature that meets its functional requirement but violates its paired NFR (e.g., an endpoint that "works" but takes 4 seconds) is not considered done.

## 7. Version 1 MVP Scope

The full feature surface described in the project brief is intentionally larger than any V1 should attempt — see the scope-creep risk in §47. V1 scope was cut using one rule: **ship the smallest slice that lets a real analyst run a real triage-to-incident workflow end to end, with the twin as a genuinely useful, not decorative, part of that workflow.**

### In Scope for V1

**SOC:** Dashboard, Asset Inventory, Security Events, Alerts, Incident Timeline, Investigation Workspace (core correlation view), Vulnerability Scanner (scheduled + on-demand, CVE/CVSS enrichment), Threat Intelligence (feed ingestion + IOC correlation), IOC Management, local CVE Database, MITRE ATT&CK mapping (read/navigator view), AI Analyst (alert/incident explanation, MITRE mapping suggestion, natural-language search — cloud-hosted LLM behind the provider-agnostic adapter from §14), RBAC, Authentication (incl. MFA for privileged roles), Audit Logs, User Management, Settings.

**Digital Twin:** Up to 3 buildings, multi-floor, Room/Zone modeling; full object catalog from the brief, manually placed (drag-and-place editor) or imported via structured JSON/CSV; live status/health/risk overlay on 3D + floor-plan (top-down) views; telemetry displayed from ingested sources (agent/API-pushed) — **no live ESP32 hardware integration in V1**.

**Visualization:** Interactive 3D building, network graph, basic heatmap, live device status, historical charts.

**Platform:** Demo Mode with synthetic dataset for the Student persona.

### Explicitly Out of Scope for V1 (see §8 Roadmap)

| Deferred item | Why it's deferred |
|---|---|
| ESP32 live sensor ingestion | Hardware integration and provisioning workflow is a separate project surface; V1 proves the software model first. |
| Local LLM via Ollama as default | Cloud LLM adapter ships first for reliability/quality; local-model path is built behind the same interface (§14) but graduated to default only after eval. |
| Full Timeline Replay scrubbing across both pillars simultaneously | High engineering cost for a feature analysts will use occasionally; V1 ships event-only timeline, twin snapshot-replay is V1.1. |
| Automated (non-human-approved) response actions (e.g., auto-isolation) | Deliberately excluded on safety grounds, not just scope — see §34, §47. |
| Multi-tenant SaaS mode | V1 is single-tenant by design; multi-tenancy affects the data model pervasively enough to warrant its own phase. |
| AR/VR walkthrough, full BIM/IFC import | High effort, unproven demand until core product validated. |

This in/out split is the single most important scope artifact in this document — every later section assumes it.

## 8. Future Roadmap

| Phase | Theme | Representative Capabilities |
|---|---|---|
| V1.1 | Twin depth | Digital Twin timeline replay, floor-plan import improvements, expanded object catalog |
| V1.2 | Local AI | Ollama-backed local LLM as a selectable/default AI Analyst backend (§14), on-prem inference for data-sensitive customers |
| V2.0 | Physical sensing | ESP32-based occupancy and environmental sensor ingestion, real-time environmental overlays (temperature, humidity, door/motion) |
| V2.1 | Automation (guarded) | SOAR-style playbook automation for low-risk, reversible actions, always behind explicit human approval gates |
| V2.2 | Multi-site federation | Multiple sites/tenants under one pane of glass, cross-site correlation |
| V3.0 | Ecosystem | Integration marketplace (SIEM/EDR/ticketing connectors), mobile companion app, AR walkthrough mode |
| V3.x | Advanced modeling | BIM/IFC import for accurate floor plans, ML-driven anomaly baselines per room/zone |

Each phase is gated on the previous phase's NFRs being met in production, not just calendar time — the roadmap is a sequencing tool, not a delivery-date commitment.

---

## 9. System Architecture

### 9.1 Architectural Style

**Decision: Modular Monolith (backend) with enforced bounded contexts, not microservices from day one.**

| | Microservices-first | Modular Monolith (chosen) |
|---|---|---|
| Team velocity (small team, V1) | Slower — service boilerplate, inter-service contracts, distributed debugging | Faster — one deploy unit, one debugger, shared transactions where genuinely needed |
| Operational overhead | High (service mesh/discovery, N deployments, N on-call surfaces) | Low (one deployable, one DB to operate in V1) |
| Data consistency (asset ↔ twin ↔ risk score) | Requires sagas/eventual consistency across services | Native DB transactions within bounded contexts |
| Scaling differentiated workloads (AI inference vs. CRUD) | Native, but paid for everywhere even where not needed | Must extract selectively (see below) |
| Long-term flexibility | High, but often never realized before a rewrite is needed anyway | Preserved *if* boundaries are enforced in code, not just convention |

**Rationale:** SENTINEL-X's V1 scale target (§6: 50 concurrent users, 10K assets, 5M events/day) does not require independent scaling of most subsystems — it requires **one subsystem** (AI inference) to scale independently, because it has a fundamentally different resource profile (GPU/CPU-bound batch or streaming inference vs. I/O-bound CRUD). The architecture therefore uses a modular monolith for the CRUD/API surface, with the AI subsystem run as a **separately deployable worker pool from day one** (still part of the same codebase/repo, different deployment unit) — see §14. This gives most of microservices' scaling benefit where it actually matters, without paying its operational tax everywhere else.

Bounded contexts (enforced via package/module boundaries and code-review lint rules, not just folder convention) map onto later sections:

- **Identity** (§18–20) — users, roles, permissions, sessions
- **Asset & Digital Twin** (§15–17) — buildings/floors/rooms/objects, telemetry
- **Detection & Response** (§5.1) — events, alerts, incidents, IOCs, CVEs, MITRE mapping
- **AI/Analytics** (§14) — model inference, LLM adapter, RAG index
- **Reporting** — report generation, export
- **Audit** — cross-cutting, write-only from every other context

### 9.2 Layering (Clean Architecture)

Each backend bounded context follows the same internal layering, enforced by import-direction linting (inner layers may not import outer layers):

```
Router (FastAPI, HTTP/WS boundary)
   -> Schema (Pydantic DTOs - request/response contracts)
      -> Service / Use-Case (application logic, orchestration)
         -> Domain Model (entities, value objects, business rules)
            -> Repository Interface (abstract persistence contract)
               -> Repository Implementation (SQLAlchemy)
```

**Alternative considered:** a "fat router" pattern (FastAPI routes directly calling SQLAlchemy) — rejected because it collapses application logic and persistence, making the AI/reporting contexts (which need to reuse the same use-cases the API exposes — e.g., "get incident context" is used by both the REST endpoint and the AI Analyst's RAG retrieval) duplicate logic instead of sharing a service layer.

### 9.3 Communication Patterns

| Pattern | Used for | Why |
|---|---|---|
| Synchronous REST | CRUD, queries, anything needing an immediate response | Simplicity, cacheable, OpenAPI tooling (§21) |
| WebSocket push | Alerts, twin state deltas, packet-flow animation, AI streaming responses | Sub-second delivery requirement (NFR-PERF-3) rules out polling |
| Async task queue (Celery) | Vulnerability scans, report generation, CVE feed sync, batch AI enrichment | Long-running or schedulable work must not block request/response cycles |
| Redis Pub/Sub | Fan-out of WS messages across horizontally scaled API instances | Decouples "who published an event" from "who has the WS connection" (§22, §38) |

System Architecture is elaborated visually in §10 (high level) and §11 (component level).

## 10. High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Client Layer"]
        SPA["React SPA TypeScript
Dashboard - Digital Twin - Investigation"]
    end

    subgraph Edge["Edge / Gateway"]
        NGINX["NGINX
TLS Termination - Reverse Proxy - Static Assets"]
    end

    subgraph App["Application Layer FastAPI"]
        REST["REST API"]
        WSG["WebSocket Gateway"]
    end

    subgraph Async["Async Processing"]
        CeleryW["Celery Workers"]
        Beat["Celery Beat Scheduler"]
    end

    subgraph AISubsys["AI Subsystem, independently scaled"]
        ML["ONNX / Scikit-learn Detection Models"]
        LLM["LLM Adapter: Ollama or Cloud API"]
    end

    subgraph Data["Data Layer"]
        PG[("PostgreSQL + TimescaleDB")]
        Redis[("Redis: Cache - Broker - Pub/Sub")]
    end

    subgraph Obs["Observability"]
        Prom["Prometheus"]
        Graf["Grafana"]
    end

    subgraph Ext["External Feeds"]
        CVE["NVD / CVE Feed"]
        TI["Threat Intel Feeds"]
        ESP["ESP32 Sensors, Future V2"]
    end

    SPA -->|HTTPS| NGINX
    SPA -->|WSS| NGINX
    NGINX --> REST
    NGINX --> WSG
    REST --> PG
    REST --> Redis
    REST --> ML
    REST --> LLM
    REST -->|enqueue| CeleryW
    WSG --> Redis
    CeleryW --> PG
    CeleryW --> ML
    CeleryW --> LLM
    Beat --> CeleryW
    CVE --> CeleryW
    TI --> CeleryW
    ESP -. future .-> REST
    REST --> Prom
    CeleryW --> Prom
    Prom --> Graf
```

**Legend / reading notes:**
- Solid arrows are live-in-V1 data paths; the dotted arrow (ESP32) is the V2 sensor-ingestion path described in §8.
- The AI subsystem is drawn as its own subgraph because it is deployed as a separate worker pool (§9.1, §14) even though it lives in the same repository as the rest of the backend.
- NGINX is the single ingress point for both HTTP and WebSocket traffic, terminating TLS before anything reaches the application layer (§34).

## 11. Component Diagram

```mermaid
flowchart LR
    subgraph FE["Frontend - apps/web"]
        direction TB
        FDash["feature: dashboard"]
        FAssets["feature: assets"]
        FTwin["feature: digital-twin"]
        FEvents["feature: events-incidents"]
        FTI["feature: threat-intel"]
        FAI["feature: ai-analyst"]
        FAdmin["feature: admin"]
        Shared["shared: ui-kit / hooks / api-client"]
    end

    subgraph BE["Backend - apps/api"]
        direction TB
        RAuth["router: auth"]
        RAssets["router: assets"]
        RTwin["router: digital-twin"]
        REvents["router: events-incidents"]
        RTI["router: threat-intel"]
        RAI["router: ai-analyst"]
        RAdmin["router: admin"]
        Svc["service layer: use-cases"]
        Repo["repository layer"]
    end

    FE -->|REST / WS| BE
    RAuth --> Svc
    RAssets --> Svc
    RTwin --> Svc
    REvents --> Svc
    RTI --> Svc
    RAI --> Svc
    RAdmin --> Svc
    Svc --> Repo
    Repo --> DB[("PostgreSQL")]
    Svc --> Cache[("Redis")]
```

Each frontend `feature/*` module owns its own routes, components, and Zustand slice, and consumes exactly one backend bounded context through a typed API client generated from the OpenAPI schema (§21) — this keeps the two component diagrams (frontend features, backend routers) in 1:1 correspondence, which is deliberate: it means a new SOC module is "add one feature folder + one router," not a cross-cutting change.

## 12. Frontend Architecture

**Decision: Feature-based (feature-sliced) architecture over a flat pages/components split or strict Atomic Design.**

| Approach | Pros | Cons | Verdict |
|---|---|---|---|
| Flat pages/components | Simple to start | Collapses under the number of domains here (9+ SOC modules + twin); shared state leaks across unrelated features | Rejected |
| Atomic Design (atoms/molecules/organisms) | Good for a design-system-heavy UI library | Optimizes component *reuse taxonomy*, not domain boundaries — doesn't map to the backend's bounded contexts | Rejected as primary structure (its ideas fold into `shared/ui`, §27) |
| Feature-based / feature-sliced | Mirrors backend bounded contexts 1:1 (§11); each feature owns its routes, state slice, and API calls; enables code-splitting per feature | Requires discipline to avoid feature-to-feature imports | **Chosen** |

### Layering

```
apps/web/src/
  app/          - providers, router, global layout, theming
  pages/        - thin route components composing features
  features/     - one folder per bounded context (dashboard, assets, digital-twin,
                  events, threat-intel, ai-analyst, admin)
  entities/     - shared domain types/models (Asset, Incident, TwinObject...), no UI
  shared/       - ui-kit (shadcn/ui wrappers), hooks, api-client, utils
```

Rule enforced by lint (import boundaries): `features/*` may import `entities/*` and `shared/*`, but never another `features/*` directly — cross-feature communication goes through shared state (Zustand, §24) or route navigation, never direct imports. This is the frontend analogue of the backend's bounded-context enforcement in §9.

### Key decisions

- **TypeScript strict mode** everywhere; `any` banned by lint except in explicitly justified escape hatches.
- **Code-splitting per feature** via `React.lazy` — the Digital Twin feature (Three.js/R3F payload) is the largest bundle by far and must not block first paint of the SOC dashboard for users who never open the twin.
- **Server state vs. client state** is a hard architectural line, detailed in §24.
- **Routing** via React Router v6 data routers, enabling route-level data loaders that pair naturally with TanStack Query's cache.

## 13. Backend Architecture

Backend implements the Clean Architecture layering from §9.2 inside a single FastAPI application (plus the separately-deployed AI worker pool, §14). Key subsystems:

**Dependency Injection:** FastAPI's `Depends()` system is used throughout — repositories and services are provided via factory functions, allowing test suites to substitute in-memory/fake repositories without touching route code. This is the mechanism that makes the Repository Pattern (§9.2) actually testable rather than aspirational.

**Repository Pattern:** every domain aggregate (Asset, Incident, TwinObject, etc.) is accessed through an abstract repository interface (Python `Protocol`), with a SQLAlchemy implementation.

*Alternative considered:* calling SQLAlchemy directly from services (no repository interface). *Tradeoff:* saves an indirection layer, but couples business logic to ORM specifics and makes swapping persistence (or writing fast unit tests against fakes instead of a test DB) much harder. *Recommendation:* keep the repository interface — the cost (one extra interface per aggregate) is small and paid once; the benefit (testability, §42) compounds across the project's life.

**WebSocket Gateway:** a dedicated subsystem (not just ad hoc `@app.websocket` handlers scattered across routers) that owns the connection registry, authentication handshake, topic subscription (per building, per incident, global), and Redis-Pub/Sub-based fan-out so any API instance can publish to any connected client regardless of which instance holds that TCP connection. Detailed in §22.

**Async Task Queue (Celery + Redis broker):** used for anything that (a) takes more than ~1s, (b) needs scheduling (Celery Beat), or (c) should be retried on failure — vulnerability scans, CVE/threat-intel feed sync, report generation, and batch AI enrichment jobs.

**Validation boundary:** Pydantic v2 models are the *only* place external input is trusted to become internal types — every router parameter, request body, and WS message is validated at the edge before reaching the service layer (this is also the primary defense described in §34.2).

**Backend module map** (one Python package per bounded context, mirroring §9.1): `identity/`, `assets_twin/`, `detection/` (events, alerts, incidents, IOC, CVE, MITRE), `ai/`, `reporting/`, `audit/`, plus `shared/` (DB session, config, common schemas).

## 14. AI Architecture

SENTINEL-X's AI surface has two genuinely different subsystems that are easy to conflate but must be architected separately:

### 14.1 Detection Models (classical ML)

Anomaly/threat classification on structured event and network-flow features (Scikit-learn for baseline models — e.g., Random Forest / Isolation Forest — with a path to PyTorch for sequence/deep models as the roadmap's ML sophistication grows). Trained models are exported to **ONNX** for serving.

*Decision: ONNX Runtime for serving, not native PyTorch/sklearn inference in the request path.*
*Alternative considered:* serving the native framework runtime directly.
*Tradeoff:* native serving is simpler to set up but ties inference latency/footprint to the training framework and complicates running multiple model types (sklearn + PyTorch) behind one consistent serving interface.
*Recommendation:* ONNX Runtime — framework-agnostic, materially faster CPU inference than native PyTorch for the tabular/classical models that dominate V1, and a single serving interface regardless of what produced the model.

### 14.2 AI Analyst (LLM-based)

Natural-language explanation, summarization, root-cause narrative, and report drafting (FR-AI-1..4). Architected as a **provider-agnostic adapter** behind one internal interface (`LLMProvider.complete(prompt, context) -> response`), with two interchangeable implementations:

- **Cloud LLM API** (V1 default) — best quality/latency tradeoff with no local GPU requirement.
- **Ollama-served local model** (roadmap default candidate, §8) — for data-sensitive deployments that cannot send security event data to a third-party API.

This Strategy-pattern adapter is the single most important AI architecture decision in the document: it means the choice of model provider is a **configuration change, not a code change**, and it is what makes "future support for local LLMs via Ollama" (an explicit brief requirement) a natural extension rather than a rewrite.

**Grounding (RAG):** the AI Analyst does not free-associate over raw chat history — it retrieves relevant, structured context (the incident's events, involved assets, matched IOCs/CVEs, and MITRE technique candidates) via the same service layer the REST API uses (§9.2, §13) and constructs a grounded prompt from it. This keeps the AI's output traceable to real platform data rather than model-invented detail, and reuses application logic instead of duplicating "how do I fetch incident context" in two places.

### 14.3 AI Security (see also §34.6)

An AI Analyst that ingests security event/log data is, by construction, ingesting attacker-influenced content — a crafted log line or alert field is exactly the kind of input a prompt-injection attack would use. Architecture-level mitigations:

- Retrieved context is passed to the LLM as clearly delimited **data**, never concatenated as if it were instructions.
- The AI Analyst has **no ability to take action** — it can only read (via the service layer) and respond in natural language or structured suggestion fields (e.g., a proposed MITRE technique ID). Any action a human takes based on its output goes through the normal RBAC-gated API paths, not an AI-triggered execution path.
- Output rendered in the UI is treated as untrusted text for rendering purposes (sanitized/escaped, never injected as raw HTML) even though it is "our own" AI, because its content is influenced by ingested attacker data.
- Every AI Analyst response is labeled in the UI as AI-generated and includes the underlying evidence it cited, so an analyst can verify rather than blindly trust it.

### 14.4 Batch vs. Real-Time Inference

Detection scoring on ingested events runs inline in the ingestion path (must complete within the alerting SLA). Report generation, executive summaries, and bulk re-scoring after a model update run as Celery jobs. This split is a direct consequence of the NFR-PERF-3 (200ms WS delivery) budget — an LLM call for every single ingested event would blow that budget by orders of magnitude, so only the classical ONNX models run inline; LLM invocation is triggered explicitly (analyst asks for an explanation) or asynchronously (report generation).

## 15. Digital Twin Architecture

### 15.1 Spatial Data Model

Hierarchy: `Site -> Building -> Floor -> Room/Zone -> Object`, stored as an adjacency-list model (each row has a `parent_id`) with recursive CTEs for hierarchy queries.

*Alternative considered:* materialized path or nested-set models (common for deep/large trees). *Tradeoff:* both add write-time complexity (nested sets require renumbering on insert; materialized paths require path rewrites on move) in exchange for faster subtree reads. *Recommendation:* adjacency list — building hierarchies are shallow (4-5 levels) and shallow-and-wide, not deep-and-narrow, so a recursive CTE's cost is negligible, and the adjacency list keeps inserts/moves (re-parenting a room during a floor-plan edit) O(1).

### 15.2 3D Scene <-> Data Model Mapping

The React Three Fiber scene graph mirrors the data hierarchy directly: a `<Building>` component maps to a Building row, containing `<Floor>` components (toggleable visibility/opacity for "peel back the building" views), containing `<Room>` groups, containing `<TwinObject>` meshes keyed by object ID. This 1:1 mapping (data hierarchy = scene graph hierarchy) is what makes real-time updates tractable: a WS message carrying `{ object_id, status: "critical" }` updates exactly one keyed mesh's material, with no scene-graph traversal or rebuild.

### 15.3 Real-Time State Sync

Telemetry/status changes arrive over the same WebSocket Gateway as SOC alerts (§13, §22), scoped to a `twin:{building_id}` topic. The frontend merges deltas into a Zustand store keyed by object ID (§24); React Three Fiber re-renders only the affected mesh via React's normal reconciliation — full scene reloads are never triggered by a status update.

### 15.4 Performance at Scale (NFR-PERF-4)

With up to 10,000 assets (NFR-SCALE-2) potentially represented as twin objects, naively rendering every object as a unique mesh would not hit the 60fps target. Mitigations, in order of impact:

1. **Instancing** — visually identical repeated objects (e.g., 200 identical workstations in an office floor) render as one `InstancedMesh` with per-instance transforms/colors, not 200 draw calls.
2. **Floor-level culling** — only the active floor (plus a low-poly "ghost" of adjacent floors for context) is rendered at full detail; other floors collapse to placeholder geometry until selected.
3. **Level of Detail (LOD)** — objects beyond a camera-distance threshold swap to simplified geometry (a rendering-only concern; underlying data is unaffected).
4. **Frustum culling** (Three.js default) and **lazy asset loading** (`React.Suspense` around the twin feature bundle, §12) for anything off-screen or not-yet-navigated-to.

This is a case where "beautiful but practical" (§2) is enforced technically, not just aesthetically: the LOD/instancing strategy exists specifically so the twin doesn't become the platform's performance bottleneck (tracked as a named risk in §47).

### 15.5 Future Sensor Integration (Not V1)

The metadata schema for every Object already includes `telemetry` and `sensor_data` fields (per the brief) so that when ESP32-based occupancy/environmental sensors arrive in V2 (§8), they populate existing columns/relations rather than requiring a schema migration that touches the whole Object model — this is the specific piece of "architect for it now, build it later" the brief calls for.

---

## 16. Database Design

**Primary store: PostgreSQL 16.** Single relational database for V1, organized into schemas mirroring the bounded contexts (§9.1): `identity`, `twin`, `detection`, `ai`, `audit`.

### 16.1 Time-Series Telemetry

Object telemetry (§15) and raw network-flow samples are high-frequency, append-mostly, and queried mostly by time range — a different access pattern from the rest of the schema.

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| Plain Postgres tables + manual time-based partitioning | No new infrastructure | Manual partition management, no built-in compression/continuous aggregates | Rejected as primary |
| Dedicated time-series DB (e.g., InfluxDB) | Purpose-built performance | A second database technology to operate, back up, and secure; joins against relational asset data become cross-database | Rejected for V1 |
| **TimescaleDB extension on the existing PostgreSQL instance** | Hypertables (automatic partitioning), native compression, continuous aggregates, and — critically — stays *inside* Postgres, so telemetry can be joined against Asset/Room tables in one query | Slightly more operational knowledge required; TimescaleDB's fuller feature set ships under the Timescale License (source-available) rather than pure Apache-2.0 — flagged for the same license review as §48 | **Chosen** |

*Justification:* at V1's target volume (NFR-SCALE-3: 5M events/day, plus telemetry) a dedicated time-series cluster is not yet justified operationally, but plain unpartitioned tables would degrade badly. TimescaleDB gets most of the benefit of a specialized store while remaining "just Postgres" for backup, access control, and query tooling — one database technology to operate, not two. Revisit a dedicated store only if telemetry volume crosses roughly 50M rows/day (tracked as a scalability trigger in §38).

### 16.2 Schema Domains

| Schema | Key Entities | Notes |
|---|---|---|
| `identity` | users, roles, permissions, role_permissions, user_roles, sessions | See §18-20 |
| `twin` | buildings, floors, rooms, twin_objects, object_telemetry (hypertable) | Adjacency list per §15.1 |
| `detection` | security_events (hypertable), alerts, incidents, incident_notes, iocs, cves, mitre_techniques, assets, vulnerabilities | Core SOC schema |
| `ai` | ai_conversations, ai_messages, ai_reports | Conversations link to an incident or a free-standing analyst query |
| `audit` | audit_log (append-only, hash-chained — see §34) | Never updated or deleted, only inserted |

### 16.3 Key Design Choices

- **JSONB for object metadata** — Twin objects and assets have a `metadata` JSONB column for type-specific attributes (a camera's resolution, a switch's port count) instead of one giant sparse table or a table-per-object-type. *Tradeoff:* JSONB sacrifices some query-planner optimization vs. dedicated columns, in exchange for schema flexibility across a genuinely heterogeneous object catalog (12+ object types per the brief) without a migration per new object type. Frequently-queried fields (status, risk_score, health) remain first-class typed columns; only type-specific extras live in JSONB.
- **Soft delete** for Assets/Objects/Users (a `deleted_at` timestamp, excluded by default scope) — audit and incident history must be able to reference an asset that has since been decommissioned.
- **Migrations via Alembic**, one migration per PR that changes schema; no manual schema edits against any environment above local dev.
- **Indexing strategy:** B-tree on all foreign keys and status/severity columns used in dashboard filters; GIN index on JSONB metadata columns that are searched; hypertable chunk exclusion (via Timescale) handles time-range queries without additional manual index work.

## 17. ER Diagram

```mermaid
erDiagram
    USER ||--o{ USER_ROLE : has
    ROLE ||--o{ USER_ROLE : assigned_to
    ROLE ||--o{ ROLE_PERMISSION : grants
    PERMISSION ||--o{ ROLE_PERMISSION : included_in
    BUILDING ||--o{ FLOOR : contains
    FLOOR ||--o{ ROOM : contains
    ROOM ||--o{ TWIN_OBJECT : houses
    TWIN_OBJECT ||--o{ OBJECT_TELEMETRY : emits
    TWIN_OBJECT |o--o| ASSET : represents
    ASSET ||--o{ SECURITY_EVENT : source_of
    SECURITY_EVENT }o--o| ALERT : triggers
    ALERT }o--o{ INCIDENT : grouped_into
    INCIDENT ||--o{ INCIDENT_NOTE : has
    INCIDENT }o--o{ MITRE_TECHNIQUE : mapped_to
    SECURITY_EVENT }o--o{ IOC : matches
    ASSET }o--o{ VULNERABILITY : affected_by
    VULNERABILITY }o--|| CVE : references
    USER ||--o{ AUDIT_LOG : performs
    USER ||--o{ AI_CONVERSATION : initiates
    AI_CONVERSATION ||--o{ AI_MESSAGE : contains
    INCIDENT ||--o{ AI_CONVERSATION : discussed_in
```

**Notes on cardinality choices:**
- `TWIN_OBJECT |o--o| ASSET` is intentionally optional-to-optional: a twin object can exist before it's linked to a formal asset record (e.g., a room's environmental sensor placeholder), and not every logical asset (a SaaS subscription, say) has a physical twin representation.
- `ALERT }o--o{ INCIDENT` is many-to-many because a single alert can later be found to belong to an incident that also absorbs other, previously-separate alerts (a common real-world correlation outcome) — modeling this as one-to-many would force premature incident assignment.
- Full column-level detail for each entity lives in the Alembic migration history, not this document — this diagram fixes relationships and cardinalities, which change rarely; column-level detail changes often and would make this diagram stale within weeks.

## 18. Authentication Strategy

| Approach | Pros | Cons | Verdict |
|---|---|---|---|
| Server-side session + cookie | Simple revocation, no token-replay window | Doesn't scale horizontally without a shared session store; awkward for future mobile/API clients | Rejected as sole mechanism |
| Long-lived JWT (single token) | Stateless, simple | Un-revocable before expiry without a blocklist — unacceptable for a security product (§34) | Rejected |
| **Short-lived JWT access token + rotating refresh token (httpOnly secure cookie)** | Stateless verification for the common case, bounded exposure window, revocable via refresh-token blocklist, horizontally scalable | Slightly more moving parts than a single token | **Chosen** |
| Full delegation to external OIDC IdP (Okta/Azure AD/Keycloak) only | Enterprise-standard, offloads credential storage entirely | Forces an IdP dependency even for small/demo deployments | **Chosen as an *option*, not the only path** |

**V1 approach:** an internal, OIDC-shaped auth service issues 15-minute access tokens (JWT, asymmetric signing) and 7-day rotating refresh tokens (httpOnly, `Secure`, `SameSite=Strict` cookie). Enterprise deployments can instead point the same auth service at an external IdP via standard OIDC (so SSO becomes a configuration choice, not a fork of the authentication code) — mirroring the provider-agnostic-adapter pattern used for the AI subsystem in §14, applied to identity.

**Additional controls:**
- **MFA (TOTP)** required for Security Manager and Admin roles (§20), optional-but-encouraged for others.
- **Password hashing:** Argon2id.
- **Session/device management:** users (and admins, for others) can view and revoke active refresh tokens/devices.
- **Brute-force protection:** rate limiting + exponential lockout on the login endpoint (§34, §37).

## 19. Authorization Strategy

| Approach | Pros | Cons | Verdict |
|---|---|---|---|
| Pure RBAC (role -> permission) | Simple to reason about and audit | Cannot express "Analyst X may only see Building A," which real deployments need (contractors, regional teams, multi-building orgs) | Insufficient alone |
| Full Relationship-Based Access Control (ReBAC, e.g., Zanzibar/OpenFGA-style) | Maximum flexibility, models arbitrary sharing graphs | Real engineering and conceptual overhead not justified by V1's org-structure complexity | Deferred to roadmap (multi-tenant SaaS phase, §8) |
| **RBAC (coarse: module/action) + ABAC (fine: data scoping by building/asset-group)** | Keeps the common case (role defines what you can *do*) simple while solving the real V1 need (what you can *see*) with a narrow, well-understood mechanism | Two systems to keep mentally straight | **Chosen** |

**Implementation:** RBAC gates *actions* ("can trigger a vulnerability scan," "can edit IOCs") via FastAPI dependency-injected permission checks at the router layer. ABAC scoping — "which buildings/asset-groups is this user allowed to see" — is enforced at the **repository layer** (§13), so every query is automatically scoped and a service-layer bug can't accidentally leak cross-scope data by forgetting a `WHERE` clause; the repository adds the scope filter, not the caller. Postgres Row-Level Security is evaluated as a defense-in-depth second layer (§34) but is not the sole enforcement point, since RLS policies are harder to unit-test than repository-layer code.

Full role -> permission mapping is in §20.

## 20. User Roles

| Role | Key Permissions | Digital Twin Access | Notes |
|---|---|---|---|
| Security Analyst | View/triage events & alerts, use AI Analyst, view twin | Read-only, all assigned buildings | Cannot edit IOCs/CVEs or manage users |
| SOC Engineer | Configure detection thresholds, manage integrations, view Audit Logs | Read-only + can edit object metadata | Platform-health focused |
| Incident Responder | Full incident/investigation CRUD, MITRE mapping edits | Read + annotate | Owns incident lifecycle |
| Security Manager | Read-only on everything, generate/export reports, view risk overlays | Read-only, all buildings | No operational actions (separation of duties) |
| Network Engineer | Network monitoring, topology, asset inventory (network assets) | Read-only + edit network object placement | Scoped to network-class assets |
| IT Administrator | Asset CRUD, patch/vuln visibility, user management (non-privileged accounts) | Read + edit placements | Cannot manage Security Manager/Admin accounts |
| Red Team Operator | IOC/MITRE read, Threat Hunting, restricted write to a sandboxed "exercise" namespace | Read-only | Exercise data is tagged and excluded from real dashboards/metrics |
| Blue Team Operator | Threat Hunting, Investigation Workspace, Vulnerability Scanner | Read-only | Same permission floor as Incident Responder minus incident-closing rights |
| Student (Demo Mode) | Read-only across a synthetic dataset only | Read-only, demo buildings only | Hard-scoped at the ABAC layer to a `demo` tenant/namespace; cannot be granted broader scope by mistake |
| Super Admin | All permissions, including role/permission management itself | Full | Break-glass account; every action doubly audited (§34, §35) |

Roles are seed data (a fixed set for V1), with permissions stored as granular rows (`role_permissions`) so adjusting *what* a role can do is a data change, not a code change — new roles beyond this table are a roadmap item once real customer org charts are observed.

## 21. API Design

**Decision: REST + WebSockets over GraphQL for V1.**

| | REST + WS (chosen) | GraphQL |
|---|---|---|
| Team/tooling familiarity | High (FastAPI generates OpenAPI automatically) | Requires new tooling (schema, resolvers) |
| Caching | Maps naturally onto TanStack Query's cache-by-key model (§24) | Needs normalized-cache libraries (Apollo/urql) for equivalent behavior |
| Flexibility for varied clients (future mobile app, §8) | Lower — may need endpoint additions per client shape | Higher — clients choose their own field selection |
| Verdict | **Chosen for V1** — the flexibility GraphQL offers isn't yet needed (single web client) and its cost (schema/resolver layer, cache tooling) isn't justified yet | Reconsider if/when the mobile companion app (§8) needs materially different data shapes than the web client |

### Conventions

- Versioned base path: `/api/v1/...`
- Resource-oriented URLs (`/incidents/{id}/notes`, not verb-based)
- Cursor-based pagination (`?cursor=...&limit=...`) for anything that can grow unbounded (events, audit log)
- Errors returned as RFC 7807 Problem Details (`type`, `title`, `status`, `detail`, `instance`)
- Rate-limit headers (`X-RateLimit-*`) on every response
- OpenAPI schema auto-generated by FastAPI is the source of truth for the typed frontend API client (generated, not hand-written)

### Representative Endpoint Catalog

| Method | Path | Description |
|---|---|---|
| POST | /api/v1/auth/login | Authenticate, issue access + refresh tokens |
| POST | /api/v1/auth/refresh | Rotate refresh token, issue new access token |
| POST | /api/v1/auth/mfa/verify | Verify TOTP code during login |
| GET | /api/v1/users | List users (Admin) |
| GET/POST | /api/v1/roles | Manage roles/permissions (Admin) |
| GET | /api/v1/assets | List/search asset inventory |
| POST | /api/v1/assets | Create asset |
| GET | /api/v1/assets/{id}/risk | Composite risk score breakdown |
| GET | /api/v1/twin/buildings | List buildings |
| GET | /api/v1/twin/buildings/{id}/floors | List floors for a building |
| GET | /api/v1/twin/objects/{id} | Object detail incl. status/health/telemetry summary |
| PATCH | /api/v1/twin/objects/{id}/placement | Move/re-parent an object (SOC Engineer+) |
| GET | /api/v1/events | Query security events (filter, cursor-paginated) |
| GET | /api/v1/alerts | List alerts |
| GET/POST | /api/v1/incidents | List/create incidents |
| POST | /api/v1/incidents/{id}/notes | Add investigation note |
| GET | /api/v1/incidents/{id}/mitre | Mapped MITRE techniques |
| GET/POST | /api/v1/iocs | Manage IOCs |
| GET | /api/v1/cves/{cve_id} | CVE detail (locally synced) |
| POST | /api/v1/vulnerabilities/scans | Trigger a scan (enqueues Celery job) |
| GET | /api/v1/vulnerabilities/scans/{id} | Scan status/results |
| POST | /api/v1/ai/explain | AI Analyst: explain an alert/incident |
| POST | /api/v1/ai/search | AI Analyst: natural-language search |
| POST | /api/v1/reports/executive | Generate executive report (async, Celery) |
| GET | /api/v1/audit-log | Query audit log (Admin, Security Manager) |

(Full OpenAPI spec is generated from code and published separately; this table is representative, not exhaustive.)

## 22. WebSocket Design

**Decision: native WebSockets (FastAPI's built-in support) with a thin custom message envelope, over Socket.IO or Server-Sent Events.**

| Option | Why not |
|---|---|
| Server-Sent Events (SSE) | One-directional (server-to-client) only; SENTINEL-X needs client-to-server messages too (subscribe/unsubscribe to a building or incident topic), which SSE would need a second channel (regular POST) to express |
| Socket.IO | Adds a protocol/abstraction layer and a JS-side dependency for behavior (rooms, ack) that plain WS + a small envelope already covers; also complicates non-JS future clients |
| **Native WebSocket + custom envelope** | Full control, no extra dependency, sufficient browser support, integrates directly with FastAPI's existing auth dependencies | **Chosen** |

### Connection Lifecycle

1. Client obtains a short-lived **WS ticket** (separate from the JWT access token, single-use, ~30s TTL) via an authenticated REST call, then opens the WS connection passing the ticket.
2. Server validates the ticket, registers the connection in the WS Gateway's connection registry, and the client sends `subscribe` messages for the topics it wants (`twin:{building_id}`, `incidents:{incident_id}`, `alerts:*` per its RBAC/ABAC scope — server-side, not trusted from the client).
3. Heartbeat ping/pong every 30s; client reconnects with exponential backoff on drop, re-subscribing to its prior topic set.

### Message Envelope

```json
{
  "type": "alert.created",
  "version": 1,
  "topic": "alerts:building-3",
  "payload": { "...": "..." },
  "ts": "2026-07-06T10:15:00Z"
}
```

### Scaling Fan-Out

Because API instances are horizontally scaled and stateless (§38), a client's WS connection may be held by instance A while the event that needs to reach it is published by instance B (e.g., a Celery worker's result). All instances subscribe to Redis Pub/Sub channels matching their locally-held topics; a publish goes App -> Redis -> every instance -> only the instances holding a matching connection actually write to their sockets. This avoids requiring load-balancer session affinity (sticky sessions), which would otherwise create an availability dependency between the LB and WS scaling.

## 23. Event Flow

### 23.1 Detection -> Alert -> Investigation

```mermaid
sequenceDiagram
    participant Src as "Event Source"
    participant API as "Ingestion API"
    participant ML as "Detection Model (ONNX)"
    participant DB as "PostgreSQL"
    participant WS as "WebSocket Gateway"
    participant UI as "Analyst UI"

    Src->>API: Raw event
    API->>API: Normalize and enrich
    API->>ML: Score event
    ML-->>API: Risk score plus classification
    API->>DB: Persist SecurityEvent
    alt Score above alert threshold
        API->>DB: Create Alert
        API->>WS: Publish alert.created
        WS-->>UI: Push notification
        UI->>API: Analyst opens investigation
        API->>DB: Fetch related events, assets, IOCs
        API-->>UI: Investigation context
        UI->>API: Request AI explanation
        API->>API: AI Analyst RAG over context, section 14
        API-->>UI: Explanation plus suggested MITRE mapping
    else Below threshold
        API->>DB: Store as informational event only
    end
```

### 23.2 Digital Twin Telemetry Update

```mermaid
sequenceDiagram
    participant Agent as "Telemetry Source"
    participant API as "Ingestion API"
    participant DB as "PostgreSQL Timescale hypertable"
    participant WS as "WebSocket Gateway"
    participant Twin as "Twin UI, R3F Scene"

    Agent->>API: Telemetry sample
    API->>DB: Insert into object_telemetry
    API->>API: Recompute object status and health if changed
    alt Status changed
        API->>WS: Publish twin.object.status
        WS-->>Twin: Delta update
        Twin->>Twin: Update keyed mesh material only
    end
```

### 23.3 Scheduled Vulnerability Scan

```mermaid
sequenceDiagram
    participant Beat as "Celery Beat"
    participant Worker as "Celery Worker"
    participant Scanner as "Scan Engine"
    participant DB as "PostgreSQL"
    participant UI as "Analyst UI"

    Beat->>Worker: Enqueue scheduled scan job
    Worker->>Scanner: Run scan against target assets
    Scanner-->>Worker: Findings, CVE matches
    Worker->>DB: Persist Vulnerability rows, recompute risk scores
    Worker->>DB: Write scan-complete audit entry
    UI->>DB: Poll or receive WS notice of scan completion
```

## 24. State Management Strategy

**Decision: TanStack Query (server state) + Zustand (client/UI state), no Redux.**

| | Redux Toolkit | TanStack Query + Zustand (chosen) |
|---|---|---|
| Server-state caching (staleness, refetch, dedupe) | Requires RTK Query or hand-rolled middleware | Native to TanStack Query — this *is* its job |
| Boilerplate for simple UI state (panel open, selected object) | Actions/reducers for even trivial state | Zustand: a single `create()` call |
| Conceptual model | One store for everything, server and client state mixed | Explicit separation: "did this come from the API?" (Query) vs. "is this purely local UI state?" (Zustand) |
| Verdict | Rejected — would re-solve a problem TanStack Query already solves well, and encourages mixing server/client state | **Chosen** |

### Division of Responsibility

- **TanStack Query owns:** assets, events, incidents, IOCs, CVEs, twin object records — anything fetched from the API. Query keys are structured (`['incidents', incidentId]`) to enable targeted invalidation (e.g., a WS `alert.created` message invalidates the `['alerts']` query rather than the whole cache).
- **Zustand owns:** selected twin object, active investigation-panel tab, sidebar collapsed state, WS connection status, in-progress (unsaved) form state, camera position in the 3D scene.
- **React Context** is used only for the two things that are genuinely global and rarely change: the authenticated user object and the resolved theme — not as a general state mechanism.

WebSocket messages update state by **invalidating/patching the relevant TanStack Query cache entry** (for server-originated data like a new alert) or **writing directly to a Zustand store** (for ephemeral twin visual state) — never both for the same message, which keeps "where does this data live" unambiguous per data type.

## 25. Folder Structure

**Decision: Monorepo (pnpm workspaces) over separate frontend/backend repositories.**

| | Polyrepo | Monorepo (chosen) |
|---|---|---|
| Coordinated changes (e.g., a new API field + its frontend type) | Two PRs, two review cycles, versioned package dependency between them | One PR, one review, shared types package used directly |
| Independent versioning/release cadence | Native | Requires convention (path-based CI triggers, §41) but achievable |
| CI complexity | Simpler per-repo | Slightly more setup (path filters) but only paid once |
| Team size fit | Better suited to multiple independently-released products | **Better suited here** — one product, one team, frequent cross-cutting changes |

```
sentinel-x/
├── apps/
│   ├── web/                  # React + Vite + TS frontend
│   │   └── src/
│   │       ├── app/
│   │       ├── pages/
│   │       ├── features/
│   │       │   ├── dashboard/
│   │       │   ├── assets/
│   │       │   ├── digital-twin/
│   │       │   ├── events-incidents/
│   │       │   ├── threat-intel/
│   │       │   ├── ai-analyst/
│   │       │   └── admin/
│   │       ├── entities/
│   │       └── shared/
│   └── api/                  # FastAPI backend
│       └── src/
│           ├── identity/
│           ├── assets_twin/
│           ├── detection/
│           ├── ai/
│           ├── reporting/
│           ├── audit/
│           └── shared/
├── packages/
│   └── shared-types/         # Types generated from OpenAPI + hand-shared enums
├── infra/
│   ├── docker/
│   ├── compose/
│   └── github-actions/
├── docs/
│   └── adr/                  # Architecture Decision Records (§43)
└── tests/
    └── e2e/                  # Playwright, cross-app
```

Build orchestration via **Turborepo** (task graph + caching across `apps/web` and `apps/api`), chosen over plain npm/yarn workspaces alone for the incremental-build caching that matters once the test suite (§42) grows large enough that "run everything on every push" becomes slow.

## 26. Coding Standards

**Frontend (TypeScript):**
- `strict: true`, `noImplicitAny`, `noUncheckedIndexedAccess` in `tsconfig.json`
- ESLint (typescript-eslint, `eslint-plugin-react-hooks`, a custom rule enforcing the `features/*` import boundary from §12) + Prettier, both run in CI and as a pre-commit hook (Husky + lint-staged)
- Naming: `PascalCase` components, `camelCase` functions/variables, `use*` prefix strictly reserved for hooks
- No default exports for components (named exports only) — improves refactor-safety and IDE auto-import consistency

**Backend (Python):**
- **Black** (formatting) + **Ruff** (linting, replacing a Flake8/isort/pyupgrade stack with one faster tool) + **mypy --strict** on `services/` and `domain/` layers (routers/schemas are typed via Pydantic already)
- Docstrings (Google style) required on every public service method — this is what makes the AI Analyst's own future documentation-generation capability and onboarding docs (§43) derivable rather than hand-maintained
- `pre-commit` hooks mirror CI checks so failures are caught before push, not after

**Both:**
- **Conventional Commits** (`feat:`, `fix:`, `refactor:`, ...) — required, enforced by commit-lint in CI — this is what drives automated changelog generation in §46
- No commented-out code merged to `main`; delete it (git history preserves it) or explain why with a linked issue

---

## 27. UI Design System

**Decision: shadcn/ui (Radix primitives + Tailwind, copy-in components) over a heavier opinionated component library (MUI, Ant Design).**

| | MUI / Ant Design | shadcn/ui (chosen) |
|---|---|---|
| Visual distinctiveness | Fighting the library's default theme to achieve a "SOC command-center" look | Components are copied into the repo and owned directly — full styling control, no theme-override battles |
| Bundle size | Larger, harder to tree-shake fully | Only the components actually used are ever in the bundle |
| Accessibility primitives | Built-in | Inherited from Radix UI primitives — same rigor, less framework lock-in |
| Verdict | Rejected — this product's differentiator is its visual/spatial experience (§2); an opinionated library works against that | **Chosen** |

### Design Tokens

All visual constants (color, spacing, radius, shadow, motion duration) are defined once as CSS variables and consumed via Tailwind's config — components never hardcode a hex value or a `px` figure, so a future rebrand or dark/light mode variant is a token change, not a component-by-component edit. Concrete token values are in §28 (color) and §29 (typography).

### Component Inventory (representative, not exhaustive)

Command Palette (⌘K, cross-module quick actions and navigation), Data Table (virtualized, §37), Severity Badge, Risk Score Gauge, Alert Toast, Investigation Panel (tabbed), Twin Object Inspector (slide-over panel), Network Graph Legend, Timeline Scrubber.

## 28. Color Palette

Dark-mode-first, designed around one non-negotiable constraint: **severity colors must remain instantly distinguishable under the twin's ambient 3D lighting and on the dashboard's data-dense dark background alike.**

| Token | Hex | Usage |
|---|---|---|
| `--bg-base` | `#0A0E14` | App background (near-black navy, not pure black — reduces OLED smear and harsh contrast) |
| `--bg-surface` | `#131926` | Card/panel surfaces |
| `--bg-elevated` | `#1B2333` | Modals, popovers, command palette |
| `--border-subtle` | `#2A3448` | Dividers, card borders |
| `--text-primary` | `#E8ECF4` | Primary text |
| `--text-secondary` | `#8B96AB` | Secondary/meta text |
| `--accent-primary` | `#00D9FF` | Brand accent — interactive elements, twin highlight glow, links |
| `--severity-critical` | `#FF3B5C` | Critical alerts, critical risk |
| `--severity-high` | `#FF8A3D` | High severity |
| `--severity-medium` | `#FFC93D` | Medium severity |
| `--severity-low` | `#4D8DFF` | Low severity / informational |
| `--status-success` | `#2ED47A` | Healthy status, successful scan, resolved incident |
| `--status-neutral` | `#5C6B85` | Offline/unknown/no-data state |

**Rationale for a distinct accent (cyan) separate from any severity color:** severity colors must never be reused for "brand" purposes — a cyan "Learn more" link must never risk being misread as a status indicator. In a security tool, a miscolored affordance is a worse failure than in almost any other product category.

**Contrast:** all text/background pairs above meet WCAG 2.1 AA (4.5:1 body text, 3:1 large text); severity colors used as fills pair with dark or white text chosen per-token to hold contrast, verified via Storybook's a11y addon (§43), not by eye.

## 29. Typography

| Role | Typeface | Why |
|---|---|---|
| UI / body text | **Inter** | Excellent legibility at small sizes, variable-font weight range reduces font-loading payload |
| Data / IDs / timestamps / code | **JetBrains Mono** | Disambiguates `0/O`, `1/l/I` — critical when analysts read IPs, hashes, and CVE IDs where a misread character has real consequences |

**Alternative considered:** a single typeface for everything. *Tradeoff:* one fewer font load, but materially worse scannability for hex/IP/hash strings. *Recommendation:* the two-family split — a small, one-time cost against a recurring readability/error-rate benefit for exactly the data this product displays constantly.

### Type Scale

| Token | Size / Line-height | Weight | Usage |
|---|---|---|---|
| `display` | 32px / 40px | 700 | Dashboard hero numbers |
| `h1` | 24px / 32px | 600 | Page titles |
| `h2` | 18px / 28px | 600 | Section/panel headers |
| `body` | 14px / 20px | 400 | Default UI text |
| `caption` | 12px / 16px | 400 | Meta text, timestamps |
| `mono-data` | 13px / 20px | 400/500 | IDs, IPs, hashes, code |

## 30. Iconography

**Decision: Lucide (single consistent icon family) for all UI chrome, plus a small custom SVG set for Digital Twin object types.**

Lucide is stroke-based (matching the product's precise, technical visual language, §31), tree-shakeable per-icon, and a natural fit for the React/Tailwind stack. A second, purpose-built icon set covers twin object types (server, workstation, firewall, switch, router, AP, IoT device, sensor, camera, printer, display) because generic UI icon sets don't distinguish these well at small sizes on a floor plan — the custom set follows Lucide's 1.5px stroke and corner-radius conventions so both read as one family.

**Conventions:** 20px default UI size, 16px in dense tables/badges, 1.5px stroke width, filled only for active/selected state.

## 31. Motion & Animation Guidelines

The brief is explicit that visualization should **prioritize usability over excessive visual effects** — this section makes that principle enforceable, not just aspirational.

**Rules:**
1. Motion must communicate a state change — decorative motion with no informational purpose is not used.
2. Respect `prefers-reduced-motion`: every animation has a reduced/instant fallback.
3. Animate only `transform` and `opacity` where possible (GPU-composited, no layout thrash) — a performance rule (§37) and a visual-discipline rule at once.
4. Alert/critical-state motion (e.g., a pulsing red twin object) uses a slow, deliberate pulse (~1.5s cycle) — fast blinking is appropriate for life-safety systems but counter-productive for a tool analysts stare at for 8-hour shifts; SENTINEL-X favors sustained legibility over urgency-signaling that causes alert fatigue.

**Library:** Framer Motion for UI-layer transitions (panel slide-ins, toasts, route transitions); Three.js/R3F's own animation loop (`useFrame`) for in-scene motion — deliberately separate systems, since UI-layer and scene-layer animation have different performance profiles.

## 32. Three.js Scene Architecture

**Decision: React Three Fiber (R3F) + drei, not vanilla Three.js.**

| | Vanilla Three.js | React Three Fiber (chosen) |
|---|---|---|
| Sync with app state (object status, selection) | Manual imperative bridging | Declarative — twin objects are React components; state flows in as props |
| Ecosystem | Larger for raw examples | `drei` provides camera controls, instancing, LOD helpers out of the box |
| Abstraction overhead | None | Small React-reconciler overhead |
| Verdict | Rejected — imperative code fighting React's data flow is a maintenance cost that outweighs the abstraction overhead | **Chosen** |

### Scene Graph

```
<Canvas>
  <Lighting />                      // tuned for legibility, not drama (§31)
  <CameraRig mode="orbit|topdown" />
  <Building>
    {floors.map(floor => (
      <Floor key={floor.id} opacity={activeFloor === floor.id ? 1 : 0.15}>
        {floor.rooms.map(room => (
          <Room key={room.id}>
            <InstancedObjects type="workstation" .../>   // instanced, §15.4
            {uniqueObjects.map(obj => <TwinObject key={obj.id} .../>)}
          </Room>
        ))}
      </Floor>
    ))}
  </Building>
</Canvas>
```

### Performance Techniques (see also §15.4, §37)

- `InstancedMesh` for repeated geometry (workstations, generic sensors)
- Distance-based LOD via `drei`'s `<Detailed>` for complex objects (server racks)
- Frustum culling (Three.js default) + manual floor-level culling for inactive floors
- `React.Suspense` boundary around the whole twin feature bundle so it never blocks first paint (§12, §37)
- Draco-compressed glTF for any authored geometry
- Camera modes limited to **orbit** and **top-down floor plan** for V1; first-person "walkthrough" is deferred (§8) as it adds collision/navigation complexity beyond V1's usability-first mandate

## 33. Data Flow

```mermaid
flowchart LR
    subgraph Ingest["Ingestion Sources"]
        Logs["Log Forwarders / Agents"]
        NetSensors["Network Sensors NIDS"]
        Scanner["Vulnerability Scanner"]
        CVEFeed["NVD / CVE Feed"]
        TIFeed["Threat Intel Feeds"]
    end

    subgraph Pipeline["Ingestion and Enrichment"]
        Normalize["Normalize / Parse"]
        Enrich["Enrich: asset lookup, IOC match"]
        Detect["ML Detection ONNX"]
    end

    subgraph Store["Storage"]
        PG[("PostgreSQL + TimescaleDB")]
        RedisCache[("Redis Cache")]
    end

    subgraph Deliver["Delivery"]
        WSOut["WebSocket Gateway"]
        RESTOut["REST API"]
    end

    subgraph ClientLayer["Client"]
        Dash["Dashboard"]
        TwinUI["Digital Twin"]
        Invest["Investigation Workspace"]
    end

    Logs --> Normalize
    NetSensors --> Normalize
    Scanner --> Normalize
    CVEFeed --> Enrich
    TIFeed --> Enrich
    Normalize --> Enrich
    Enrich --> Detect
    Detect --> PG
    Detect --> RedisCache
    PG --> WSOut
    PG --> RESTOut
    RedisCache --> RESTOut
    WSOut --> Dash
    WSOut --> TwinUI
    RESTOut --> Dash
    RESTOut --> TwinUI
    RESTOut --> Invest
```

Every ingestion source passes through the same Normalize → Enrich → Detect pipeline regardless of source type — this uniformity is what lets a new data-source integration (a roadmap marketplace connector, §8) be "write one adapter that produces the normalized event shape," not a parallel pipeline per source.

---

## 34. Security Architecture

SENTINEL-X is itself a security product monitoring a customer's most sensitive infrastructure — a vulnerability here has outsized consequences compared to a typical SaaS bug. Security is threaded through every layer, not a checklist applied at the end.

### 34.1 Framework Alignment
Design targets **OWASP ASVS Level 2** control coverage by V1 GA (NFR-SEC-1), with the OWASP Top 10 used as a working checklist during code review, not a one-time audit.

### 34.2 Input/Output Handling
Every external input (REST body, query param, WS message) is validated at the Pydantic boundary (§13) before reaching business logic. React's default JSX escaping handles XSS for normal rendering; any place rendering AI Analyst output (§14.3) or user-supplied rich text is explicitly reviewed for `dangerouslySetInnerHTML`, which is banned by default and requires a documented exception plus sanitization (DOMPurify) if ever needed.

### 34.3 Secrets & Key Management
No secret is ever committed to the repository (pre-commit secret-scanner + CI gate). Secrets are injected via environment variables sourced from a secrets manager — never baked into Docker images.

### 34.4 Data Protection
**In transit:** TLS 1.2+ enforced everywhere. **At rest:** encrypted database volumes and encrypted backups; Redis configured with authentication and, in production, TLS.

### 34.5 Network & Access Segmentation
Docker network segmentation (§40) ensures the database tier is unreachable from the public-facing edge network directly. Least-privilege DB roles: the application's DB user has no `DROP`/`ALTER` privilege in production; migrations run under a separate, more privileged, CI-only credential.

### 34.6 AI-Specific Security
(Expanded from §14.3.) The AI Analyst only **reads** data via the same permission-checked service layer every other client uses — it cannot bypass RBAC/ABAC (§19). It has **no execution capability**: no tool-calling path that can mutate state, trigger a scan, or take a remediation action. Any future "AI-suggested action" (§8) requires explicit human approval through the normal, audited API path. Retrieved/ingested content used as LLM context is treated as untrusted data, not instruction, mitigating prompt-injection attempts embedded in log/event content.

### 34.7 Threat Model Summary (STRIDE-oriented)

| Category | Representative Threat | Primary Mitigation |
|---|---|---|
| Spoofing | Credential stuffing against login | MFA, rate limiting, Argon2id hashing (§18, §37) |
| Tampering | Telemetry/event data forged by a compromised agent | Agent authentication, server-side re-validation, anomaly detection on ingestion patterns |
| Repudiation | A privileged action's origin is disputed | Immutable, hash-chained audit log (§35) |
| Information Disclosure | RBAC/ABAC misconfiguration exposes cross-scope data | Repository-layer scope enforcement (§19), RLS as defense-in-depth |
| Denial of Service | WebSocket connection flood, ingestion flood | Connection/rate limits at NGINX and application layer, autoscaled Celery for burst ingestion (§38) |
| Elevation of Privilege | RBAC bug grants unintended permission | Permission checks centralized in one dependency-injected mechanism, covered by a dedicated authorization test suite (§42) |

### 34.8 Physical/Occupancy Data Consideration
Because the Digital Twin's scope includes **occupancy monitoring** and **security cameras**, this is a privacy, not just a security, concern. V1 commitments: occupancy data is stored/displayed at an **aggregate/zone level** (e.g., "Floor 3: 12 people"), not identity-linked individual tracking; camera integration in V1 exposes **status/health metadata only** — actual video feed/analytics integration is out of V1 scope and, if pursued later, needs a dedicated privacy/compliance review before design work begins, not after.

## 35. Logging Strategy

- **Structured JSON logs** everywhere, with a correlation ID propagated from the incoming request/WS message through every downstream service call and Celery task.
- **Levels:** `DEBUG` (local only), `INFO`, `WARN`, `ERROR` — no `INFO`-level logging of full request/response bodies in production (data minimization).
- **Centralized aggregation:** Grafana Loki, chosen over a full ELK stack because Prometheus + Grafana are already in the observability stack (§36) — one visualization tool for logs and metrics rather than operating Elasticsearch/Kibana as a second, heavier stack at V1's scale.
- **Audit log is separate from application logs** (§16, §34): append-only, hash-chained (each row includes a hash of the previous row) so tampering is detectable — a security product's own audit trail must be at least as defensible as the ones it recommends customers keep.
- **PII handling:** fields known to carry PII are redacted at `INFO` or below (e.g., `user_email: "j***@example.com"`), except in the audit log, which retains full attribution and is access-restricted accordingly (§20).
- **Retention:** application logs 30 days (Loki); audit log retained indefinitely (or per customer compliance requirement) with routine encrypted backups.

## 36. Monitoring Strategy

SENTINEL-X **generates** security telemetry about a customer's environment (that's the product) and separately needs its **own** platform-health observability — these are conceptually different, and this section is only about the latter.

- **Prometheus** scrapes RED metrics (Rate, Errors, Duration) from every API route and WS gateway, and USE metrics (Utilization, Saturation, Errors) from Postgres, Redis, and Celery queue depth.
- **Grafana** dashboards: platform health (API latency/error-rate, WS connection count, Celery queue depth/lag) and product health (ingestion rate, alert volume trend, AI Analyst latency/error-rate as its own panel given it's the subsystem most likely to have distinct failure modes, §14).
- **Alertmanager** rules fire on platform-health thresholds (e.g., API p95 latency > 1s for 5 minutes) and page the *SENTINEL-X operator*, kept in a separate notification channel from customer-facing security alerts to avoid confusing "our platform has a problem" with "your infrastructure has a problem."
- **Synthetic uptime checks** against the login endpoint and a lightweight `/health` endpoint.
- **Distributed tracing (OpenTelemetry)** is scoped as a V2 addition once the API/AI-worker service boundary (§14) is mature enough that trace correlation across it earns its overhead.

## 37. Performance Strategy

| Layer | Techniques |
|---|---|
| Frontend | Route/feature-level code splitting (§12); table virtualization for event/audit tables that can run to hundreds of thousands of rows; memoized Zustand selectors; WS message throttling — high-frequency telemetry is coalesced client-side to ~10Hz even if the server publishes faster; image/asset optimization and Draco-compressed twin geometry (§32). |
| Backend | Fully async I/O path (FastAPI + async SQLAlchemy); connection pooling (PgBouncer at higher scale); Redis caching for hot reads (asset inventory, CVE lookups) with explicit invalidation on writes; pagination enforced on every list endpoint; heavy work (scans, reports, batch AI) always offloaded to Celery (§13) so the request/response path stays fast by construction. |
| Database | Indexes matched to actual dashboard filter/sort patterns; TimescaleDB continuous aggregates pre-compute common time-bucketed rollups so dashboard charts don't scan raw event rows on every load. |

**Target metrics** (enforcing NFR-PERF-1..4): API p95 < 300ms, WS delivery p95 < 200ms, dashboard first load < 2.0s, twin at 60fps target / 30fps floor. Enforced via automated performance budgets in CI (Lighthouse CI for frontend; a lightweight load-test job for key API endpoints), not left to manual QA.

## 38. Scalability Strategy

**Decision: design for horizontal scaling from day one, even though V1's actual deployment may be a single instance of each service.**

The incremental cost of a stateless design (no in-memory session state, no server-affinity assumptions) is small paid upfront and very large retrofitted later — the WebSocket fan-out design in §22 already assumes it.

| Component | Scaling Path |
|---|---|
| FastAPI (REST + WS) instances | Stateless; scale horizontally behind NGINX; WS fan-out via Redis Pub/Sub (§22) removes any need for sticky sessions |
| Celery workers | Scale by queue depth (Prometheus metric, §36); AI-inference workers (§14) scale independently since their resource profile (CPU/GPU-bound) differs from CRUD-adjacent workers |
| PostgreSQL | Vertical scaling + read replicas for read-heavy dashboards first; TimescaleDB hypertable chunking (§16) keeps telemetry performant as volume grows; full sharding is **not** planned unless a deployment exceeds ~10x the NFR-SCALE targets (§6) |
| Redis | Start single-instance; move to Sentinel/Cluster only if cache-layer availability or throughput becomes a measured bottleneck |
| Static frontend assets | Served via NGINX in V1; CDN-fronted once a deployment serves meaningfully distant regions |

**Named scale-up triggers:** telemetry ingestion crossing ~50M rows/day (§16 → consider a dedicated time-series store), Celery queue lag consistently >60s (→ add workers or reconsider job granularity), single-Postgres write throughput becoming the measured bottleneck (→ read replicas, then reconsider sharding only if insufficient).

---

## 39. Deployment Architecture

**Decision: Docker Compose for V1 (all environments), explicitly Kubernetes-ready but not Kubernetes-first.**

| | Kubernetes from V1 | Docker Compose (chosen for V1) |
|---|---|---|
| Operational overhead | High — cluster management, manifests/Helm, a new skill surface for a small team | Low — one `docker-compose.yml` per environment |
| Autoscaling / self-healing | Native | Manual/scripted; acceptable at V1's target scale (§6) |
| Migration cost later | N/A | Low *if* the app is already stateless/12-factor (§38) |
| Verdict | Deferred — not justified until HA/autoscaling requirements exceed what a small ops team can hand-roll on Compose | **Chosen for V1**, with an explicit re-evaluation trigger: sustained need for zero-downtime rolling deploys or multi-node autoscaling |

### Environments
- **Local development:** full stack via Docker Compose, seeded with synthetic demo data (also used for the Student persona, §4, §7)
- **Staging:** mirrors production topology at smaller scale; auto-deployed on merge to `main` (§41)
- **Production:** manually promoted from a validated staging build (§46)

Because every service is stateless and configuration-driven (12-factor), the Kubernetes migration path if/when triggered (§38) is "write manifests around the existing containers," not "re-architect the services."

## 40. Docker Architecture

Multi-stage builds throughout — the frontend build stage (Node) produces static assets copied into a minimal NGINX runtime image; the backend build stage installs dependencies into a virtualenv copied into a slim Python runtime image, keeping attack surface and image size down.

### Compose Services (representative)

| Service | Role |
|---|---|
| `web` | NGINX serving the built SPA + reverse-proxying `/api` and `/ws` to `api` |
| `api` | FastAPI/uvicorn application |
| `worker` | Celery worker (CRUD-adjacent jobs: scans, reports, feed sync) |
| `ai-worker` | Celery worker pool dedicated to AI/ONNX/LLM inference jobs, scaled/resourced independently (§9.1, §14) |
| `beat` | Celery Beat scheduler (periodic jobs: CVE sync, scheduled scans) |
| `postgres` | PostgreSQL + TimescaleDB extension, named volume for persistence |
| `redis` | Cache, Celery broker/result backend, WS Pub/Sub |
| `prometheus` / `grafana` | Observability stack (§36) |
| `ollama` *(optional, profile-gated)* | Local LLM serving, only started when the local-model AI provider is selected (§14, §8) |

### Network Segmentation
Three Docker networks: `edge-net` (only `web` attached, faces the host), `app-net` (`web`↔`api`/`worker`/`ai-worker`), `data-net` (`api`/`worker`/`ai-worker`↔`postgres`/`redis`, **not** reachable from `edge-net`) — directly implementing §34.5's segmentation principle at the infrastructure level.

## 41. CI/CD Pipeline

**GitHub Actions**, fail-fast ordering (cheapest/fastest checks first):

1. Lint & format check (ESLint/Prettier, Ruff/Black)
2. Type check (`tsc --noEmit`, `mypy --strict`)
3. Unit tests (Vitest, Pytest) — parallel per app via Turborepo's task graph (§25)
4. Security scans — dependency audit, container image scan (Trivy), SAST (Bandit, ESLint security plugin)
5. Integration tests (API + real Postgres/Redis via ephemeral test containers)
6. Build — Docker images for `web`/`api`/`worker`/`ai-worker`
7. E2E tests (Playwright) — gated to PRs targeting `main` and merges, given their relative cost
8. Push images (tagged with commit SHA + semantic version on release, §46)
9. Deploy to staging — automatic on merge to `main`
10. Manual approval gate → Deploy to production

## 42. Testing Strategy

| Layer | Tooling | Scope | Target Coverage |
|---|---|---|---|
| Unit | Pytest (backend services/domain logic against fake repositories, §13), Vitest + React Testing Library | Majority of tests; no network, no real DB | ≥80% backend, ≥70% frontend critical paths (NFR-MAINT-1/2) |
| Integration | Pytest against ephemeral Postgres/Redis (testcontainers); RTL against a mocked API layer | Repository implementations, API contract correctness, feature-level frontend flows | Every repository + every REST/WS contract |
| Contract | Schemathesis (property-based testing driven from the OpenAPI schema, §21) | Catches schema/implementation drift automatically | Every PR touching `api/` |
| End-to-End | Playwright | Critical journeys only: login (+MFA), triage-to-incident, run a vulnerability scan, navigate the twin and inspect an object, generate a report | A fixed, curated set |

**Test data:** a factory-based fixture system generates realistic synthetic assets/events/incidents — the same generator backs both automated tests and the Student **Demo Mode** persona (§4, §7), so "data realistic enough to test with" and "data realistic enough to demo with" are the same investment.

**Security testing:** the authorization test suite enumerates role × resource combinations (§19, §20) to catch RBAC/ABAC regressions, since an authorization bug is a security incident in this product, not just a functional bug.

## 43. Documentation Standards

- **Architecture Decision Records (ADRs):** every Decision/Alternative/Tradeoff/Recommendation block in this document (§9, §12–14, §16, §18–19, §21–22, §24–25, §27, §32, §38–41, §44, §46) is expected to graduate into a short, dated ADR in `docs/adr/` once implementation begins, so the reasoning survives independently of this SDD as decisions get revisited.
- **API documentation:** auto-generated from FastAPI's OpenAPI schema (§21) — never hand-maintained separately.
- **Component documentation:** Storybook for the shared UI kit (§27) and key twin visual components — also the platform for automated accessibility checks (§28).
- **Onboarding documentation:** a single `docs/onboarding.md` covering local environment setup (§39), the bounded-context map (§9.1), and "where do I add a new SOC module" as a worked example referencing §11 and §25.
- **Docstrings** (§26) are documentation infrastructure — the source a future "explain this codebase" AI capability would draw from.

## 44. Git Workflow

**Decision: trunk-based development with short-lived feature branches, over GitFlow.**

| | GitFlow | Trunk-based (chosen) |
|---|---|---|
| Fit for team size/cadence | Designed for scheduled, versioned releases with parallel maintenance branches | Fits a small team aiming for continuous delivery to staging (§39, §41) |
| Merge conflict risk | Higher — long-lived `develop`/`release` branches drift from `main` | Lower — branches live hours to ~2 days |
| Release flexibility | Structured but rigid | Achieved via tagging + semantic versioning at deploy time (§46) |
| Verdict | Rejected — the ceremony doesn't pay for itself at this team size/velocity | **Chosen** |

**Practice:** `main` is always deployable (staging auto-deploys from it); incomplete work ships behind a feature flag rather than living on a long branch; every PR requires green CI (§41) plus at least one review before merge.

## 45. Branching Strategy

- `main` — always deployable; protected (no direct pushes, required status checks, required review)
- `feature/<ticket-id>-<short-desc>` — short-lived, squash-merged into `main` (keeps history linear and the Conventional-Commits-driven changelog in §46 meaningful)
- `hotfix/<ticket-id>` — urgent production patches only; same review/CI bar as a feature branch, just expedited
- Release tags (`vX.Y.Z`) mark exactly what's in production at a point in time — no long-lived `release/*` branch family, consistent with §44

## 46. Release Strategy

- **Versioning:** Semantic Versioning — MAJOR for breaking API/data-model changes, MINOR for new features, PATCH for fixes.
- **Changelog:** auto-generated from Conventional Commits (§26, §44) at tag time.
- **Cadence:** continuous deploy to staging on every merge to `main`; production releases biweekly for V1, moving toward continuous production deployment as test coverage/confidence (§42) mature.
- **Feature flags** gate incomplete or risky features so `main`'s continuous deployability isn't blocked.

**Decision: simple image-tag swap ("blue-green-lite") over full blue-green or rolling-update for V1 rollback.**

| | Rolling update | Full blue-green | Simple tag-swap (chosen) |
|---|---|---|---|
| Requires | Orchestrator with native rolling support (Kubernetes) | Duplicate full environment | Just re-pointing Compose to the previous image tag |
| Fit for V1 infra (§39) | Not natively supported | Costly at V1's scale | **Matches V1's actual infrastructure** |
| Revisit when | — | — | Kubernetes migration (§38–39 trigger) makes rolling updates the natural default |

---

## 47. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Digital Twin becomes a performance bottleneck at real asset density | Medium | High | LOD/instancing strategy (§15.4, §32) designed in from V1; NFR-PERF-4 enforced in CI performance budgets (§37) |
| AI Analyst produces incorrect/misleading security guidance | Medium | High | RAG grounding in real platform data (§14.2), mandatory "AI-generated, verify" labeling with cited evidence, no autonomous remediation (§14.3, §34.6) |
| Prompt injection via attacker-crafted log/alert content reaching the AI Analyst | Medium | High | Retrieved content always treated as data, not instruction (§14.3); AI has no execution/tool-calling capability |
| Scope creep against the full brief's feature list | High | Medium | Explicit, written MVP cut (§7) with a named in/out list; new asks default to the roadmap (§8) unless they change the MVP's core loop |
| Single-instance Postgres as a V1 single point of failure | Medium | Medium | Automated backups, documented restore procedure; read-replica/HA path defined and triggerable (§38) before it's needed |
| Team's limited prior experience with R3F/Three.js performance pitfalls | Medium | Medium | Early, time-boxed performance spike before full twin build-out; "usability over visual effects" (§2, §31) as an explicit fallback |
| Trust/liability exposure specific to being a security product | Low | High | ASVS-aligned security architecture (§34), dedicated authorization test suite (§42), documented responsible-disclosure process |
| Occupancy/camera features raise workplace-privacy exposure | Medium | Medium-High | Aggregate/zone-level occupancy only, camera metadata (not feed/analytics) in V1 (§34.8); any future feed/analytics integration requires a dedicated privacy/legal review before design work begins |
| Vendor/licensing risk in the AI or OSS supply chain | Low-Medium | Medium | License review as a standing CI check (§48); provider-agnostic LLM adapter (§14) avoids single-vendor lock-in |

## 48. Open Source Libraries

| Library | Purpose | License | Alternative Considered |
|---|---|---|---|
| React | UI framework | MIT | Vue (rejected: smaller hiring pool for this stack combination) |
| Vite | Build tool/dev server | MIT | Webpack (rejected: slower dev-server iteration) |
| TailwindCSS | Utility-first styling | MIT | CSS Modules (rejected: slower to iterate on a large, consistent design system) |
| shadcn/ui + Radix UI | Component primitives | MIT | MUI (rejected, §27) |
| React Three Fiber + Three.js | 3D rendering | MIT | Babylon.js (viable; R3F chosen for tighter React integration, §32) |
| Framer Motion | UI animation | MIT | React Spring (both viable; Framer Motion chosen for simpler declarative API) |
| TanStack Query | Server-state caching | MIT | SWR (both viable; TanStack chosen for richer mutation/invalidation API) |
| Zustand | Client state | MIT | Jotai (both viable; Zustand chosen for simpler single-store-per-concern mental model, §24) |
| D3.js | Custom data visualization | ISC | Chart.js (rejected for the network graph specifically; D3's force-simulation is purpose-built for it) |
| FastAPI | Backend web framework | MIT | Django REST Framework (rejected: async-first/WS support and OpenAPI generation are stronger fits) |
| SQLAlchemy | ORM | MIT | Tortoise ORM (rejected: smaller ecosystem, less mature migration tooling) |
| Pydantic | Validation/schemas | MIT | marshmallow (rejected: weaker typing integration with FastAPI) |
| PostgreSQL + TimescaleDB | Primary datastore | PostgreSQL License / Timescale's dual-license model (Community + Apache-2 edition) | See §16 comparison |
| Redis | Cache/broker/pub-sub | Dual/source-available licensing since Redis 7.4 (RSALv2/SSPLv1), with AGPLv3 added as an option from Redis 8 | Valkey — the Linux-Foundation-backed BSD-licensed fork — is the fallback if licensing terms are a blocker for a given deployment model |
| Celery | Async task queue | BSD | Arq (lighter-weight alternative; Celery chosen for ecosystem maturity/scheduling via Beat) |
| PyTorch / Scikit-learn | Model training | BSD-style | — |
| ONNX Runtime | Model serving | MIT | — |
| Prometheus | Observability (metrics) | Apache 2.0 | — |
| Grafana | Observability (dashboards) | AGPLv3 (core; some enterprise features are separately licensed) | — |
| Playwright | E2E testing | Apache 2.0 | Cypress (viable; Playwright chosen for multi-browser + better parallelization) |

**License notes (flagged for legal review before GA, not resolved by this document):** Redis's and Grafana's licenses both carry conditions that matter more for a redistributed/resold product than for internal or single-customer deployment — this table flags them explicitly rather than silently assuming MIT-equivalent terms. A license-compliance pass is a standing CI/release-gate check, not a one-time decision made here.

## 49. Design Tradeoffs

A consolidated view of every major "traded X for Y" decision in this document, for reviewers who want the summary before the detail:

| Decision | Traded Away | Traded For | Section |
|---|---|---|---|
| Modular monolith (+ separately-deployed AI workers) over full microservices | Independent scaling of every subsystem | Team velocity, transactional simplicity, still-scalable AI path | §9 |
| TimescaleDB extension over a dedicated time-series database | Specialized time-series performance ceiling | Operating one database technology instead of two | §16 |
| RBAC + ABAC over full ReBAC | Maximum sharing-graph flexibility | Simplicity matched to V1's actual org-structure complexity | §19 |
| REST + WebSockets over GraphQL | Client-side query flexibility | Tooling/caching simplicity via TanStack Query, faster V1 delivery | §21 |
| Native WebSockets over Socket.IO | Higher-level abstractions (rooms, ack) | Fewer dependencies, full protocol control | §22 |
| TanStack Query + Zustand over Redux | A single unified store mental model | Native server-state caching + minimal client-state boilerplate | §24 |
| Monorepo over polyrepo | Fully independent versioning/release per app | Atomic cross-cutting PRs (API + frontend type changes together) | §25 |
| Docker Compose over Kubernetes for V1 | Native autoscaling/self-healing | Operational simplicity matched to a small ops team and V1 scale | §39 |
| Trunk-based development over GitFlow | Structured release/maintenance branching | Continuous-delivery velocity fit for this team/product | §44 |
| Simple tag-swap rollback over blue-green | Zero-downtime guarantee | Simplicity matched to Compose-based V1 infra | §46 |

Every row has an explicit **revisit trigger** somewhere in its referenced section (a scale threshold, a team-size change, or a roadmap phase) — none of these are meant to be permanent, unexamined defaults.

## 50. Implementation Milestones

A 20-week phased plan from repository creation to launch-readiness. Each phase has an explicit exit criterion — a phase is "done" when its criterion is met, not when its calendar time elapses.

| Phase | Weeks | Focus | Exit Criteria |
|---|---|---|---|
| 0 — Foundations | 1–2 | Monorepo scaffold, CI skeleton (§41), auth service (§18), design tokens (§27–29), DB schema v1 migrations (§16) | CI green on an empty-but-structured app; a user can log in |
| 1 — Core SOC MVP | 3–6 | Dashboard, Asset Inventory, Security Events, Alerts, Incident Timeline, RBAC (§19–20) | An analyst can see a live event become an alert and open it as an incident |
| 2 — Digital Twin V1 | 7–10 | Spatial data model (§15.1), R3F scene (§32), object placement editor, WS live status sync (§22–23) | A building/floor/room with placed objects renders in 3D and reflects a live status change within NFR-PERF-3's budget |
| 3 — Intelligence & Investigation | 11–14 | Threat Intel/IOC/CVE modules, Vulnerability Scanner, Investigation Workspace, AI Analyst v1 (cloud LLM adapter, §14) | An analyst can investigate an incident using correlated IOCs/CVEs and get an AI-generated explanation with cited evidence |
| 4 — Visualization Polish | 15–17 | Network graph, heatmaps, historical analytics/charts, executive reporting (§5.3, §21) | All V1 visualization requirements (§5.3) demoable end-to-end |
| 5 — Hardening & Launch Readiness | 18–20 | Security review against §34, performance-budget verification (§37), test-coverage push to NFR-MAINT targets, documentation (§43), Demo Mode dataset (§4, §7, §42) polish | ASVS Level 2 checklist passed; coverage targets met; a Student persona can complete a full demo walkthrough unaided |

This plan assumes the team composition implied throughout this document (a small, full-stack-capable engineering team); it is a sequencing and gating tool for engineering leadership, not a fixed-price delivery commitment.

---

## Appendix A. Glossary

| Term | Meaning |
|---|---|
| SOC | Security Operations Center |
| MTTD / MTTR | Mean Time to Detect / Mean Time to Respond |
| IOC | Indicator of Compromise |
| CVE / CVSS | Common Vulnerabilities and Exposures / Common Vulnerability Scoring System |
| MITRE ATT&CK | A knowledge base of adversary tactics and techniques used for threat mapping |
| RBAC / ABAC / ReBAC | Role-Based / Attribute-Based / Relationship-Based Access Control |
| RAG | Retrieval-Augmented Generation |
| ONNX | Open Neural Network Exchange — a portable model-serving format |
| LOD | Level of Detail (3D rendering technique) |
| WCAG / ASVS | Web Content Accessibility Guidelines / OWASP Application Security Verification Standard |
| NFR / FR | Non-Functional Requirement / Functional Requirement |
| ADR | Architecture Decision Record |
| STIX/TAXII | Standards for structured threat-intelligence exchange |

---

*End of Software Design Document — SENTINEL-X v1.0 (Draft for Engineering Review).*
