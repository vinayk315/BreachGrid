# SENTINEL-X — Frontend Engineering Blueprint
Version 1.0 · Operationalizes SDD (frontend sections), UI/UX Design Bible, and the API & WebSocket Specification into engineering practice. No UI, architecture, database, or API decisions are re-opened here — this document answers *how to build*, not *what to build*.

---

## 1. Executive Summary
This is the handbook a React engineer reads before writing a line of SENTINEL-X frontend code: how the repo is organized, how data moves from the API/WS layer into components, how the Twin's Three.js layer is engineered without becoming a performance or memory-leak liability, and what "done" means for tests, accessibility, and a PR. It assumes the reader has already read the UI/UX Design Bible (what it looks like) and the API & WebSocket Spec (what data is available) — this document is the layer in between.

## 2. Frontend Architecture
Feature-based, not type-based (confirmed by SDD §12/§25 — not re-decided here, only elaborated). Four layers, strict one-directional dependency:
```mermaid
flowchart TB
    APP[app/ — routing, providers, shell layout]
    FEATURES[features/* — one folder per SOC/Twin module]
    SHARED[shared/ — reusable, non-domain components & hooks]
    CORE[core/ — API client, WS client, auth, design-system primitives]

    APP --> FEATURES
    FEATURES --> SHARED
    FEATURES --> CORE
    SHARED --> CORE
```
**Enforced rule:** a feature never imports from another feature directly (e.g., `features/incidents` never imports from `features/twin`). Cross-feature needs go through `core` (shared stores, e.g. the "current investigation context" bridging Twin and SOC per UI Bible §24) or are lifted into `shared`. This is enforced with an ESLint import-boundary rule (`eslint-plugin-boundaries` or an equivalent custom rule), not just a convention in a README — conventions that aren't enforced by tooling erode within a few sprints on a multi-engineer team.

## 3. Feature-Based Folder Structure
Each feature folder is self-contained and mirrors an API & WebSocket Spec resource group (§5 of that document) 1:1 — this mapping is deliberate so "which folder owns this data" is never ambiguous:
| Feature folder | Owns (API resource group) |
|---|---|
| `auth/` | `/auth/*` |
| `dashboard/` | Composed from other features' data, owns only layout/widget-registry state |
| `twin/` | `/twin/*` |
| `assets/` | `/assets` |
| `detection/` | `/events`, `/alerts`, `/incidents` |
| `threat-intel/` | `/iocs`, `/cves`, `/threat-intel` |
| `vulnerabilities/` | `/vulnerabilities` |
| `mitre/` | `/mitre` |
| `hunting/` | `/hunts` |
| `ai-analyst/` | `/ai/*` |
| `reports/` | `/reports` |
| `notifications/` | `/notifications` |
| `admin/` | `/users`, `/roles`, `/permissions`, `/settings` |
| `audit/` | `/audit-log` |

Inside every feature: `components/` (feature-local UI), `hooks/` (data hooks wrapping TanStack Query), `api/` (the feature's Axios calls + Query key factory), `store/` (feature-local Zustand slice, only if needed — many features need none), `types/`, `routes.tsx` (the feature's own route definitions, composed into the app router by `app/`, not the reverse — features don't know about the global router, keeping them independently testable/extractable).

## 4. Module Responsibilities
| Layer | Responsibility | Must NOT do |
|---|---|---|
| `app/` | Root providers, top-level router, shell layout (sidebar/topbar per UI Bible §7-8) | Contain business logic or direct API calls |
| `features/*` | Own routes, data-fetching, feature-local state, feature-local components | Import from a sibling feature |
| `shared/` | Cross-feature reusable components (data tables, charts, empty/loading/error states) with no knowledge of any specific resource shape | Import from `features/*` |
| `core/` | Auth session, API client, WS client, design-system primitives (Risk Ring, Bracket Frame, Severity Badge), global stores | Contain feature-specific logic |

## 5. Application Bootstrap Flow
```mermaid
sequenceDiagram
    participant Browser
    participant Main as main.tsx
    participant Providers
    participant Auth as Auth bootstrap
    participant Router

    Browser->>Main: load
    Main->>Providers: mount QueryClientProvider, ThemeProvider, RouterProvider
    Providers->>Auth: GET /auth/me
    alt authenticated
        Auth-->>Router: render shell + role-gated nav
        Router->>Router: WS ticket fetch + connect (§11)
    else 401
        Auth-->>Router: redirect to /login
    end
```
`GET /auth/me` (API Spec §3) is the single bootstrap call the whole app waits on before rendering anything role-gated — resolved roles/permissions/ABAC scope from that response seed the auth store (§9) once, at startup, not re-derived per-component.

## 6. Routing Architecture
React Router, route tree matching the UI/UX Bible's Screen Hierarchy (§5) exactly. Every top-level feature route is `React.lazy`-loaded (§29). Layout routes provide the persistent shell (sidebar/topbar, UI Bible §6-8); a `<RequireAuth>` wrapper gates the whole authenticated tree, and a `<RequirePermission key="...">` wrapper gates individual routes/route-groups (Admin, Reports) using the permission set from `/auth/me` — both are thin route-level guards, not scattered `if` checks inside page components.

## 7. Authentication Flow
Operationalizes API Spec §3 exactly:
- **Access token**: held in memory only (auth store, §9) — never `localStorage`/`sessionStorage`, so it isn't readable by an injected script in an XSS scenario.
- **Refresh token**: never touched by JavaScript — it's the httpOnly cookie the API spec already defined; the browser sends it automatically on `/auth/refresh`.
- **Axios interceptor**: a response interceptor catches `401`, calls `/auth/refresh` once, retries the original request with the new access token; a second `401` after refresh (refresh itself failed) clears the auth store and redirects to `/login`. Concurrent requests that 401 simultaneously share a single in-flight refresh call (a dedup lock), not one refresh call per failed request.
- **MFA**: login's `{mfa_required, mfa_challenge_token}` response drives a dedicated MFA-entry route state, not a modal spliced into the login form — keeps the state machine (`credentials → mfa → authenticated`) explicit and testable.
- **WS ticket**: fetched by the WS client itself (§11) immediately after successful auth, not by any feature component.

## 8. Authorization Strategy
RBAC/ABAC data from `/auth/me` drives three things: (1) route guards (§6), (2) conditional nav rendering (sidebar items the caller's role can't use are hidden, not disabled-and-visible, per UI Bible §7), (3) inline action gating (`<RequirePermission>` wrapping individual buttons — e.g., "Attach to Incident" only renders for `IR+`). **This is UX convenience only.** The API is the real enforcement boundary (API Spec §4) — frontend authz can be wrong, stale, or bypassed via devtools, and none of that should ever be a security assumption. This is stated explicitly in code review standards (§43) so it doesn't get treated as a security control by a future engineer who wasn't in this decision.

## 9. State Management
Confirmed split (SDD §24): **TanStack Query owns all server state, Zustand owns all client/UI state.** The discipline that keeps this from eroding: if a piece of state can be refetched from the API, it does not belong in Zustand.
**Multiple small stores, not one global store** — independent re-render scoping, easier unit testing, and boundaries that mirror the feature architecture (§2):
| Store | Contents |
|---|---|
| `authStore` | Current user, roles, permissions, ABAC scope, access token |
| `uiStore` | Sidebar collapsed state, command palette open/closed, active theme/density |
| `investigationContextStore` | The cross-pillar bridge (UI Bible §24) — currently-focused incident/asset/twin-location, shared between the SOC and Twin features without either importing the other |
| `notificationStore` | Toast queue (ephemeral; the durable notification list itself is Query-owned, per §24 below) |
| `twinRuntimeStore` | High-frequency Twin telemetry state — deliberately **not** Query-owned; see §19 for why |
Query key factories live per-feature (§3) and mirror API paths exactly (`['incidents', id]`, `['incidents', id, 'timeline']`) so cache invalidation after a mutation is mechanical, not guesswork.

## 10. API Layer
Single Axios instance (`core/api-client`), configured once: base URL from environment (§34), auth header injection from `authStore`, the refresh interceptor (§7), and a response interceptor that normalizes every RFC 7807 error (API Spec §10) into one consistent frontend `ApiError` shape (`{type, title, status, detail, fieldErrors?}`) — every feature's error handling (§22) consumes this one shape, never raw Axios errors. Cursor-paginated list endpoints (API Spec §2) are wrapped via `useInfiniteQuery`, not manual `page` state. Mutations that the API spec marks idempotency-key-eligible (scans, report generation/export — API Spec §12) generate a client-side UUID once per user action and reuse it across retries, not a new key per retry attempt (that would defeat the point).

## 11. WebSocket Client Architecture
One WS client singleton in `core/`, not one connection per feature or component.
```mermaid
sequenceDiagram
    participant Feature as Feature hook (useWSTopic)
    participant Client as WS Client (singleton)
    participant API as REST
    participant Server as WS Gateway

    Feature->>Client: subscribe("incidents:inc_123")
    Client->>Client: refcount topic (first subscriber?)
    alt first subscriber to this topic
        Client->>Server: {type:"subscribe", topics:[...]}
    end
    Server-->>Client: pushed messages on that topic
    Client->>Client: route by envelope.type to registered handlers
    Feature-->>Feature: handler updates Query cache or a store
    Note over Client,Server: On drop: backoff 1s,2s,4s,8s,16s,30s (capped)+jitter,<br/>fresh ticket via POST /auth/ws-ticket, re-subscribe every still-mounted topic
```
**Reference-counted subscriptions:** if three components on screen all care about `incidents:inc_123` (list row, detail panel, timeline widget), the client sends exactly one `subscribe` message and fans the messages out locally — components subscribe/unsubscribe via a `useWSTopic(topic, handler)` hook that increments/decrements the refcount on mount/unmount, so the server-side subscription lifetime matches "is anyone on screen who cares," not any single component's lifecycle.
**Message routing:** the envelope's `type` field (API Spec §8.2) dispatches to per-feature-registered handlers. Two handling patterns, chosen per message type (elaborated in §19):
- Most message types (`alert.created`, `incident.updated`, `notification.created`, `scan.completed`) → handler calls `queryClient.setQueryData`/`invalidateQueries`. Normal React reactivity, correct default.
- `twin.object.status` (potentially high-frequency) → handler writes to `twinRuntimeStore` via Zustand's non-reactive `subscribe`/`setState`, deliberately bypassing Query and component re-renders — see §19.

## 12. Component Architecture
Three tiers: **primitives** (`core/ui` — shadcn/ui components, mostly generated and lightly themed, not hand-built), **shared composites** (`shared/components` — SENTINEL-X-specific but domain-agnostic: RiskRing, BracketFrame, SeverityBadge, StatusDot, DataTable, the chart wrapper family — built once on top of primitives, per UI Bible §37-39 spec), **feature components** (domain-aware, compose shared composites, live in their feature folder). Data-fetching is colocated at the route/page level of a feature via hooks (`useIncident(id)`); components below that level receive data as props and stay presentational — not a rigid container/presentational split everywhere, but a clear default that keeps most components trivially testable without mocking the network.

## 13. Design System (engineering integration)
UI/UX Bible owns the tokens (§32-36 there); this section is how they become code artifacts, not a restatement of the values. Design tokens (CSS custom properties) are defined once and consumed two ways: directly as CSS variables (for the SVG bracket-frame overlays and any Three.js material colors, which can't consume Tailwind classes), and via a Tailwind theme `extend` block that references the same variables — so a token never has two sources of truth. shadcn/ui components are added via its CLI into `core/ui` and customized by editing the generated file directly (shadcn's intended model — not a wrapped/re-exported abstraction on top of it, which would fight the tool).

## 14. Theme Engine
Dark is the default and primary theme (UI Bible §32); light exists as a Profile setting (UI Bible §22). **Implementation: a `data-theme` attribute on `<html>` swapping which CSS custom-property set is active — not a React context that re-renders the tree on toggle.** Reasoning: theme switching is rare (once per session, typically never), so paying a full-tree re-render cost for it is unjustified; a class/attribute swap is instant and CSS-native, consistent with shadcn/ui's own convention. `prefers-reduced-motion` (UI Bible §30/§44) is read the same way — a CSS media query, not JS state — so motion-disabling never depends on JS having hydrated yet.

## 15. Dashboard Engineering
Each widget (UI Bible §48) is a self-contained component registered in a `widgetRegistry` (id → component + default size), rendered by a generic grid host — adding a widget means adding one registry entry, not touching the dashboard page itself. Drag-reorder: **dnd-kit**, recommended over `react-beautiful-dnd` because the latter is unmaintained (archived) and dnd-kit has first-class keyboard support out of the box, which the UI Bible's accessibility requirement (§30 — every drag interaction needs a keyboard equivalent) needs anyway rather than bolting on separately. Layout persistence needs one small **additive** API surface not enumerated in the API & WebSocket Spec's endpoint catalog — flagged here rather than silently assumed: a `GET/PATCH /dashboard/layout` resource (per-user, JSONB body, exactly analogous to the DDD's `dashboard_layouts` concept). Low-risk, small, and consistent with the spec's own reserved-extension pattern (API Spec §14) — not a redesign.

## 16. Digital Twin Architecture
The Twin feature's core discipline: **the 3D scene and the "View as table" fallback (UI Bible §10/§30, mandatory, not optional) consume the exact same data hook** (`useTwinHierarchy(roomId)`), never two separate fetches. This is what makes the accessibility fallback trustworthy rather than a second, driftable implementation. The scene itself is a thin rendering layer over that hook's data; it holds no independent source of truth. Cross-pillar linking (an incident's "locate in Twin" action, UI Bible §13/§15) goes through `investigationContextStore` (§9), which both `detection/` and `twin/` read — neither feature imports the other.

## 17. Three.js Scene Management
R3F scene graph mirrors the domain hierarchy exactly (`<Building><Floor><Room><TwinObject/></Room></Floor></Building>`, per UI Bible §45/SDD §32) — this isn't just tidy, it's what makes "update exactly one object's status" (§19) a targeted lookup instead of a scene traversal. Engineering specifics:
- **Loading:** `<Suspense>` boundaries per floor, so switching floors shows that floor's own skeleton (UI Bible §28) rather than blocking the whole canvas.
- **Instancing:** repeated device types (workstations, APs) rendered via drei's `<Instances>`/`<Instance>`, not individual meshes — SDD §32's instancing requirement, made concrete.
- **LOD:** distance-based swap between a low-poly block (unfocused floors) and the detailed model (focused floor) — a dedicated `useLOD`-style hook, not ad-hoc distance checks scattered through components.
- **Camera:** one dedicated camera-rig component owns all camera moves (fly-to, orbit constraints per UI Bible §45); feature code requests a camera target through it, never calls `useThree().camera` directly from an arbitrary component — otherwise camera control logic ends up duplicated and fighting itself.
- **Disposal:** R3F auto-disposes geometries/materials/textures created *declaratively* in JSX on unmount. Anything created imperatively (a texture loaded outside the render tree, a raw `THREE.*` object built in a `useEffect`) needs an explicit `dispose()` in that effect's cleanup — the most common real-world R3F memory leak, worth a named rule in code review (§43), not just tribal knowledge.
- **Render-loop suspension:** the scene's `invalidateFrameloop`/on-demand rendering is used instead of a continuous render loop, and is explicitly paused when the Twin tab is backgrounded or the panel isn't visible (UI Bible §10 performance note) — a continuous 60fps loop on an inactive tab is pure wasted battery/CPU.

## 18. Asset Rendering Pipeline
A `device_type → representation` registry maps each device/object type to either a default primitive (box/cylinder-based, per SDD §32's r128 constraint — no `CapsuleGeometry`) or a GLTF override path. A single shared `statusToColor()` utility (referencing UI Bible §33's severity palette values verbatim) drives both 3D material color and every 2D severity badge/chart — one source of truth for "what color is 'critical'," not a constant redefined in the Twin feature and again in the charting layer.

## 19. Real-Time Data Flow
The one non-obvious performance decision in this document, stated plainly: **not every WebSocket message should go through TanStack Query.**
```mermaid
flowchart LR
    WS[WS message arrives] --> TYPE{envelope.type}
    TYPE -- "alert.*, incident.*,<br/>notification.*, scan.*" --> QC[queryClient.setQueryData /<br/>invalidateQueries]
    QC --> RR[Normal React re-render<br/>— correct default]
    TYPE -- "twin.object.status<br/>(potentially high-frequency)" --> ZS[Zustand transient<br/>subscribe/setState]
    ZS --> R3F[Consumed via useFrame /<br/>non-reactive subscribe in the scene]
    R3F --> MESH[Direct mesh material/property mutation<br/>— no component re-render]
```
Alert/incident/notification/scan events are human-relevant, relatively infrequent, and their consumers (lists, detail panels) *should* re-render — routing them through Query is correct and simplest. Twin telemetry can in principle arrive frequently per object; routing every tick through Query's cache-then-re-render pipeline would mean React reconciling a tree of 3D objects on every sensor tick, which is the kind of thing that quietly tanks frame rate months into a project. Instead, the Twin runtime store is subscribed to imperatively inside the R3F scene (Zustand's `subscribe`, not the reactive `useStore` hook), so a status update mutates a mesh's material directly without React re-rendering anything. This distinction — Query for "a human needs to see this changed," a transient store for "a mesh needs to update" — is the single most important pattern to get right in this codebase, and is called out explicitly rather than left to be independently rediscovered per feature.

## 20. Charts & Visualization Strategy
D3.js remains the foundation (SDD/UI Bible's existing choice, not revisited) for the two genuinely bespoke visualizations — the force-directed Network Graph (UI Bible §47) and the MITRE/risk heatmaps (UI Bible §46) — where D3's low-level control is actually needed. Standard charts (line/bar/sparkline used across Dashboard, Device Details, Reports) are built as a small internal `shared/charts` wrapper family over D3 primitives, so every chart in the product shares axes, tooltip style, and the severity palette (UI Bible §42) automatically, instead of every feature hand-rolling its own D3 chart with subtly different defaults.

## 21. Form Architecture
**React Hook Form + Zod**, schema-first: a Zod schema is the single source of truth for both the TypeScript type and runtime validation (no separate hand-maintained type and validator that can drift). Validation mode is `onBlur` (not on every keystroke), matching UI Bible §41 exactly. Server-side validation errors (RFC 7807 `fieldErrors`, via the normalized `ApiError` shape from §10) are mapped onto the form via RHF's `setError`, so a 422 from the API lands on the same field-level error UI as a client-side validation failure — one error-rendering code path, not two.

## 22. Error Handling
Nested error boundaries: one root boundary (last resort, full-page fallback) plus one per dashboard widget and per major workspace panel (UI Bible §48's "one widget failing never breaks the rest of the dashboard," made concrete). TanStack Query's own error state renders inline per-query (a failed panel shows its own retry affordance, per UI Bible §29's "retry button, never a raw stack trace"); the `ApiError` shape from §10 maps to user-facing copy via a lookup keyed on the RFC 7807 `type` suffix (API Spec §10's catalog), so `not-found` vs `permission-denied` vs `rate-limited` each get an appropriate, specific message rather than one generic "something went wrong."

## 23. Loading States
Route-level: `Suspense` + skeletons matching real layout shape (UI Bible §28), not spinners, for anything expected to take >300ms. Query's `isLoading` (no data yet) vs `isFetching` (revalidating with data already shown) are treated differently in the UI — the former shows a skeleton, the latter shows existing content with a subtle in-place indicator, never a jarring skeleton-over-real-data flash. AI responses (§7.9 of the API spec) stream via `ai.message.delta` WS messages appended progressively to the message content, not held until `ai.message.complete`.

## 24. Notifications
Toasts are ephemeral Zustand state (`notificationStore`, §9) — pushed by any feature, rendered by one global toast host in `app/`. The durable drawer (UI Bible §25) is Query-owned (`GET /notifications`), with `notification.created` WS messages prepended via `setQueryData` rather than a full refetch — keeps the drawer feeling instant without re-requesting the whole list on every new item.

## 25. Search System
Global search input debounces (≈300ms) before calling `GET /search`; each keystroke's in-flight request is cancelled via `AbortController` when a newer one starts, so slow responses to stale queries can't race ahead of fresh ones and flash outdated results. The Command Palette (§26) is a thin UI shell over the same search hook plus a static action registry (navigate here, create that) — one search backend, two entry points, not two implementations.

## 26. Accessibility
Engineering mechanisms behind the UI Bible's §30 requirements: automated `axe-core` checks run in CI against key routes (via Playwright's accessibility testing integration, §36); focus is explicitly moved to the first heading/error on route change and on form-submit failure; modals/drawers/dropdowns get their focus-trap and `Escape`-to-close behavior essentially for free from Radix UI primitives (a direct, concrete payoff of the shadcn/Radix choice, worth noting explicitly rather than assuming it "just happens"); the Twin's mandatory table-equivalent (§16) is what makes the 3D canvas's AA exemption (UI Bible's one documented exemption) actually acceptable rather than a gap.

## 27. Internationalization
Not a stated V1 requirement (UI/UX Bible and SDD both scope English-only). Rather than skipping it or over-building a full i18n framework for an unstated need, the low-cost middle path: all user-facing strings are externalized through a single `t()`-style lookup from day one, populated only with `en-US` initially. This costs almost nothing during initial build and avoids a much more expensive retrofit (hunting down hardcoded strings across 50+ components) if localization becomes a real requirement later — an explicitly scoped, justified addition, not scope creep.

## 28. Performance Optimization
Synthesizes §17-19 plus: `React.memo`/`useMemo`/`useCallback` are applied where profiling shows a re-render cost, not reflexively on every component (premature memoization has its own cost and readability tax); large tables (Asset Inventory, Audit Log, Events) use TanStack Virtual rather than rendering every row, matching UI Bible §40's stated virtualization requirement; the Twin/Network Graph performance disciplines from §17/§19 are the two highest-leverage areas in the whole app and get disproportionate engineering attention relative to, say, a settings form.

## 29. Lazy Loading Strategy
Every top-level feature route is `React.lazy` + `Suspense` (§6). Within the Twin, GLTF models load per-floor on focus (`useLoader` + `Suspense`, not all buildings' geometry upfront) — directly implements SDD §32's LOD intent at the loading-strategy level, not just the rendering level.

## 30. Bundle Splitting
Vite manual chunks: a `vendor` chunk (React, Router, Query, Zustand — stable, cache-friendly across deploys), and a **separate `three` chunk** (Three.js + R3F + drei — large, and only ever needed once a user navigates to a Twin route). Because feature routes are already lazy (§29), this chunk naturally only downloads for users who visit the Twin, not on initial app load — SOC-only users on a slow connection never pay for a 3D engine they didn't ask for. Bundle size is tracked in CI (a size-budget check that fails the build on a significant regression), not just eyeballed occasionally.

## 31. Caching Strategy
TanStack Query `staleTime` is set per resource by actual volatility, not one global default: reference data (CVEs, MITRE techniques) — long `staleTime` (rarely changes); alert/incident/twin data — short `staleTime`, since the WebSocket layer (§11/§19) is the real freshness mechanism and Query mainly serves the initial load plus optimistic-update bookkeeping, not polling. `GET` responses that carry an `ETag` (incidents, IOCs — API Spec §12) support conditional revalidation, complementing the `If-Match` used on the write side.

## 32. Offline Support
Not a stated requirement, and deliberately not built as full offline-first (service worker + IndexedDB sync) — SENTINEL-X's core value is *live* monitoring, which is meaningless without connectivity, so that investment wouldn't pay for itself. The proportionate response: detect `navigator.onLine`/WS-disconnect state and show the persistent, non-blocking reconnect banner already specified in UI Bible §29 — nothing more elaborate.

## 33. Security Considerations
- **XSS:** React's default escaping covers most surfaces; `dangerouslySetInnerHTML` is disallowed by lint rule everywhere except one audited markdown-rendering component. This matters especially for **AI Analyst output** (§7.9 of the API spec) — LLM-generated text is rendered through a sanitized markdown renderer, never raw HTML, since it's untrusted content by construction regardless of how much the backend trusts its own model.
- **CSP:** a strict Content-Security-Policy header (coordinated with the NGINX config, SDD infra) restricts script/style/connect-src to known origins.
- **No secrets in the bundle** — enforced by convention in §34 and spot-checked in code review (§43).
- **Dependency hygiene:** `npm audit`/Dependabot in CI (ties to SDD §41 CI/CD).
- **Token handling** restated from §7: memory-only access token, httpOnly refresh cookie — the frontend's biggest realistic attack surface (XSS-driven token theft) is designed out at the storage layer, not just mitigated.

## 34. Environment Variables
Vite's `VITE_` prefix convention — **anything with that prefix is public and ships in the client bundle**, so it is never used for secrets (only the backend ever holds real secrets). Expected variables: `VITE_API_BASE_URL`, `VITE_WS_BASE_URL`, `VITE_ENVIRONMENT` (dev/staging/prod, tags error reports), `VITE_ERROR_TRACKER_DSN` (public-safe by design for most providers), feature-flag toggles as needed.

## 35. Build Configuration
Vite, with per-environment mode files (`.env.development`/`.env.staging`/`.env.production`). Source maps: generated in all environments, but only *uploaded* to the error tracker in staging/production, not served publicly alongside the production bundle — full stack traces for the team, not for anyone reading the deployed JS. The frontend's Docker image is a multi-stage build (Node build stage → static output served by NGINX), consistent with SDD's existing Docker/NGINX infrastructure — not a new deployment concept.

## 36. Testing Strategy
Pyramid, applied concretely: **Vitest + React Testing Library** for components/hooks (query by role/label, not test-ids-for-everything, so tests break when behavior breaks, not when a class name changes); **MSW (Mock Service Worker)** intercepts network calls in tests, so components are tested against realistic API responses without a real backend — this also gives a natural place to assert against the API spec's actual response shapes; **Playwright** for E2E golden paths (login → triage an alert → open the Twin, matching SDD §42's chosen critical paths). **Three.js/R3F is explicitly not unit-tested at the rendering level** — that's a low-value, high-maintenance target. Instead: the data/logic hooks feeding the scene (`useTwinHierarchy`, LOD/instancing decisions) get normal unit tests, and the Twin's actual 3D behavior is covered only at the E2E layer (Playwright asserting the canvas mounts, an object click opens the correct detail panel) — honest about where 3D testing investment does and doesn't pay off.

## 37. Storybook Integration
Scoped deliberately to the `shared/components` design-system layer (§13) — Risk Ring, Bracket Frame, Severity Badge, DataTable, chart wrappers — where component-driven development and living documentation genuinely pay off. **Not** used for full feature pages, which need real auth/data/routing context that fights Storybook's isolation model more than it helps. This is a recommended addition (not present in the original stack list) with a clearly bounded scope, not a blanket "add Storybook."

## 38. Logging Strategy (Frontend)
Client-side errors and key user-flow events report to a frontend error tracker (recommended addition — Sentry or equivalent; not specified in prior documents, flagged here as a gap-fill, not a redesign). A client-generated correlation ID is attached to every API request (a small, recommended addition to the API layer, §10) and included in error reports, so a frontend error can be matched to the corresponding backend request/audit-log entry. **No incident/asset/PII content goes into client-side logs or error-tracker breadcrumbs** — for a security product, leaking a customer's own incident data into a third-party error-tracking SaaS would be a genuine problem, so error reports capture stack traces and non-sensitive context only.

## 39. Coding Standards
TypeScript `strict: true` (SDD §26, reaffirmed). ESLint: `typescript-eslint` recommended + `react-hooks` + `jsx-a11y` + the custom feature-boundary rule (§2). Prettier for formatting (no debate, no manual formatting review comments). **Named exports only, no default exports** for components/hooks — better auto-import behavior and refactor-safety across a large codebase; a small, opinionated, explicitly-justified convention rather than an unstated preference.

## 40. Naming Conventions
Components: `PascalCase`, file name matches component name. Hooks: `useCamelCase`. Zustand stores: `useXStore`. Query key factories: colocated per feature as `xKeys` (e.g., `incidentKeys.detail(id)`). Folders: `kebab-case`. Test files: colocated as `ComponentName.test.tsx`, not a parallel mirrored `__tests__` tree (colocation keeps a moved/renamed component's test moving with it).

## 41. Git Workflow
Follows the project-wide convention already set (SDD §44/45 — trunk-based, short-lived feature branches, squash-merge) applied to the frontend package/repository; not re-derived here.

## 42. Pull Request Standards
Every UI-affecting PR includes a screenshot or short recording (the review cost of describing a visual change in words is worse than just showing it); an explicit accessibility self-check line (keyboard nav / screen-reader label present for anything new); a bundle-size delta call-out if the change touches a lazy-loaded chunk boundary (§30).

## 43. Code Review Checklist
- Type-safe end to end (no `any` smuggled in)
- No cross-feature import (§2) — CI lint catches most of this, but reviewers still check intent
- Loading, empty, and error states all present for new data-fetching (not just the happy path)
- Any imperatively-created Three.js resource has a matching `dispose()` (§17 — the most common R3F leak)
- WS subscriptions unsubscribe on unmount (via `useWSTopic`, §11 — never a raw manual subscribe)
- No secrets, no `dangerouslySetInnerHTML` outside the one audited component (§33)
- New logic has a test; new component has, at minimum, a render-and-role-query test

## 44. Folder Tree
```
src/
  app/
    providers/          # QueryClientProvider, ThemeProvider, AuthProvider
    router.tsx
    shell/               # persistent sidebar + topbar layout
  core/
    api-client/          # Axios instance + interceptors
    ws-client/           # WS singleton, useWSTopic hook
    auth/                 # authStore, RequireAuth, RequirePermission
    ui/                   # shadcn/ui primitives (generated + lightly themed)
    stores/               # uiStore, notificationStore, twinRuntimeStore, investigationContextStore
  shared/
    components/           # RiskRing, BracketFrame, SeverityBadge, DataTable, EmptyState...
    charts/                # D3-based chart wrapper family
    hooks/                 # useDebouncedValue, usePagination, etc.
  features/
    auth/
    dashboard/
    twin/
      components/
      hooks/               # useTwinHierarchy, useTwinTelemetry
      scene/                # R3F scene graph, camera rig, LOD/instancing
      api/
    assets/
    detection/             # events, alerts, incidents
    threat-intel/
    vulnerabilities/
    mitre/
    hunting/
    ai-analyst/
    reports/
    notifications/
    admin/                 # users, roles, permissions, settings
    audit/
  test/
    mocks/                 # MSW handlers, one per feature's api/
```

## 45. Recommended NPM Packages
Beyond the headline stack given: **dnd-kit** (drag-reorder, §15 — maintained, accessible), **msw** (API mocking, §36), **@sentry/react** or equivalent (error tracking, §38), **@tanstack/react-virtual** (large tables, §28), **date-fns** (date handling — small, tree-shakeable; not `moment`, which is in maintenance-only mode), **class-variance-authority** (`cva`, the standard shadcn/ui companion for typed style variants), **react-error-boundary** (§22).

## 46. Future Frontend Expansion
Mirrors the SDD/API-spec roadmap (no new decisions): ESP32 telemetry extends the existing `twin.object.status`/telemetry handler (§19), no new pattern needed. Ollama-local model support adds a model-source badge to the AI Analyst panel (UI Bible §50), purely additive. Multi-tenant support activates the org-switcher slot already reserved in the top bar (UI Bible §8). SOAR playbooks extend the Investigation Workspace's action set (UI Bible §50) with a new button, not a new architecture.

## 47. Implementation Guidelines
Suggested build order (mirrors SDD §50's milestone sequencing from the frontend's vantage point): **shell first** (auth, routing, layout, design-system primitives) → **SOC CRUD surfaces** (Assets, Events/Alerts/Incidents, using Query/API layer patterns that every later feature reuses) → **real-time layer** (WS client, §11/§19 — once there's data worth pushing) → **AI Analyst** (depends on the conversation endpoints and streaming pattern being stable) → **Digital Twin last** (highest complexity and risk per SDD's own sequencing — building it on top of already-proven data/auth/WS patterns rather than in parallel with them).

## 48. Risks and Trade-offs
| Risk | Mitigation |
|---|---|
| R3F performance on low-end/integrated-GPU hardware | LOD + instancing (§17) is non-negotiable, not a nice-to-have; the table-view fallback (§16) doubles as a low-power escape hatch |
| Stale Query cache after a long WS disconnect | On reconnect after a threshold gap, force a full refetch of currently-mounted queries rather than trusting incremental catch-up |
| Three.js bundle weight | Isolated chunk + lazy route (§30) so it's a Twin-users-only cost |
| Feature-boundary rule (§2) slowing early development | Accepted deliberately — the alternative (organic cross-feature coupling) is far more expensive to unwind later than to prevent now |

## 49. Best Practices
- Don't fetch data in a `useEffect` — that's what Query is for.
- Server state never lives in Zustand; UI state never lives in Query.
- Every imperative Three.js resource gets a disposal path.
- Colocate tests with the code they test.
- A component that needs the network to render its default state needs a loading *and* an error state — both, not just one.
- If a WS message type doesn't clearly need to bypass Query (§19), it shouldn't — that pattern is an exception, not a default.

## 50. Final Engineering Recommendations
If nothing else from this document is internalized: (1) respect the feature-boundary rule from day one — it's cheap now and expensive to retrofit; (2) keep Query and Zustand's responsibilities from blurring; (3) treat §19's Query-vs-transient-store split as load-bearing, not optional polish; (4) build the Twin last, on top of proven patterns, not in parallel with them; (5) frontend authorization is UX, the API is the boundary — never let that assumption drift.

---
*End of Frontend Engineering Blueprint — SENTINEL-X v1.0*

---
**Open item carried over from the previous document:** the Database Design Document still has two unpatched inconsistencies with the authoritative SDD (alert↔incident cardinality, AI conversation shape — both detailed in the API & WebSocket Spec's §0). Nothing in this frontend blueprint depended on resolving them, but they're still outstanding if a backend implementation phase is next.
