# SENTINEL-X
### DevOps & Infrastructure Blueprint

**How SENTINEL-X is deployed, scaled, monitored, secured, and operated in production.**

| | |
|---|---|
| **Document Type** | Enterprise DevOps & Infrastructure Blueprint |
| **Version** | 1.0 — Draft for Engineering Review |
| **Companion Documents** | SDD v1.0, API & WebSocket Spec v1.0, Backend Engineering Blueprint v1.0 (§1–10 complete) |
| **Status** | Pre-Implementation |

**Cross-Document Consistency Review (real, scoped to what exists):** no conflicts found this pass. Loki and OpenTelemetry, both named in this brief's target stack, already match SDD §35 (Loki chosen over ELK) and §36 (OpenTelemetry scoped to V2) exactly — this document operationalizes those choices rather than re-deciding them. GitHub Container Registry pairs naturally with the already-chosen GitHub Actions (SDD §41). Cloudflare and the NGINX-vs-Traefik comparison are genuinely new ground relative to prior documents and are designed fresh below (§12–13, §16).

---

## Table of Contents

**Part I — Deployment Fundamentals**
1. [Executive Summary](#1-executive-summary) · 2. [Infrastructure Overview](#2-infrastructure-overview) · 3. [Deployment Architecture](#3-deployment-architecture) · 4. [Production Topology](#4-production-topology) · 5. [Development Environment](#5-development-environment) · 6. [Staging Environment](#6-staging-environment) · 7. [Production Environment](#7-production-environment) · 8. [Docker Architecture](#8-docker-architecture) · 9. [Docker Compose Strategy](#9-docker-compose-strategy) · 10. [Container Responsibilities](#10-container-responsibilities)

**Part II — Networking & Edge**
11. [Networking](#11-networking) · 12. [Reverse Proxy](#12-reverse-proxy) · 13. [NGINX Configuration Strategy](#13-nginx-configuration-strategy) · 14. [TLS & HTTPS](#14-tls--https) · 15. [Certificates](#15-certificates) · 16. [DNS Strategy](#16-dns-strategy) · 17. [Environment Variables](#17-environment-variables) · 18. [Secrets Management](#18-secrets-management)

**Part III — CI/CD & Registry**
19. [GitHub Actions](#19-github-actions) · 20. [CI Pipeline](#20-ci-pipeline) · 21. [CD Pipeline](#21-cd-pipeline) · 22. [Build Strategy](#22-build-strategy) · 23. [Image Versioning](#23-image-versioning) · 24. [Container Registry](#24-container-registry)

**Part IV — Service Deployment**
25. [Database Deployment](#25-database-deployment) · 26. [Redis Deployment](#26-redis-deployment) · 27. [RabbitMQ Deployment](#27-rabbitmq-deployment) · 28. [Frontend Deployment](#28-frontend-deployment) · 29. [Backend Deployment](#29-backend-deployment) · 30. [AI Service Deployment](#30-ai-service-deployment)

**Part V — Observability**
31. [Monitoring Architecture](#31-monitoring-architecture) · 32. [Prometheus](#32-prometheus) · 33. [Grafana](#33-grafana) · 34. [Loki](#34-loki) · 35. [OpenTelemetry](#35-opentelemetry) · 36. [Metrics Strategy](#36-metrics-strategy) · 37. [Logging Strategy](#37-logging-strategy) · 38. [Alerting Strategy](#38-alerting-strategy)

**Part VI — Resilience & Scale**
39. [Backup Strategy](#39-backup-strategy) · 40. [Disaster Recovery](#40-disaster-recovery) · 41. [High Availability](#41-high-availability) · 42. [Horizontal Scaling](#42-horizontal-scaling) · 43. [Load Balancing](#43-load-balancing) · 44. [Auto Scaling](#44-auto-scaling) · 45. [Storage Strategy](#45-storage-strategy)

**Part VII — Security**
46. [Network Security](#46-network-security) · 47. [Firewall Strategy](#47-firewall-strategy) · 48. [Zero Trust Considerations](#48-zero-trust-considerations) · 49. [API Gateway Strategy](#49-api-gateway-strategy) · 50. [Rate Limiting](#50-rate-limiting) · 51. [WAF Integration](#51-waf-integration) · 52. [Secrets Rotation](#52-secrets-rotation) · 53. [Supply Chain Security](#53-supply-chain-security) · 54. [Container Hardening](#54-container-hardening) · 55. [Vulnerability Scanning](#55-vulnerability-scanning) · 56. [Dependency Management](#56-dependency-management)

**Part VIII — Operations**
57. [Observability](#57-observability) · 58. [Health Checks](#58-health-checks) · 59. [Readiness Probes](#59-readiness-probes) · 60. [Liveness Probes](#60-liveness-probes) · 61. [Incident Response](#61-incident-response) · 62. [Maintenance Strategy](#62-maintenance-strategy) · 63. [Rollback Strategy](#63-rollback-strategy) · 64. [Blue-Green Deployment](#64-blue-green-deployment) · 65. [Canary Deployment](#65-canary-deployment) · 66. [Release Strategy](#66-release-strategy)

**Part IX — Close**
67. [Infrastructure Folder Structure](#67-infrastructure-folder-structure) · 68. [Infrastructure as Code Strategy](#68-infrastructure-as-code-strategy) · 69. [Production Checklist](#69-production-checklist) · 70. [Operational Runbooks](#70-operational-runbooks) · 71. [Risks & Trade-offs](#71-risks--trade-offs) · 72. [Best Practices](#72-best-practices) · 73. [Cost Optimization](#73-cost-optimization) · 74. [Future Kubernetes Migration](#74-future-kubernetes-migration) · 75. [Future Multi-Region Deployment](#75-future-multi-region-deployment) · 76. [Future Edge Deployment](#76-future-edge-deployment) · 77. [Enterprise Recommendations](#77-enterprise-recommendations) · 78. [Final DevOps Blueprint Summary](#78-final-devops-blueprint-summary)

---

## 1. Executive Summary

This is the fourth document in the SENTINEL-X set and the operational counterpart to the first three: the SDD decided the system's shape, the API Spec defined its contract, the Backend Blueprint defined its internal engineering — this document defines how all of it runs, day to day, in someone else's production environment. It does not reopen SDD §39–41's deployment/Docker/CI-CD decisions or §34–38's security/logging/monitoring/performance/scaling decisions; it operationalizes them into runbooks, topology diagrams, and concrete infrastructure practice.

**New in this document, not previously decided:** Cloudflare as the DNS/CDN/edge layer, an explicit NGINX-vs-Traefik comparison, and the full observability/security/DR practice that the SDD only sketched. Every genuinely new decision follows the same Decision / Alternative / Tradeoff / Recommendation pattern as the prior three documents, and every section discusses security, scalability, reliability, availability, maintainability, and operational complexity as the brief requires — not all six for every section where one or two dominate, but never silently skipped where relevant.

## 2. Infrastructure Overview

SENTINEL-X V1 runs as a **Docker Compose-orchestrated stack on a small number of Linux hosts**, fronted by **Cloudflare** (DNS, CDN for static frontend assets, edge-layer DDoS/WAF) and **NGINX** (TLS termination, reverse proxy, application-layer routing — SDD §39–40, reaffirmed in §12–13 below), with **GitHub Actions** driving CI/CD into **GitHub Container Registry (GHCR)**. Observability runs on **Prometheus + Grafana + Loki** (metrics, dashboards, logs — one visualization plane, SDD §35–36), with **OpenTelemetry** tracing scoped to V2 exactly as SDD §36 already stated.

This is deliberately **not** a Kubernetes-first, multi-region, or auto-scaled infrastructure for V1 — that would be over-engineering against SDD §6's actual target scale (50 concurrent users, 10K assets, 5M events/day). Every section below states its own scale-up trigger where one exists, consistent with SDD §38's "named scale-up triggers, not vague future-proofing" principle; §74–76 cover the future Kubernetes/multi-region/edge paths explicitly, as forward-looking design, not V1 scope.

## 3. Deployment Architecture

Restates and operationalizes SDD §39 (Compose for V1, Kubernetes-ready-not-first) — not re-decided here. What this section adds: the **environment topology** — three environments (development, staging, production, §5–7), each running the same container set (§10) from the same images (§22–23), differing only in scale, data, and access control, never in architecture. This "same shape, different size" principle is what makes staging a meaningful pre-production check rather than a fundamentally different system that happens to share a name.

## 4. Production Topology

```mermaid
flowchart TB
    Users["Analysts / Browsers"]
    CF["Cloudflare: DNS, CDN, edge WAF/DDoS (§16, §51)"]
    NGINX["NGINX: TLS termination, reverse proxy (§12-14)"]
    subgraph Host["Application Host(s)"]
        Web["web: static SPA"]
        API["api: FastAPI"]
        Worker["worker + ai-worker: Celery"]
        Beat["beat: Celery Beat"]
        MQTTGW["mqtt-gateway (future-scoped)"]
        PG[("postgres + timescaledb")]
        Redis[("redis")]
        RMQ[("rabbitmq, MQTT-scoped")]
        Prom["prometheus"]
        Graf["grafana"]
        Loki["loki"]
    end
    GHCR["GitHub Container Registry"]

    Users --> CF --> NGINX --> Web
    NGINX --> API
    API --> PG
    API --> Redis
    Worker --> PG
    Worker --> Redis
    MQTTGW --> RMQ
    GHCR -.pulled by.-> Host
```

**V1 sizing:** a single production host (or a small primary/standby pair, §41) runs the full Compose stack — this is the "deploy vertically at first" stance from SDD §38, made concrete. Database and Redis data live on attached persistent volumes (§45) with automated backups (§39) independent of the compute host's lifecycle, so a host replacement is never a data-loss event.

## 5. Development Environment

Local development runs the full stack via Docker Compose (SDD §39) with three deliberate differences from staging/production: (1) hot-reload enabled for both `api` (uvicorn `--reload`) and `web` (Vite dev server) — a change to source is visible in seconds, not a rebuilt image; (2) no TLS — `localhost` traffic is plaintext, since introducing local certificates would add friction with no security benefit on a developer's own machine; (3) seeded with the same synthetic Demo Mode dataset the Simulation Engine produces (SDD §7, §42; API §15) — a fresh clone of the repository and one `docker compose up` reaches a fully-populated, explorable system, not an empty database.

## 6. Staging Environment

Mirrors production topology (§4) at smaller resource allocation (fewer CPU/memory limits per container, §10) — same images, same Compose file, same environment-variable *names* with staging-specific *values* (§17). Auto-deployed on every merge to `main` (SDD §41, §44). Staging's database is periodically refreshed from an anonymized production backup (not live-replicated) so it stays realistic without staging ever holding a live copy of real customer security data.

## 7. Production Environment

Runs the same images validated in staging, promoted via a manual approval gate (SDD §41, §46), never built fresh from source — **what was tested in staging is bit-for-bit what runs in production**, a deliberate constraint that eliminates an entire class of "worked in staging, broke in prod because the build was different" failures. Resource limits are set from observed staging load plus headroom (§10, §50), not guessed; the exact limits are a living tuning exercise owned by the on-call rotation (§61), not a one-time decision fixed in this document.

## 8. Docker Architecture

Restates SDD §40 (multi-stage builds, minimal runtime images, no build toolchain shipped to production) without redesigning it — this document's job is deployment practice built *on* that architecture, not a second opinion about it.

## 9. Docker Compose Strategy

**Decision: one base `docker-compose.yml` plus environment-specific override files (`docker-compose.staging.yml`, `docker-compose.prod.yml`), composed via `-f base.yml -f env.yml`, rather than three fully separate Compose files.**

| | Three separate files | Base + overrides (chosen) |
|---|---|---|
| Drift risk | High — a service added to one file is easy to forget in the others | Low — the service list lives once, in the base file; overrides only touch what genuinely differs (resource limits, replica counts, env values) |
| Readability | Each file is self-contained | Requires understanding Compose's merge semantics | 
| Verdict | Rejected — the drift risk is exactly the "same shape, different size" principle from §3 breaking in practice | **Chosen** |

Optional services (`ollama`, SDD §40) remain **profile-gated** (`--profile local-llm`), not conditionally included via overrides — profiles are Compose's purpose-built mechanism for "sometimes-present" services, and using overrides for the same job would duplicate the base file's service definition unnecessarily.

Horizontal scaling within Compose (before any Kubernetes migration, §74) uses `docker compose up --scale api=3` for stateless services — a real, if limited, capability worth using deliberately rather than reflexively reaching for Kubernetes the moment more than one instance is needed (SDD §39's stated re-evaluation trigger is sustained need for *rolling* deploys or *multi-node* autoscaling, not merely "more than one container").

## 10. Container Responsibilities

Restates SDD §40's service list with the DevOps-specific detail SDD didn't need to specify: resource limits, restart policy, and health-check ownership (§58–60) per container.

| Service | Restart Policy | Resource Limit Approach | Health Check |
|---|---|---|---|
| `web` (NGINX + static SPA) | `unless-stopped` | Low fixed limit — static file serving is cheap | HTTP `GET /` |
| `api` | `unless-stopped` | CPU/memory limits set from staging load (§7), horizontally scaled first (§42) before limits are raised | `GET /health` (§58) |
| `worker` | `unless-stopped` | Sized for the CRUD-adjacent job mix (scans, reports, feed sync) | Celery's own liveness ping (§60) |
| `ai-worker` | `unless-stopped` | Sized/limited separately from `worker` — its resource profile (CPU/GPU-bound inference, SDD §14) genuinely differs, and a shared limit would let one starve the other | Celery liveness ping, plus an AI-provider reachability check |
| `beat` | `unless-stopped`, single instance only | Minimal — it only schedules, never executes | Process liveness only — Beat has no HTTP surface |
| `postgres` | `unless-stopped` | Sized generously relative to compute (it's the system of record) | `pg_isready` |
| `redis` | `unless-stopped` | Moderate, monitored for eviction pressure (§26) | `redis-cli ping` |
| `rabbitmq` | `unless-stopped` | Low — MQTT-gateway-scoped only (§27), not general-purpose traffic | RabbitMQ's management API health endpoint |
| `prometheus` / `grafana` / `loki` | `unless-stopped` | Sized for retention windows (§37, §39) | Each exposes its own `/-/healthy` or equivalent |

**Never** `restart: always` for any service — `unless-stopped` is deliberately chosen everywhere instead, so a container an operator has intentionally stopped for maintenance (§62) stays stopped across a host reboot, rather than Docker helpfully restarting it out from under a planned maintenance window.

---

## 11. Networking

Restates SDD §34.5/§40's three-network Docker model (`edge-net`, `app-net`, `data-net`) unchanged — the data tier is unreachable from the edge network directly, regardless of what runs on the edge. What this document adds at the **host** level: the host's own firewall (§47) exposes only port 443 (and 22, IP-allowlisted, for operator SSH) to the internet; every other port a container listens on is reachable only from other containers on its Docker network, never published to the host's public interface. This is the same "never trust the container boundary alone" posture SDD §34 applies at the application layer, now applied at the network layer.

## 12. Reverse Proxy

**Decision: NGINX, reaffirming SDD §39–40 — explicit comparison against Traefik as requested.**

| | Traefik | NGINX (chosen) |
|---|---|---|
| Docker-native service discovery | Native — auto-discovers services via container labels | Requires explicit, templated config (§13) |
| Config model | Dynamic | Static, explicit — every route is visible in one file, not inferred from scattered labels |
| Auditability for a security product | Harder to audit "what routes exist" without inspecting every service's labels | Easier — the entire routing surface is one reviewable artifact |
| TLS/ACME automation | Built-in | Requires an explicit ACME companion or, here, Cloudflare origin certs (§15) |
| Fit for V1's static, small service list | Auto-discovery solves a problem V1 doesn't really have (the service list changes rarely, via code review, not dynamically) | **Chosen** — explicit config is a better fit for a small, stable, security-reviewed service list |

**Revisit trigger:** Traefik's Kubernetes Ingress Controller integration is a well-trodden path — this reaffirmation is specific to V1's Compose-based topology (§9), and is explicitly flagged for re-comparison at the Kubernetes migration point (§74), not dismissed for all time.

## 13. NGINX Configuration Strategy

No config files are generated here (per the brief); this section fixes the **strategy** an actual config implements. One server block serves the built SPA with aggressive caching enabled by the Vite build's content-hashed filenames (a cached asset is safe to cache forever, since any change produces a new filename); `/api` and `/ws` are separate `location` blocks proxied to the `api` upstream, with the `/ws` block carrying the `Upgrade`/`Connection` headers WebSocket upgrade requires (API §21) — a detail easy to omit and silently break real-time features rather than error loudly, worth naming explicitly. Compression (API §27) and security headers (CSP, HSTS once confident — §14; X-Frame-Options; SDD §34) are set once, at this layer, as the single enforcement point for the whole platform rather than duplicated per backend route. Config is **templated** — one template, environment variables substituted at container startup — not three hand-maintained files per environment, the same base-plus-overrides principle as §9.

## 14. TLS & HTTPS

TLS terminates at NGINX for the Cloudflare-to-origin leg (§15 covers the full two-hop picture). **Decision:** TLS 1.2 minimum, TLS 1.3 preferred, weak cipher suites explicitly disabled (not just "modern defaults," verified against a current baseline like Mozilla's SSL config generator at implementation time). HTTP is unconditionally redirected to HTTPS in every non-local environment — no plaintext path exists in staging or production (§5's local-only plaintext exception is the sole deliberate carve-out). HSTS is enabled with a long `max-age` only after the certificate renewal automation (§15) has run reliably through several cycles — HSTS preload specifically is deferred until then, since a preloaded HSTS entry is slow and painful to reverse if certificate automation ever fails unnoticed.

## 15. Certificates

**Decision: two-hop TLS via Cloudflare "Full (Strict)" mode — Cloudflare-issued edge certificates for the browser-to-Cloudflare leg, plus a Cloudflare Origin CA certificate for the Cloudflare-to-NGINX leg — not Cloudflare "Flexible" mode.**

*Why this matters enough to state explicitly:* "Flexible" SSL mode is a common, easy misconfiguration where the browser-to-Cloudflare leg is encrypted but the Cloudflare-to-origin leg is plaintext — the padlock shows in the browser, but real traffic crosses the public internet unencrypted between Cloudflare and the origin host. For a cybersecurity product, shipping that misconfiguration would be a genuine embarrassment, not just a theoretical gap. "Full (Strict)" — both legs encrypted, and the origin certificate's validity is actually checked, not just its presence — is the only acceptable mode here.

Origin certificate renewal is automated (Cloudflare Origin CA certificates are long-lived, but renewal is still automated rather than calendar-reminder-dependent) and monitored via a Prometheus alert (§38) on certificate expiry — catching a renewal failure weeks ahead, not the day traffic starts failing.

## 16. DNS Strategy

Cloudflare hosts DNS. The application's public hostname is a **proxied ("orange-clouded")** record, which is what actually grants the CDN caching, edge WAF (§51), and DDoS absorption — an unproxied ("grey-clouded") record would expose the origin IP directly and skip all of that. DNSSEC is enabled. Staging runs on a separate subdomain that is **not** publicly discoverable — `robots.txt` disallow is a weak, easily-ignored control on its own, so staging additionally sits behind Cloudflare Access (or an IP allowlist) restricting it to internal/VPN traffic, since staging's anonymized-but-realistically-shaped data (§6) is still not something to leave openly reachable. Record TTLs are kept short specifically on anything that might need to participate in a failover (§40), so a DR cutover isn't also waiting out a long-cached DNS TTL on top of everything else.

## 17. Environment Variables

The variable *names* and their application-layer meaning are fixed by the Backend Blueprint (§8–9 there); this document's addition is purely about **delivery**. Local development reads a git-ignored `.env` file (§5). Staging and production never read a committed file at all — values are injected at deploy time from the secrets manager (§18) directly into the container runtime, and the deployment pipeline (§21) is the only thing that ever sees the fully-resolved set in one place, which is itself treated as sensitive and never logged.

## 18. Secrets Management

**Decision: SOPS (Secrets OPerationS) with age-based encryption, secrets committed to a private ops repository in encrypted form, decrypted at deploy time — not a specific cloud provider's hosted secrets manager.**

*Rationale:* this infrastructure is deliberately cloud-agnostic (Docker Compose on Linux hosts, not tied to a specific cloud in this brief), so committing to AWS Secrets Manager, GCP Secret Manager, or Azure Key Vault specifically would be a premature, vendor-specific decision this document isn't positioned to make. SOPS is GitOps-friendly (encrypted secrets reviewable in a PR diff — you can see *that* a secret changed and by whom, without ever seeing its plaintext), requires no dependency on a specific cloud's IAM model, and is a small, well-understood tool rather than another infrastructure service to operate.

*If/when a specific cloud is chosen for production hosting,* migrating to that cloud's native secrets manager is low-friction precisely because the application layer already only ever consumes secrets via injected environment variables (Backend Blueprint §8–9) — the *source* of those values (SOPS-decrypted file vs. a cloud API call) is entirely a deployment-pipeline concern, invisible to the application. Rotation practice is covered in depth in §52.

---

## 19. GitHub Actions

Reaffirms SDD §41's choice of GitHub Actions — not re-decided here. The infra-specific addition: GitHub **Environments** (a distinct feature from workflow files) are used to gate deploys — `staging` has no required reviewers (auto-deploy on merge, §6), `production` requires at least one reviewer approval before the deploy job runs, and only `production`'s environment has access to the production secrets (§18) at all. A workflow step cannot read a secret it doesn't have environment access to, which makes "a staging deploy accidentally used production credentials" a structurally impossible failure mode, not a discipline problem.

## 20. CI Pipeline

Reaffirms SDD §41's fail-fast stage ordering (lint → typecheck → unit tests → security scans → integration tests → build → E2E) — not re-decided. **Infra addition:** CI runs on GitHub-hosted (ephemeral) runners for V1, not self-hosted runners. *Rationale:* self-hosted runners are a real operational surface (patching, capacity, security isolation between jobs) that isn't justified by V1's build volume or duration; the one plausible future driver is GPU-dependent AI model evaluation steps or sustained build-minute cost pressure, either of which is a concrete, observable trigger to revisit — not a speculative one.

## 21. CD Pipeline

Promotion flow: merge to `main` → automatic staging deploy → required reviewer approval (§19) → production deploy.

**Decision: push-based deployment via a scripted SSH step, not a GitOps operator (ArgoCD/Flux-style pull reconciliation).**

| | GitOps operator | Push-via-SSH (chosen) |
|---|---|---|
| Native fit | Built for Kubernetes reconciliation loops | Built for exactly this: a scripted `docker compose pull && docker compose up -d` over SSH |
| Setup complexity | Meaningful — these tools assume a cluster control plane that doesn't exist on plain Compose | Minimal — one Actions step, one deploy key |
| Verdict | Rejected for V1 | **Chosen**, revisited naturally alongside Kubernetes (§74), where a GitOps operator is the standard, well-supported pattern |

The deploy step is intentionally simple and auditable: pull the specific image tags (§23) the approved build produced, run the base-plus-environment-override Compose command (§9), confirm health checks pass (§58–60) before considering the deploy successful, and roll back (§63) automatically if they don't.

## 22. Build Strategy

Multi-stage Docker builds (SDD §40) reaffirmed, not redesigned. **The one deployment-pipeline rule this document adds:** every image is built **once per commit SHA**, in CI, and that exact image is what gets promoted from staging to production (§7, §21) — never rebuilt per-environment. This is what makes "tested in staging" mean "this is production," not "something built from the same source tested fine." Build caching (registry-layer cache or Actions cache) keeps CI build time bounded as the codebase grows, rather than scaling linearly with it.

## 23. Image Versioning

Every image is tagged with its immutable commit SHA at build time. On a tagged release (SDD §46's Semantic Versioning), the same image additionally receives a `vX.Y.Z` tag and a moving `latest` tag. **`latest` is a human convenience pointer only — no deployment script or Compose file ever references it.** Deployments always pin an explicit SHA or version tag; `latest` silently moving underneath a running deployment is a well-known, entirely avoidable failure mode, avoided here by simply never letting automation depend on it.

## 24. Container Registry

**GitHub Container Registry (GHCR)**, private, not public — even if application source is ever made public, container images stay private by default, since an image can leak internal dependency versions and structure that's mildly useful reconnaissance against a security product specifically. **Retention:** release-tagged images (`vX.Y.Z`) are kept indefinitely, mirroring the audit/compliance posture already established for the release process (SDD §46); untagged, SHA-only images older than 90 days and not currently referenced by any running deployment are pruned by a scheduled GitHub Actions job — bounding registry storage cost (§73) without touching anything that matters for rollback (§63) or audit history.

---

## 25. Database Deployment

PostgreSQL + TimescaleDB (SDD §16) runs as a containerized service (§8–9) with data on a persistent volume backed up independently of the container's lifecycle (§39, §45). Connection pooling (PgBouncer) sits in front of it once connection counts justify it — mechanics owned by the Backend Blueprint, not redesigned here.

**The operational rule worth stating explicitly:** Alembic migrations (SDD §16.3) run as a one-off job in the CD pipeline (§21), **before** the new API image starts, and every migration must remain compatible with the *previous* application version for the brief window both are technically live during a rolling restart — concretely, a migration never drops or renames a column the outgoing code still reads in the same deploy. This additive-first migration discipline is what makes deploys safe without needing true blue-green infrastructure (§64) for every release.

## 26. Redis Deployment

Single instance for V1 (SDD §38's stated scale-up trigger, not reached yet), containerized, serving its three SDD-established roles unchanged: cache, Celery broker, WebSocket Pub/Sub (SDD §13). **Persistence decision:** RDB snapshotting (periodic), not AOF (append-only file) and not fully disabled. *Rationale:* Redis is never the system of record for anything in SENTINEL-X — cached values are cheap to recompute, in-flight Celery jobs can be safely re-triggered from PostgreSQL (the actual source of truth), and WS Pub/Sub state is inherently transient — so AOF's full-durability write overhead buys nothing here. RDB snapshots avoid the worse alternative: a cold cache and a WS Pub/Sub restart storm after every routine container restart, at negligible cost. Memory pressure and eviction rate are monitored (§38) as leading indicators of undersized allocation.

## 27. RabbitMQ Deployment

Scoped exclusively to the MQTT Gateway (this document's opening consistency finding; Backend Blueprint §31, §34). Since MQTT/ESP32 integration itself is future-scoped (SDD §8, V2.0), RabbitMQ is present in the Compose file and profile-gated (`--profile hardware-integration`, same pattern as `ollama`, §9) rather than actively running in V1 — running a message broker with no real traffic yet would add attack surface and operational overhead for a feature that isn't live, which is exactly the kind of premature infrastructure this document tries not to introduce.

## 28. Frontend Deployment

The built SPA is served by NGINX from the origin host (SDD §8, §13), **not** deployed separately to Cloudflare Pages or equivalent static hosting. *Alternative considered:* moving static asset hosting fully to Cloudflare's edge, bypassing the origin entirely for those requests. *Tradeoff:* genuinely lower origin load and marginally better global cache-hit latency, at the cost of splitting the SPA and the API onto conceptually different origins (or introducing Cloudflare Worker-based routing to keep them under one hostname) — real added complexity for a benefit V1 barely needs, since the SPA is already served through Cloudflare's proxy (§16) and Cloudflare already edge-caches the static, content-hashed assets (§13) based on the `Cache-Control` headers NGINX sets. **Recommendation:** keep NGINX as the single origin for SPA + API + WS (§13) — V1 gets most of the CDN benefit for free through the existing proxy setup, without a second deployment pipeline to maintain.

## 29. Backend Deployment

The `api` container (§10) is the first thing horizontally scaled (`docker compose up --scale api=N`, §9) when load increases, since it's fully stateless (SDD §38). `worker` and `beat` (Celery, SDD §29 in the Backend Blueprint) scale independently, driven by observed queue depth (SDD §38's named trigger) rather than being scaled in lockstep with `api` — the two have genuinely different load drivers (API scales with concurrent users, workers scale with job volume) and conflating them would either under-provision one or waste resources on the other.

## 30. AI Service Deployment

`ai-worker` is deployed as its own container with its own resource limits (§10), separate from `worker`, reaffirming the SDD §9.1/§14 decision to treat AI inference as an independently-scaled subsystem. **New at the infra layer:** if a GPU-backed local model (Ollama, SDD §14, §8) is in active use, `ai-worker` and `ollama` must be scheduled onto a host that actually has a GPU — in any topology beyond a single V1 host, this is a real placement constraint (not every host needs GPU capacity, only the one(s) running local inference), and is called out here explicitly so it isn't discovered the hard way during a future multi-host rollout.

---

## 31. Monitoring Architecture

Reaffirms SDD §36's core distinction: SENTINEL-X **generates** security telemetry as its product, and separately needs its **own** platform-health observability — this document is entirely about the latter. Prometheus scrapes (§32), Grafana visualizes (§33), Loki aggregates logs (§34) — three containerized services, each with its own persistent volume and its own, deliberately different, retention window (§37, §39) from the security data the product itself stores in PostgreSQL/TimescaleDB.

## 32. Prometheus

Scrape targets: `api`, `worker`, `ai-worker` (application metrics via FastAPI's Prometheus middleware), `postgres-exporter`, `redis-exporter`, NGINX's stub-status (or an exporter), and `node-exporter` on each host for CPU/memory/disk. Scrape interval: 15 seconds — a reasonable granularity-versus-storage tradeoff at V1 scale. Retention: 15–30 days locally on Prometheus itself. **This is deliberately short and separate from the security event/telemetry data the product stores long-term** (SDD §16) — Prometheus metrics answer "is SENTINEL-X healthy," not "what happened in the customer's environment," and conflating the two retention policies would either over-retain operational noise or under-retain security-relevant history.

## 33. Grafana

Three dashboard tiers: (1) a **golden-signals overview** — the first thing an on-call engineer opens (§61) — API latency/error-rate, WS connection count, Celery queue depth, all in one view; (2) **platform health**, matching SDD §36's panel list in more depth; (3) **infrastructure health** — host CPU/memory/disk, per-container resource usage against the limits set in §10. **Access:** Grafana sits behind the same auth perimeter as staging (§16) — never publicly exposed, and never left on default credentials. That last point is stated explicitly because default-credential monitoring tooling is a genuinely common, embarrassingly avoidable real-world breach vector, and doubly so for a product whose entire premise is catching exactly that kind of lapse in *other* systems.

## 34. Loki

Reaffirms SDD §35. Log shipping runs via a lightweight collection agent (Promtail, or Grafana Alloy as the newer unified agent) on each host, tailing container stdout/stderr — already structured JSON at the source (SDD §35) — and shipping to Loki. Retention: 30 days (SDD §35).

**Explicit split worth restating precisely, since the names are easy to conflate:** Loki holds **operational/debug logs** — short retention, queried for troubleshooting a live issue. The **compliance-grade audit log** (SDD §16, §35 — hash-chained, indefinite retention) lives in PostgreSQL, not Loki, and is never treated as interchangeable with it. An engineer debugging a slow endpoint queries Loki; an auditor reconstructing who changed a role queries the audit log API (API §19) — different tools, different guarantees, different retention, by design.

## 35. OpenTelemetry

Reaffirms SDD §36: tracing is scoped to V2, not built out in V1. **What should be true now to make that addition cheap later:** the FastAPI application is instrumented with OpenTelemetry-compatible middleware from the start, exporting to a no-op or local-only collector — "wire the plumbing now, turn on the tap later." This costs almost nothing at V1 (a middleware dependency, no operated tracing backend) and avoids retrofitting instrumentation across every route and Celery task later, which is a much larger effort than adding it incrementally would have been.

## 36. Metrics Strategy

Reaffirms SDD §36's RED (Rate, Errors, Duration) for the API/WS layer and USE (Utilization, Saturation, Errors) for infrastructure resources. **One concrete operational discipline worth naming explicitly:** metric **cardinality** is bounded deliberately — no Prometheus metric is ever labeled by `user_id`, `incident_id`, or any other high-cardinality identifier. This is a common, easy-to-make mistake that silently degrades Prometheus's storage and query performance over time; per-entity detail belongs in Loki (queryable logs, §34) or the application's own database, not in a metric label.

## 37. Logging Strategy

Reaffirms SDD §35 (structured JSON, correlation IDs propagated end-to-end, PII redaction, audit log kept separate). **Infra-layer addition:** Docker's logging driver is configured with explicit size and rotation limits on every container — an unbounded local log file quietly filling a host's disk is a real, common, entirely preventable outage mode, and is prevented here by configuration rather than left to be discovered when a host runs out of space. Where feasible, logs are shipped directly (via the collection agent, §34) rather than accumulated in large local files at all, making the rotation limit a safety net rather than the primary mechanism.

## 38. Alerting Strategy

Reaffirms SDD §36's Alertmanager and its separation from customer-facing security alerts (§10's parallel point restated here at the alerting layer: SENTINEL-X's own health alerts and the security alerts it generates *about a customer's environment* go to entirely different people through entirely different channels). Severity tiers:

| Tier | Example | Response |
|---|---|---|
| Page immediately | API unreachable, database connection pool exhausted | Wakes the on-call engineer (§61) |
| Notify during business hours | Elevated error rate, disk space warning, certificate expiring within 30 days | Ticketed, addressed same/next business day |
| Log only | Informational threshold crossings | Visible on a dashboard (§33), never paged |

**Discipline that keeps this tiering meaningful over time:** every alert that pages someone must be actionable — if a firing alert doesn't require a human to *do* something, it belongs on a dashboard panel, not in the paging path. This is stated explicitly because alert fatigue from non-actionable pages is what eventually causes real pages to get ignored, which is a worse failure than having no alert at all.

---

## 39. Backup Strategy

**Decision: daily full base backups plus continuous WAL archiving (enabling point-in-time recovery), not daily snapshots alone.** *Rationale:* for a security product, losing up to a full day of incident/investigation data to a daily-only backup is a genuinely bad failure mode; continuous WAL archiving bounds worst-case data loss to minutes, not hours. Base backups retained 30–90 days, with monthly backups retained a year for longer-term needs; Redis RDB snapshots (§26) backed up too, at lower priority since Redis is never the system of record.

**Two non-negotiable rules, stated explicitly because they're the most common ways backup strategies fail in practice:** (1) backups are stored **off** the application host, in separate object storage — a backup living on the same host as the primary database is not a real backup, since a single host failure or compromise takes both out together; (2) restoration is **tested periodically**, not assumed — a backup that has never been restored is unverified, not proven, and this document treats "we take backups" and "we can restore from backups" as two separate claims requiring two separate pieces of evidence.

## 40. Disaster Recovery

**Targets:** RPO (Recovery Point Objective) ≈ 5 minutes, bounded by WAL archiving frequency (§39). RTO (Recovery Time Objective) ≈ 1–4 hours for V1 — restore the latest base backup plus WAL replay onto a fresh host, consistent with SDD's stated V1 availability target (NFR-AVAIL-1: 99.5%, not the 99.9%-with-HA target reserved for V2).

**Runbook (detailed procedure lives in §70):** provision a fresh host → restore from the latest backup and replay WAL to the desired recovery point → bring up the Compose stack → verify health checks (§58–60) → re-point DNS (§16, whose short TTLs exist partly to make this cutover fast) → confirm via the golden-signals dashboard (§33) before declaring recovery complete. **DR drills are practiced periodically (at minimum annually)** — an untested DR plan is the same "unverified, not proven" problem as an untested backup (§39), applied to the whole system rather than one database.

## 41. High Availability

**Honest V1 posture, restating SDD §38 rather than overclaiming:** V1 deploys vertically first — most services run as a single instance, and V1's target is 99.5% availability (NFR-AVAIL-1), not the 99.9%-with-HA target explicitly reserved for V2. What V1 gets cheaply: `api` and `worker` are stateless and can already run as N instances (§9, §29, §42) behind NGINX with zero architectural change, so that tier is "HA-ish" at near-zero additional cost. **The genuine single points of failure in V1** are named plainly, not glossed over: PostgreSQL (single instance), Redis (single instance), and — if running the single-host topology (§4) — the host itself. The path to real HA (V2, SDD §38) is a Postgres read replica with failover capability, Redis Sentinel, and a multi-host topology behind a real load balancer (§43) — not built now, but the exact, named next step when V1's availability target stops being sufficient.

## 42. Horizontal Scaling

Reaffirms SDD §38, not re-decided: stateless `api`/`worker` scale via `docker compose up --scale` (§9) in V1, and via a Horizontal Pod Autoscaler after the Kubernetes migration (§74). PostgreSQL and Redis scaling paths (read replicas, TimescaleDB hypertable chunking, Redis Sentinel/Cluster) are exactly as SDD §38 already specified — this document adds no new decision here, only the V1 mechanism (`--scale`) for the one tier that's trivially horizontal today.

## 43. Load Balancing

**V1 single-host:** no separate load balancer is needed — NGINX (or Cloudflare in front of it, §16) is the single origin, and when `api` runs as multiple scaled instances (§42), NGINX's upstream block round-robins across them using Compose's internal service-name DNS resolution, which already returns every scaled container's address. **Beyond V1 (multi-host):** a real load balancer — Cloudflare Load Balancing, or a dedicated L4/L7 balancer — in front of multiple application hosts becomes necessary once a single host's capacity is the actual constraint, not before; introducing one earlier would be solving a problem V1 doesn't have.

## 44. Auto Scaling

**Not implemented in V1, stated plainly.** Docker Compose has no native auto-scaling capability — that is fundamentally a Kubernetes/cloud-native primitive (Horizontal Pod Autoscaler, §74). V1 scaling is **operator-triggered**: an engineer observes the golden-signals dashboard (§33) crossing a documented threshold and runs the scale command (§42), following a runbook (§70), not an automated policy. The Prometheus metrics already being collected for V1's dashboards (§32, §36) are exactly what a future HPA would key on — the observability investment made now is what makes auto-scaling a configuration change later, not a new instrumentation effort.

## 45. Storage Strategy

Each stateful service — PostgreSQL, Redis (RDB files), Prometheus (TSDB), Loki (chunks), Grafana (dashboards/state) — gets its **own named Docker volume**, never a bind-mount to an arbitrary host path, for cleaner permissions and portability. In production, these volumes sit on attached persistent block storage separate from the host's own root disk (described generically here since a specific cloud provider isn't fixed by this document) — this means a host replacement doesn't necessarily require a full backup restore (§39) for every failure mode; a volume can potentially be re-attached to a replacement host directly, faster than restoring from backup, while backup restore remains the guaranteed fallback for the failure modes where the volume itself is the thing lost.

---

## 46. Network Security

Restates the layered model already established (Cloudflare edge → NGINX → `app-net` → `data-net`, SDD §34.5, §11 above) — not redesigned. **New at the operational layer:** no operator ever gets direct SSH or shell access into a container running application code in production; access is to the **host** only, and host access itself is key-based (no password auth), IP-allowlisted, and — per §48 — increasingly routed through Cloudflare Access rather than a traditional bastion/VPN.

## 47. Firewall Strategy

Default-deny inbound at the host firewall, with explicit allows only for: port 443, restricted to **Cloudflare's published IP ranges** — not the open internet — since all legitimate traffic already arrives via Cloudflare's proxy (§16); anything hitting the origin IP directly is, by definition, an attempt to bypass Cloudflare's WAF and DDoS protection (§51), and the firewall simply refuses it. Port 22 is allowed only from office/VPN IP ranges (§46, §48). Every other port any container listens on is reachable only within Docker's internal networks (§11), never exposed to the host's public interface at all.

## 48. Zero Trust Considerations

**What's already zero-trust-adjacent without extra work:** every API call requires a valid, short-lived JWT regardless of network location (SDD §18) — there is no "trusted internal network" the application layer implicitly relies on. Internal service-to-service traffic within `app-net` can add mTLS as a hardening option (SDD §34.4 already flagged this as optional, not redesigned here).

**One concrete, achievable-now recommendation:** replace traditional VPN-plus-bastion access to admin surfaces (Grafana §33, staging §16, host SSH §46–47) with **Cloudflare Access**, since Cloudflare is already the DNS/edge provider (§16) — this gives per-request identity verification (device posture, SSO-backed identity, short-lived session grants) rather than perimeter-based trust, with no new vendor relationship required to get it. Full Zero Trust Network Architecture (continuous verification of every service-to-service call, not just human access) is a mature, complex model not justified at V1's scale — this section names the one piece that's genuinely cheap and valuable now, rather than treating "zero trust" as an all-or-nothing initiative.

## 49. API Gateway Strategy

**Decision: no dedicated API gateway product (Kong, Tyk, etc.) for V1 — gateway responsibilities stay distributed across the layers that already exist.** Cloudflare handles edge WAF/DDoS/coarse rate limiting (§51); NGINX handles routing and TLS termination (§12–13); FastAPI middleware handles fine-grained auth, per-tier rate limiting, and validation (API §24–26). *Tradeoff considered:* a dedicated gateway centralizes policy management and offers a plugin ecosystem, at the cost of a fourth layer to operate and learn, largely duplicating what the existing three already do well. *Recommendation:* revisit only if/when the AI-inference-service extraction anticipated in SDD §9.1 actually happens and genuine multi-service policy enforcement (consistent auth/rate-limiting across independently deployed services) becomes valuable — not before.

## 50. Rate Limiting

Application-layer rate limiting is fully specified in API §25 (token-bucket, per-tier limits) — not redesigned here. This document's addition is the **defense-in-depth layer above it**: Cloudflare's own rate-limiting rules block obvious volumetric abuse before it ever reaches the origin, and NGINX's `limit_req` provides a second, coarser origin-level limit. These two layers exist to protect origin capacity itself from being overwhelmed; the actual authoritative, per-user, per-endpoint-tier enforcement remains API §25's job, since only the application layer knows which authenticated user and tier a request belongs to.

## 51. WAF Integration

Cloudflare's WAF, already active by virtue of the proxied DNS setup (§16): managed rulesets enabled from day one, in **log-only mode initially**, graduated to **block mode** only once the false-positive rate against real traffic has been validated — a WAF that blocks in production before anyone has checked it against real usage patterns is a self-inflicted outage waiting to happen. **A product-specific idea worth including:** SENTINEL-X's own threat intelligence and IOC data (SDD FR-TI, API §10) is a natural feed into Cloudflare's custom WAF rules — known-bad, IOC-associated source IPs can be blocked at the edge using the same threat intelligence the platform already ingests for its customers, closing a genuinely coherent loop where the security product protects its own edge with its own intelligence.

## 52. Secrets Rotation

Building on §18's SOPS-based approach: JWT signing keys (Backend Blueprint §23) rotate on a schedule (e.g., every 90 days) with a **brief dual-key overlap window** — the old key remains valid for *verification* after the new key becomes the one used for *signing*, so tokens already issued don't suddenly invalidate mid-rotation. Database credentials and external API keys (CVE feed access, the cloud LLM provider key) rotate on a similar calendar cadence, **and immediately, out of cycle, upon two specific triggers**: suspected compromise, and personnel offboarding — a departing engineer who previously had secrets access is a routine, foreseeable rotation trigger, not an edge case, and is named here explicitly rather than left implicit.

## 53. Supply Chain Security

Dependencies are pinned to exact versions in lockfiles (not loose ranges) as explicit policy, not just a package-manager default. Build artifacts (§22) generate a Software Bill of Materials (SBOM) — increasingly a genuine customer expectation for security-focused products, not just an internal nicety. Base images are drawn only from official, verified sources — never an unverified third-party image of unknown provenance. Built images are signed (Sigstore/cosign-style signing) so a deployment step can verify an image's provenance and integrity before ever running it, closing the loop between "CI built this" and "this is what's actually running."

## 54. Container Hardening

Every container runs as a **non-root user** — a natural elaboration of SDD §40's already-minimal runtime images, made explicit here as policy. Root filesystems are **read-only** by default, with narrow, explicit exceptions only for paths a service genuinely needs to write to (e.g., a temp directory) — most of SENTINEL-X's containers need no runtime filesystem writes at all. Linux capabilities are dropped entirely and added back only for the specific capability a container needs (the same least-privilege principle SDD §19 applies to user permissions, applied here at the OS-capability level). No container ever runs `--privileged`, without exception.

## 55. Vulnerability Scanning

Elaborates SDD §41's Trivy image scanning in CI. **Gate policy, stated precisely so it's sustainable rather than either too lax or routinely bypassed:** builds are blocked on CRITICAL/HIGH findings **with a known fix available**; findings with no available fix or purely informational severity are tracked, not blocking — a gate that can never be satisfied gets routed around, which is worse than no gate at all. **Beyond build-time:** already-deployed images are **re-scanned on a schedule**, not only at build time — new CVEs are discovered against unchanged images constantly, and a build-time-only scan gives a false sense of "this was checked" that silently decays the moment a new CVE is published against a dependency that hasn't changed.

## 56. Dependency Management

Elaborates SDD §41's `npm audit`/`pip-audit` CI checks. Automated dependency-update PRs (Dependabot or Renovate) propose updates continuously, each validated automatically by the existing CI pipeline (§20) before a human ever reviews it — this keeps updates small and frequent rather than accumulating into a risky, big-bang upgrade months later. License compliance (already flagged as a standing check in SDD §48) is reaffirmed here as a CI gate specifically, not merely a one-time table reviewed once and forgotten.

---

## 57. Observability

Synthesizes §31–38 rather than re-deriving them: the three pillars — metrics (Prometheus, §32, §36), logs (Loki, §34, §37), and traces (OpenTelemetry, §35, scoped to V2) — work together, tied by the correlation ID that SDD §35 propagates through every request, log line, and Celery task. **The distinction worth naming:** monitoring answers *known* questions via predefined dashboards and alerts (§33, §38); observability is the ability to ask a *novel* question when something unexpected happens — "trace this one correlation ID across the whole request lifecycle" (API §2) is only possible because structured logging and metrics were built with that correlation ID in mind from the start, not bolted on after the first incident that needed it.

## 58. Health Checks

The `/health` endpoint (SDD §7's startup sequence sets its readiness flag) answers one question: is this instance able to serve traffic right now. It checks database and Redis reachability and confirms startup completed without fatal error. **It deliberately does not hard-fail on AI provider unreachability** — SDD §7 and §34 already establish that the platform must remain usable with AI disabled, so a `/health` check that treated AI reachability as a hard dependency would take the entire platform offline for an AI-provider outage, directly contradicting that principle. AI availability is surfaced as a separate, soft status flag instead.

## 59. Readiness Probes

Readiness answers "can this specific instance accept traffic *right now*" — distinct from liveness (§60). An instance can be alive (process running) but not ready: still warming up its connection pool at startup (SDD §7), or draining in-flight requests during a graceful shutdown (SDD §7's shutdown sequence). NGINX's upstream health check (§43) uses readiness to decide whether to route traffic to a given scaled `api` instance (§42) — an instance failing readiness is quietly removed from rotation, **not killed**, which is the key difference from a liveness failure.

## 60. Liveness Probes

Liveness answers a narrower, more dangerous-to-get-wrong question: "has this process fundamentally broken and needs restarting" (deadlocked, internally crashed, unresponsive) — not "are all of this instance's dependencies healthy." **A liveness check must stay minimal by design.** A common, genuinely harmful anti-pattern is checking downstream dependencies (like database connectivity) inside a liveness probe: a transient database blip would then cause every API instance to be liveness-killed and restarted simultaneously — a self-inflicted restart storm that makes a brief database hiccup into a full outage. Database/Redis connectivity belongs in **readiness** (§59), which removes an instance from rotation without killing it; liveness stays limited to "is the process itself still functioning," triggering Docker's restart policy (§10) only for genuine process-level failure.

## 61. Incident Response

On-call: primary and secondary rotation, with escalation to secondary if primary doesn't acknowledge a page within a defined window. An **incident commander** role is assigned for anything beyond a routine, single-engineer fix — someone whose job during the incident is coordination and communication, not necessarily the person typing the fix.

| Severity | Definition | Response SLA |
|---|---|---|
| SEV1 | Full outage or data-integrity risk | Immediate page, incident commander assigned |
| SEV2 | Degraded or partial functionality | Prompt response, may wait for business hours depending on impact |
| SEV3 | Minor/cosmetic, no user-facing impact | Ticketed, normal work queue |

**Blameless postmortems** are written for every SEV1/SEV2 within a defined number of business days, and feed back explicitly into two places: SDD §47's risk register (a realized risk updates its likelihood/mitigation) and this document's own future revisions — an infrastructure blueprint that never incorporates what incidents actually taught the team is a document that goes stale exactly where it matters most.

## 62. Maintenance Strategy

Planned maintenance is scheduled during observed low-traffic windows (from Prometheus/Grafana usage patterns, §32–33) and announced in advance via the `system.announcement` WebSocket event (API §22) and, ideally, a public status page. The database migration ordering constraint from §25 (backward-compatible with the outgoing app version) applies to maintenance windows exactly as it does to routine deploys — maintenance is not a license to break that discipline. A graceful maintenance mode (read-only or fully paused, mirroring SDD §7's shutdown sequence) is preferred over an abrupt stop wherever the maintenance work allows it.

## 63. Rollback Strategy

Reaffirms SDD §46's simple image-tag-swap decision — not redesigned, only made mechanically concrete: a rollback is a re-run of the CD pipeline's deploy step (§21), pointed at the previous known-good image tag (§23), which is fast specifically **because** images are never rebuilt per environment (§22) — the previous image already exists in the registry (§24), ready to redeploy immediately, no build step in the critical path.

**The one genuine complication, and why §25 exists:** application code rolls back trivially; database schema does not, in general. This is precisely why §25 requires every migration to remain compatible with the *previous* application version — it's what makes a code-only rollback safe during an incident, without also needing to reverse a schema migration under time pressure in the same emergency window.

## 64. Blue-Green Deployment

Reaffirms SDD §46: not implemented for V1, given the simple tag-swap approach (§63) already fits the Compose-based infrastructure (§9) and V1's stated availability target (99.5%, NFR-AVAIL-1) doesn't require eliminating the brief request-handling gap a redeploy can cause. **When it becomes worth the cost:** once that brief gap is genuinely unacceptable against real traffic and SLA commitments — which is also, not coincidentally, around the same point the Kubernetes migration (§74) becomes justified, where blue-green (or an equivalent "shift traffic between two live revisions" pattern) is a well-supported, much cheaper capability to add than building it by hand on top of Compose would be.

## 65. Canary Deployment

Also not implemented for V1. Genuine canary deployment needs traffic-splitting infrastructure that Compose plus NGINX can technically approximate (weighted upstreams) but can't operate well without more mature, purpose-built tooling. **What V1 gets instead, covering most of the same underlying goal:** the feature-flag discipline already established in SDD §44/§46 — incomplete or risky features ship dark and are toggled on independently of deployment — delivers most of canary deployment's actual benefit (gradual, controlled exposure to risk) without needing traffic-splitting infrastructure at all. Revisit true canary deployment (via Flagger, Argo Rollouts, or equivalent) alongside the Kubernetes migration (§74), where it's a well-trodden, well-supported pattern rather than something built and maintained by hand.

## 66. Release Strategy

Reaffirms SDD §46 (Semantic Versioning, Conventional-Commits-driven changelog, a cadence moving from biweekly toward continuous as confidence grows) — not redesigned. **Infra-layer mechanics:** creating a release tag triggers the additional `vX.Y.Z` image tag (§23) and the production promotion gate (§19, §21) in one motion — tagging *is* what starts the promotion, not a separate manual step someone might forget to run. Release notes are generated from the same Conventional Commits history already driving the changelog and published somewhere visible internally, so "what changed in this release" never requires reconstructing it from raw commit history after the fact.

---

## 67. Infrastructure Folder Structure

```
infra/
├── compose/
│   ├── docker-compose.yml            # base service definitions (§9)
│   ├── docker-compose.staging.yml    # staging overrides
│   └── docker-compose.prod.yml       # production overrides
├── nginx/
│   └── templates/                    # config templates (§13), not final rendered configs
├── github-actions/
│   └── workflows/                    # CI/CD workflow definitions (§19-21)
├── monitoring/
│   ├── prometheus/                   # scrape config templates (§32)
│   ├── grafana/                      # dashboards-as-code (§33)
│   └── loki/                         # config templates (§34)
├── scripts/
│   ├── backup.sh · restore.sh        # (§39-40)
│   └── deploy.sh                     # (§21)
└── runbooks/                         # (§70)
```

This lives alongside `apps/web` and `apps/api` in the same monorepo (SDD §25) rather than a separate infra repository — infrastructure changes and the application changes that motivate them (a new service, a new env var) are reviewable in one PR, the same "atomic cross-cutting changes" rationale SDD §25 already applied to choosing a monorepo in the first place.

## 68. Infrastructure as Code Strategy

**Decision: no full Terraform-managed cloud infrastructure for V1 — a lightweight, versioned provisioning approach (e.g., an Ansible playbook or well-documented shell scripts) for host bootstrap instead.** *Rationale:* V1's topology is raw Linux hosts running Docker, not a set of cloud-provider-specific managed resources (VPCs, managed databases, managed Kubernetes) — Terraform's core value proposition is managing exactly that kind of cloud-native resource graph, which V1 deliberately doesn't have yet. What genuinely needs codifying — Docker installation, firewall rules (§47), user/SSH setup — is captured as versioned, reviewable scripts in `infra/scripts/` (§67) rather than manually clicked through, without adopting a heavier tool than the problem currently requires.

**Explicit trigger to adopt Terraform:** the moment a specific cloud provider is chosen and cloud-native resources (a managed Postgres instance, a managed Kubernetes cluster) enter the picture — tied directly to the Kubernetes migration discussion in §74, not a separate, independent decision point.

## 69. Production Checklist

- [ ] Every NFR target (SDD §6) validated under realistic load, not just functionally verified
- [ ] Backup restoration tested end-to-end, not just "backups are running" (§39)
- [ ] DR runbook drilled at least once before go-live (§40, §70)
- [ ] TLS configuration independently graded (an external SSL test, not just "we enabled HTTPS") (§14-15)
- [ ] WAF running in block mode with a validated false-positive rate against real traffic patterns (§51)
- [ ] Every development-time default secret rotated to a production-unique value (§18, §52)
- [ ] Health, readiness, and liveness checks verified under simulated failure, not just the happy path (§58-60)
- [ ] Alerting tested end-to-end — a synthetic alert actually reaches the right on-call person (§38, §61)
- [ ] Vulnerability scan clean of blocking findings (§55)
- [ ] Every runbook in §70 reviewed by someone other than its author
- [ ] Rollback exercised at least once in staging, not just designed on paper (§63)
- [ ] Rate limits and WAF rules validated against expected legitimate usage, confirming they don't false-positive-block real traffic
- [ ] Monitoring dashboards reviewed by the whole on-call rotation, not only the engineer who built them (§33, §61)

## 70. Operational Runbooks

Full runbook content is out of this document's scope (it belongs in `infra/runbooks/`, §67); this section fixes the **index and format** every runbook follows, so an on-call engineer under pressure at 3am finds the same structure every time: **Trigger** (the specific condition that means "use this runbook") → **Preconditions** (what to confirm before acting) → **Steps** → **Verification** (how to confirm the fix worked) → **Rollback-of-the-runbook** (what to do if following the runbook itself makes things worse).

Required runbooks at minimum: Deploy (§21), Rollback (§63), DR/Restore (§40), Certificate Renewal Failure (§15), Incident Response (§61), Scale-Up/Scale-Down (§42, §44), Secrets Rotation (§52). Each is written, and reviewed by someone other than its author, before it's needed for real (§69).

## 71. Risks & Trade-offs

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Single-host V1 topology is a real availability ceiling | Medium | Medium | Named explicitly (§41) rather than hidden; concrete V2 HA path already defined, not vague |
| **Cloudflare as a single external dependency for DNS, edge, and WAF** | Low | High | A genuine vendor-concentration risk worth stating plainly, not glossed over in enthusiasm for the platform: a Cloudflare outage is a SENTINEL-X edge outage. Mitigation: monitor Cloudflare's own status feed, and maintain a documented (even if manual) fallback path to point DNS directly at the origin, accepting temporarily reduced edge protection, rather than having zero fallback |
| Manual, operator-triggered scaling in V1 (§44) | Medium | Low–Medium | Could lag a sudden traffic spike; mitigated by conservative resource headroom (§10) plus a fast, rehearsed scale-up runbook (§70) |
| **Loss of the SOPS/age private key** | Low | High | The age key is a single point of failure for every secret it protects (§18) — mitigated by securely backing up the key itself (e.g., split via secret-sharing among multiple trusted individuals, or stored in at minimum two independent secure locations), not just backing up the secrets it decrypts |
| Compose (not Kubernetes) scaling ceiling | Medium | Medium | Known and named throughout (§9, §39, §41–44, §74), with explicit, concrete trigger conditions already stated rather than an open-ended "we'll deal with it later" |

## 72. Best Practices

The recurring principles underneath this entire document, stated once, consolidated:

- **Same shape, different size** across dev/staging/production (§3, §6–7) — never a fundamentally different system that happens to share a name.
- **Never rebuild per environment** (§22, §63) — what was tested is, bit-for-bit, what runs.
- **Additive-first database migrations** (§25, §63) — what makes rollback safe without a simultaneous schema reversal.
- **Operators touch hosts, not application containers** (§46) — and increasingly, identity-verified access (§48) over perimeter trust.
- **Default-deny networking**, every layer (§11, §47).
- **Every alert that pages someone must be actionable** (§38) — otherwise it belongs on a dashboard, not in the paging path.
- **Tested, not assumed** — backups (§39), DR (§40), rollback (§63), and runbooks (§70) are all claims that require evidence, not just a documented intention.
- **Named scale-up triggers, not vague future-proofing** — the same discipline SDD §38 established for the application layer, applied consistently to every deferred infrastructure capability in this document (§9, §41, §44, §64–65, §74).

## 73. Cost Optimization

V1's deliberately modest topology — a small number of hosts, no auto-scaling, no multi-region — **is** the primary cost optimization, not a compromise awaiting a "real" infrastructure later; jumping straight to Kubernetes and multi-region for a platform at SDD §6's stated scale would be spending against a problem that doesn't exist yet. Concrete additional levers: registry pruning bounds storage cost (§24); log and metric retention windows are sized deliberately (§32, §34, §37) rather than "keep everything forever" by default; resource limits (§10) are set from **observed** staging load, not generously guessed defaults that quietly waste capacity. Reserved or committed-use pricing is deferred until a specific cloud provider is chosen and usage is stable enough to commit against — premature commitment against unknown future usage patterns is its own cost risk.

## 74. Future Kubernetes Migration

Consolidates every "revisit at the Kubernetes migration" flag raised throughout this document into one trigger and one consequence list. **Trigger** (reaffirming SDD §39, not redefined here): sustained need for zero-downtime rolling deploys, or multi-node autoscaling — not simply "more than one container running."

**What becomes easier, not harder, once that trigger is hit** — because the groundwork was laid deliberately in V1:

| Capability | V1 State | Post-Migration |
|---|---|---|
| Scaling | Manual `--scale` (§42, §44) | Horizontal Pod Autoscaler, keyed on the *same* Prometheus metrics already collected (§32, §36) |
| Reverse proxy / ingress | NGINX (§12) | Traefik's Kubernetes Ingress Controller is a well-trodden alternative worth re-comparing (§12) |
| Deployment mechanism | Push-via-SSH (§21) | A GitOps operator (ArgoCD/Flux) — the natural fit this document explicitly deferred, not rejected outright (§21) |
| Zero-downtime deploys | Simple tag-swap (§63) | Native rolling updates, and blue-green/canary become well-supported rather than hand-built (§64–65) |

Every one of these was flagged with its specific trigger *at the point the V1 decision was made*, not discovered as a surprise later — that traceability is itself the point of this section.

## 75. Future Multi-Region Deployment

**Two different things both called "multi-region" are worth explicitly distinguishing:** (1) a *customer's* physical buildings/sites spread across geography — already designed for via the Digital Twin's multi-building support (SDD FR-DT-6) and the roadmap's multi-site federation (SDD §8, V2.2) — and (2) SENTINEL-X's *own hosting infrastructure* running across multiple geographic regions, which is what this section actually addresses and is **not** built for V1. Given SENTINEL-X's target users are enterprise SOC teams typically operating from a concentrated deployment rather than a globally distributed consumer base, multi-region hosting is a lower-priority capability than it would be for a consumer-facing global product, and is deferred without a firm trigger beyond "a specific enterprise customer's latency or data-residency requirement makes it necessary" — a real, but not yet observed, driver.

## 76. Future Edge Deployment

Two distinct senses of "edge," both worth naming: (1) Cloudflare Workers-style edge compute for latency-sensitive logic — low priority, no concrete driving need identified yet; (2) a **lightweight, on-premise edge gateway** deployed at a customer's physical site, bridging local ESP32/MQTT hardware (§34–35, SDD §8 V2.0) to the cloud-hosted SENTINEL-X backend without every individual sensor needing direct internet connectivity. **The second sense is the one actually relevant to SENTINEL-X's stated roadmap** — a local gateway that batches and forwards hardware telemetry is a natural, likely future need given the Digital Twin's physical-sensing ambitions, and is flagged here as the more probable "edge deployment" this platform eventually builds, rather than a generic compute-at-the-edge play.

## 77. Enterprise Recommendations

What a Fortune 500 security buyer would specifically look for, addressed directly: **single-tenant, isolated deployment per enterprise customer** (SDD §7's V1 scope) is reframed here deliberately as a *feature*, not merely a current limitation — many enterprise security buyers explicitly prefer isolated, single-tenant deployments over shared multi-tenant SaaS for exactly this category of product, since it removes an entire class of cross-tenant-isolation concerns from their own risk assessment of SENTINEL-X itself. **Compliance posture:** SDD's aspirational SOC 2/ISO 27001 alignment (NFR-COMPL-1) is what this entire document's practices (backups tested, DR drilled, access controlled and audited, secrets rotated, vulnerabilities scanned) are actually building evidence toward, one control at a time. **Right-to-audit:** enterprise security buyers routinely want to penetration-test a security product before trusting it — this infrastructure is built assuming that will happen (segmented networks, no security-through-obscurity anywhere in this document, principle of least privilege throughout §46–56), not designed to be surprised by it.

## 78. Final DevOps Blueprint Summary

Every genuinely new decision in this document — Cloudflare's two-hop TLS mode (§15), NGINX reaffirmed over Traefik (§12), push-via-SSH over GitOps (§21), SOPS over a cloud secrets manager (§18), RabbitMQ scoped narrowly to MQTT (this document's opening finding) — follows the same throughline as the three documents before it: **boring, well-understood infrastructure, deliberately matched to SDD §6's actual V1 scale, with every deferred capability given a concrete, named trigger rather than vague future-proofing.** Nothing here is built because it sounds like what a "Fortune 500 platform" should have; everything here is built because a specific requirement, threat, or scale target in the SDD, API Spec, or Backend Blueprint made it necessary — and where something wasn't yet necessary, this document says so plainly, and names exactly what changes when it becomes necessary.

---

*End of DevOps & Infrastructure Blueprint — SENTINEL-X v1.0 (Draft for Engineering Review). Fourth and final document in the current set, companion to the SDD, API & WebSocket Specification, and Backend Engineering Blueprint (§1–10).*
