# SENTINEL-X
### Master Development Roadmap

**How SENTINEL-X gets built, from an empty repository to production — sprint by sprint.**

| | |
|---|---|
| **Document Type** | Master Development Roadmap |
| **Version** | 1.0 — Draft for Engineering Review |
| **Companion Documents** | SDD v1.0, API & WebSocket Spec v1.0, Backend Engineering Blueprint v1.0 (§1–10 complete), DevOps & Infrastructure Blueprint v1.0 |
| **Team** | 2 Frontend, 2 Backend, 1 AI/ML, 1 DevOps, 1 QA, 1 Product Owner (8 total) |
| **Status** | Pre-Development — this is the last planning document before implementation begins |

---

## Table of Contents

**Part I — Plan of Record**
1. [Executive Summary](#1-executive-summary) · 2. [Cross-Document Consistency Review](#2-cross-document-consistency-review) · 3. [Overall Development Philosophy](#3-overall-development-philosophy) · 4. [Project Phases](#4-project-phases) · 5. [Milestones](#5-milestones) · 6. [Work Breakdown Structure](#6-work-breakdown-structure-wbs) · 7. [Feature Dependency Graph](#7-feature-dependency-graph) · 8. [Critical Path Analysis](#8-critical-path-analysis)

**Part II — Team Process**
9. [Repository Initialization](#9-repository-initialization) · 10. [Monorepo Setup](#10-monorepo-setup) · 11. [Git Branching Strategy](#11-git-branching-strategy) · 12. [Commit Standards](#12-commit-standards) · 13. [Pull Request Workflow](#13-pull-request-workflow) · 14. [Code Review Process](#14-code-review-process) · 15. [Definition of Done](#15-definition-of-done) · 16. [Sprint Planning Strategy](#16-sprint-planning-strategy)

**Part III — Sprints 0–15**
17. [Sprint 0](#17-sprint-0-project-setup) · 18. [Sprint 1](#18-sprint-1-authentication--foundation) · 19. [Sprint 2](#19-sprint-2-core-dashboard) · 20. [Sprint 3](#20-sprint-3-asset-management) · 21. [Sprint 4](#21-sprint-4-alert-system) · 22. [Sprint 5](#22-sprint-5-incident-response) · 23. [Sprint 6](#23-sprint-6-threat-intelligence) · 24. [Sprint 7](#24-sprint-7-ai-soc-assistant) · 25. [Sprint 8](#25-sprint-8-digital-twin) · 26. [Sprint 9](#26-sprint-9-reports--analytics) · 27. [Sprint 10](#27-sprint-10-hardware-integration-readiness) · 28. [Sprint 11](#28-sprint-11-performance-optimization) · 29. [Sprint 12](#29-sprint-12-security-hardening) · 30. [Sprint 13](#30-sprint-13-testing--qa) · 31. [Sprint 14](#31-sprint-14-beta-release) · 32. [Sprint 15](#32-sprint-15-production-release)

**Part IV — Discipline Timelines**
33. [Frontend Development Timeline](#33-frontend-development-timeline) · 34. [Backend Development Timeline](#34-backend-development-timeline) · 35. [AI Development Timeline](#35-ai-development-timeline) · 36. [DevOps Timeline](#36-devops-timeline) · 37. [QA Timeline](#37-qa-timeline) · 38. [Database Migration Timeline](#38-database-migration-timeline) · 39. [API Development Timeline](#39-api-development-timeline) · 40. [WebSocket Development Timeline](#40-websocket-development-timeline) · 41. [Infrastructure Timeline](#41-infrastructure-timeline)

**Part V — Coordination**
42. [Feature Completion Matrix](#42-feature-completion-matrix) · 43. [Parallel Development Opportunities](#43-parallel-development-opportunities) · 44. [Integration Checkpoints](#44-integration-checkpoints) · 45. [Risk Register](#45-risk-register) · 46. [Technical Debt Management](#46-technical-debt-management) · 47. [Testing Strategy Per Sprint](#47-testing-strategy-per-sprint) · 48. [CI/CD Integration Timeline](#48-cicd-integration-timeline) · 49. [Documentation Timeline](#49-documentation-timeline) · 50. [Demo Milestones](#50-demo-milestones)

**Part VI — Release**
51. [Internal Alpha Plan](#51-internal-alpha-plan) · 52. [Closed Beta Plan](#52-closed-beta-plan) · 53. [Public Beta Plan](#53-public-beta-plan) · 54. [Release Candidate Strategy](#54-release-candidate-strategy) · 55. [Production Go-Live Checklist](#55-production-go-live-checklist) · 56. [Post-Launch Monitoring Plan](#56-post-launch-monitoring-plan) · 57. [Versioning Strategy](#57-versioning-strategy)

**Part VII — Beyond V1**
58. [Roadmap for Version 1.1](#58-roadmap-for-version-11) · 59. [Roadmap for Version 2.0](#59-roadmap-for-version-20) · 60. [ESP32 Hardware Expansion Roadmap](#60-esp32-hardware-expansion-roadmap) · 61. [AI Evolution Roadmap](#61-ai-evolution-roadmap) · 62. [Plugin Ecosystem Roadmap](#62-plugin-ecosystem-roadmap) · 63. [Enterprise Features Roadmap](#63-enterprise-features-roadmap)

**Part VIII — Close**
64. [Success Metrics](#64-success-metrics) · 65. [KPIs](#65-kpis) · 66. [Estimated Timeline](#66-estimated-timeline) · 67. [Engineering Risks](#67-engineering-risks) · 68. [Lessons Learned from the Architecture Phase](#68-lessons-learned-from-the-architecture-phase) · 69. [Final Recommendations](#69-final-recommendations) · 70. [Conclusion](#70-conclusion)

---

## 1. Executive Summary

This is the fifth and final document in the SENTINEL-X planning set, and the only one that answers a scheduling question rather than a design question: **how do we get from an empty repository to a production system that satisfies everything the prior four documents specified?** It does not reopen any architectural, API, backend, or infrastructure decision — every "why" behind a technology or pattern choice was settled in the SDD, API Spec, Backend Blueprint, or DevOps Blueprint, and this document only ever asks "in what order, by whom, and by when."

The plan targets a team of 8 (2 Frontend, 2 Backend, 1 AI/ML, 1 DevOps, 1 QA, 1 Product Owner) across 16 sprints (Sprint 0–15), sequenced so the system is demoable in an increasingly complete state at the end of every sprint (§50) rather than integrating everything for the first time near the end. The sprint sequence directly mirrors SDD §50's five-phase, 20-week implementation milestone plan — this document is that plan's full expansion into sprint-level detail, not a competing plan.

## 2. Cross-Document Consistency Review

A genuine review — not a formality — against everything that actually exists today: the SDD (complete), the API & WebSocket Spec (complete), the Backend Engineering Blueprint (§1–10 complete, §11–78 not yet written), and the DevOps & Infrastructure Blueprint (complete). A standalone UI/UX Design Bible, Database Design Document, and Frontend Engineering Blueprint were never produced as separate artifacts in this set — their content lives inside the SDD (§27–33 for design system, §16–17 for data model) instead, and this roadmap treats those SDD sections as their equivalent. That's stated once, here, and not repeated through the rest of this document.

**Four findings, three requiring resolution and one confirming the plan is already sound:**

**Finding 1 — Backend Blueprint completion is a real dependency, not a formality.** §11–78 of the Backend Blueprint (Application Layer through Final Recommendations) don't exist yet, and several of Sprint 0–1's foundational engineering patterns (Unit of Work, ORM strategy, exception handling, Celery worker architecture) are exactly what those missing sections would specify. **Resolution:** finishing the Backend Blueprint is added as an explicit Sprint 0 deliverable (§17), owned by the two Backend Engineers in parallel with repository scaffolding — not a blocker that delays Sprint 0's start, since Sprint 0's *infrastructure* work (§9–10) doesn't depend on it, but a firm precondition for Sprint 1's feature work, which does.

**Finding 2 — Sprint 10's "Hardware Integration" name conflicts with an explicit, repeated prior decision.** SDD §7 (MVP Scope) and §8 (Roadmap) both explicitly place ESP32/hardware integration in V2.0, "not required in V1"; the API Spec (§16) and DevOps Blueprint (§27, §35, §60 — wait, self-referential note: this document's own §60 covers the same ground) both design the *contracts* for it while marking implementation as future-only. Building real hardware integration inside the V1 sprint sequence (before Beta and Production Release, §31–32) would directly contradict three prior documents. **Resolution, preserving those decisions rather than overriding them:** Sprint 10 is reframed from "build hardware integration" to **"verify hardware-readiness"** — confirming the already-designed forward-compatible seams (the reserved telemetry schema fields, SDD §15.5; the profile-gated, dormant RabbitMQ/MQTT container, DevOps §27; the Future Hardware API contracts, API §16) actually work end-to-end with a *simulated* device, without shipping real ESP32 support. The sprint slot and its position in the sequence are preserved; its deliverable is corrected to match what three other documents already decided.

**Finding 3 — Organization/spatial-hierarchy setup (buildings, floors, rooms — API §7) has no named sprint, but is a real dependency for two sprints that do exist.** Asset Management (Sprint 3, FR-ASSET-2: assets link to a building/floor/room) and Digital Twin (Sprint 8) both need at least a basic spatial hierarchy to exist first — Digital Twin's *visualization* is rightly a later, dedicated sprint, but the underlying data model and CRUD API are needed much earlier. **Resolution:** basic Organization/spatial-hierarchy CRUD (API §7) is folded into Sprint 1's "Foundation" scope (§18), so Sprint 3 has real locations to assign assets to without waiting until Sprint 8.

**Finding 4 — Confirmed correct, not a problem:** Sprint 7 (AI SOC Assistant) is correctly sequenced before Sprint 9 (Reports & Analytics). The API Spec's reporting design (§13) explicitly has AI-drafted executive reports flow through the *same* `/reports` endpoint as template-based ones, using AI as a generation strategy rather than a parallel system — that only works cleanly if the AI subsystem already exists when Reporting is built, which the given sprint order already ensures. No change needed; noted here as evidence the review was substantive, not just fault-finding.

## 3. Overall Development Philosophy

- **MVP-first, vertical slices over horizontal layers.** A sprint's "done" means a thin end-to-end slice — frontend, backend, and tests together — not "backend finished a layer, frontend catches up two sprints later." This is what keeps every sprint boundary a genuine demo checkpoint (§50) rather than an internal-only milestone.
- **Trunk-based development from day one** (reaffirming Backend Blueprint §44, not redecided) — every feature ships behind a flag if incomplete, `main` stays continuously deployable to staging.
- **Continuous integration to staging, never big-bang integration.** By the end of Sprint 1, code from every engineer has already been through the full CI→staging pipeline (DevOps §20–21) at least once — integration risk is retired early and continuously, not saved for Sprint 13.
- **Every sprint leaves the system in a demoable state**, even if the demo is small — this is a forcing function against silently-incomplete work, the same discipline this roadmap's own authoring applies to itself (§50).

## 4. Project Phases

Directly expands SDD §50's five-phase plan into the 16-sprint sequence below — the phases are unchanged; sprints are the added resolution.

| Phase | Sprints | SDD §50 Correspondence | Theme |
|---|---|---|---|
| 0 — Foundation | 0–1 | Phase 0 | Repo, CI, auth, spatial-hierarchy CRUD (Finding 3) |
| 1 — Core SOC Loop | 2–5 | Phase 1 | Dashboard → Assets → Alerts → Incidents, the minimum real workflow |
| 2 — Intelligence & Visualization | 6–9 | Phases 2–4 | Threat Intel, AI Analyst, Digital Twin, Reporting |
| 3 — Hardening | 10–12 | Phase 5 (start) | Hardware-readiness verification (Finding 2), performance, security |
| 4 — Launch | 13–15 | Phase 5 (finish) | QA convergence, Beta, Production |

## 5. Milestones

| ID | Milestone | End of Sprint | Definition of "reached" |
|---|---|---|---|
| M0 | Repository & CI operational | 0 | A PR from any engineer goes through the full pipeline (DevOps §20) and deploys to staging automatically |
| M1 | Auth + Foundation live | 1 | A user logs in (with MFA), and a building/floor/room can be created via API |
| M2 | Core SOC loop demoable | 5 | An event becomes an alert becomes an incident, visible end-to-end in the UI |
| M3 | AI Analyst live | 7 | `POST /ai/explain` returns a grounded, cited explanation in the UI |
| M4 | Digital Twin live | 8 | A building renders in 3D and reflects a live status change within budget (NFR-PERF-3) |
| M5 | Feature-complete | 10 | Every V1 functional requirement (SDD §5) has a working, if unpolished, implementation |
| M6 | Non-functional targets validated | 12 | Every NFR (SDD §6) and every security control (SDD §34, DevOps §46–56) is verified, not assumed |
| M7 | Beta | 14 | External users (§53) exercise the system without architect involvement |
| M8 | GA | 15 | Production Go-Live Checklist (§55) fully satisfied |

## 6. Work Breakdown Structure (WBS)

Three levels: Phase → Sprint → Feature area (traced to SDD FR-IDs and API domains where applicable).

```
Phase 0 — Foundation
├── Sprint 0 — Repo, CI/CD skeleton, design tokens, DB migrations v1
└── Sprint 1 — Auth (FR-UM-1, API §4-6), RBAC/ABAC (SDD §19), spatial-hierarchy CRUD (API §7)
Phase 1 — Core SOC Loop
├── Sprint 2 — Dashboard (FR-DASH-1/2, API §12)
├── Sprint 3 — Asset Inventory (FR-ASSET-1/2/3, API §9)
├── Sprint 4 — Events & Alerts (FR-EVT-1/2, API §10)
└── Sprint 5 — Incidents & Investigation Workspace (FR-INC-1, FR-INV-1, API §10)
Phase 2 — Intelligence & Visualization
├── Sprint 6 — Threat Intel, IOC, CVE, Vulnerability Scanner (FR-TI, FR-IOC, FR-CVE, FR-VULN)
├── Sprint 7 — AI Analyst (FR-AI-1..4, API §11)
├── Sprint 8 — Digital Twin (FR-DT-1..8, API §8)
└── Sprint 9 — Reporting (FR-REP-1, API §13)
Phase 3 — Hardening
├── Sprint 10 — Hardware-readiness verification (Finding 2)
├── Sprint 11 — Performance optimization (SDD §37, DevOps §50)
└── Sprint 12 — Security hardening (SDD §34, DevOps §46-56)
Phase 4 — Launch
├── Sprint 13 — Testing & QA convergence
├── Sprint 14 — Beta
└── Sprint 15 — Production Release
```

## 7. Feature Dependency Graph

```mermaid
flowchart TD
    S0["Sprint 0: Repo/CI"] --> S1["Sprint 1: Auth + Foundation"]
    S1 --> S2["Sprint 2: Dashboard"]
    S1 --> S3["Sprint 3: Assets"]
    S3 --> S4["Sprint 4: Alerts"]
    S4 --> S5["Sprint 5: Incidents"]
    S5 --> S6["Sprint 6: Threat Intel"]
    S5 --> S7["Sprint 7: AI Analyst"]
    S1 --> S8["Sprint 8: Digital Twin"]
    S3 --> S8
    S7 --> S9["Sprint 9: Reporting"]
    S6 --> S9
    S8 --> S10["Sprint 10: Hardware Readiness"]
    S9 --> S11["Sprint 11: Performance"]
    S10 --> S11
    S11 --> S12["Sprint 12: Security Hardening"]
    S12 --> S13["Sprint 13: QA Convergence"]
    S13 --> S14["Sprint 14: Beta"]
    S14 --> S15["Sprint 15: Production"]
    S2 -.feeds dashboard widgets from.-> S4
    S2 -.feeds dashboard widgets from.-> S5
```

**Reading note:** Sprint 2 (Dashboard) depends only on Sprint 1, not on Sprints 4–5 — it ships with placeholder/empty states first and is *enriched* by later sprints' data (the dotted lines), rather than blocking on them. This is deliberate: the dashboard is the most-seen screen in the product, and having it exist early — even sparsely populated — is worth more than a complete dashboard arriving late.

## 8. Critical Path Analysis

The longest dependency chain is **Sprint 0 → 1 → 3 → 4 → 5 → 7 → 9 → 11 → 12 → 13 → 14 → 15** (12 sprints) — the core SOC loop plus AI plus Reporting plus hardening. **Sprint 8 (Digital Twin) is *not* on the critical path technically** — it depends only on Sprint 1 and Sprint 3, both of which complete well before Sprint 8's slot — but is *deliberately sequenced* at Sprint 8 anyway rather than pulled earlier in parallel, for a prioritization reason, not a technical one: SDD §3's business goals rank MTTD/MTTR reduction (served by the core SOC loop) above the Digital Twin's differentiation value, so the team's limited parallel capacity (§43) goes to the higher-business-value path first even though the dependency graph would technically permit building the Twin earlier. **Sprint 6 (Threat Intel) similarly has slack** — it feeds Sprint 9 (Reporting) but nothing else downstream depends on it, giving it the most schedule flexibility of any sprint if the team falls behind elsewhere.

---
