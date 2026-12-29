# SENTINEL-X — UI/UX Design Bible
Version 1.0 · Companion to SENTINEL-X_SDD.md (architecture is source of truth; this document does not alter it)

> Note on scope: Section 6 (NFRs) of the SDD sets WCAG 2.1 AA for SOC views and exempts the Twin's 3D canvas from strict AA. This document upholds that split — every SOC screen is fully AA; the Twin gets an accessible non-3D fallback instead (see §10, §30).

---

## 1. Design Philosophy
**"Command clarity, not spectacle."** SENTINEL-X looks like it belongs in a real SOC at 3am during an incident — legible under stress, calm at rest, and impressive without being decorative. Every visual flourish must answer "does this help triage a threat faster?" If not, cut it.

**Design signature (the one bold move, used consistently, everywhere else quiet):** a **bracketed HUD frame** — thin corner brackets (⌐ ¬ L ⌐, not full borders) mark every primary panel and the currently-focused Twin object, echoing tactical C2/targeting-reticle conventions from the security domain itself (not a generic gradient-card look). Paired with a single **risk ring** component (a circular arc gauge) as the one recurring data-shape for any health/risk/severity score across Dashboard, Asset, Device, and Twin. These two motifs are the signature; nothing else in the system competes for attention with them.

## 2. UX Principles
1. **Triage speed over completeness** — surface the 20% of data that drives the next decision; details are one click away, not inline by default.
2. **Spatial + tabular parity** — anything visible in the Twin must also exist as a filterable table row. The 3D view is a lens, never the only path.
3. **Trust through transparency** — AI output is always labeled, always shows its source data alongside it, never auto-executes.
4. **Progressive disclosure** — dense data (raw logs, packet payloads) is collapsed by default, expandable on demand.
5. **No dead ends** — every empty/error/loading state offers a next action.
6. **Consistent vocabulary** — a control's label never changes across the flow it's part of (button "Acknowledge" → toast "Acknowledged").

## 3. Information Architecture
```
SENTINEL-X
├─ Dashboard
├─ Digital Twin (Buildings > Floors > Rooms > Objects)
├─ Network Visualization
├─ Security Events / Incident Timeline
├─ Investigation Workspace
├─ Asset Inventory (+ Device Details)
├─ Vulnerability Management
├─ Threat Intelligence (IOCs, CVEs)
├─ Threat Hunting (NL search)
├─ AI Analyst
├─ Reports
├─ Admin
│   ├─ User Management / RBAC
│   ├─ Audit Logs
│   └─ Settings
└─ Profile
```
Top-level nav = the 10 primary modules; Admin is role-gated and visually separated (bottom of sidebar) to signal "different trust tier."

## 4. User Flows (key paths)
**Alert → Resolution:**
Dashboard alert card → click → Investigation Workspace (event detail + AI explain) → pivot to Asset → pivot to Twin location → correlate related events → promote to Incident → assign owner → timeline updates → resolve → audit log entry.

**Twin Exploration:**
Twin nav → Building select → Floor select (2D minimap or 3D fly-in) → Room click → object list panel → object click → Device Details panel slides in → "View in Asset Inventory" deep link.

**Threat Hunting:**
Command Palette (⌘K) or Hunting page → NL query input → AI-assisted query builder suggests structured filter → results table → save query → pin to Dashboard.

**New Analyst Onboarding (Demo Mode):** Login → role = Student → guided tour overlay (5 steps) → sandboxed synthetic dataset badge always visible in top nav.

## 5. Complete Screen Hierarchy
Login → MFA (if enabled) → Dashboard (home) → {Digital Twin, Network Viz, Events/Incidents, Investigation, Assets→Device Detail, Vulnerabilities, Threat Intel, Hunting, AI Analyst, Reports, Admin→{Users, Audit, Settings}, Profile}. Modals/overlays: Command Palette, Notifications Drawer, Context Menus, Confirmation Dialogs.

## 6. Navigation System
Persistent **left sidebar** (module nav, collapsible to icon-rail) + **top bar** (search/command, notifications, org/context switcher, profile) + **contextual sub-nav** inside each module (tabs or secondary sidebar, e.g., Asset Inventory's filter rail). Breadcrumbs appear only in deep hierarchies (Twin: Building/Floor/Room; Investigation: Incident/Event).

## 7. Sidebar Design
- Width: 240px expanded / 64px collapsed (icon-only, tooltip on hover).
- Sections: Primary modules (grouped: Monitor / Investigate / Manage / Admin) separated by 1px hairline dividers, not boxes.
- Active state: left 2px accent bar (`--accent-primary`) + icon fill change, not a full background pill (keeps rail visually quiet).
- Persistent bottom: connection/health indicator dot (green/amber/red) for backend WS status, then Admin, then collapse toggle.
- Keyboard: fully tab-navigable, `[` toggles collapse.

## 8. Top Navigation
Left: logo + current module breadcrumb. Center: global search bar (opens Command Palette on focus). Right: notification bell (badge count), org/environment switcher (Prod/Demo — Demo always shows a persistent amber "Sandbox" chip), user avatar menu. Height: 56px, sticky, subtle 1px bottom hairline (no drop shadow — flat elevation model, see §32).

## 9. Dashboard Layout
**Purpose:** single-glance org risk posture + jump-off point to everything else.
**Layout (12-col grid, desktop):**
```
┌───────────────────────────────────────────────────────────┐
│ Org Risk Ring (lg) │ Active Incidents │ Alerts/24h │ Twin  │
│                     │      KPI          │   KPI     │ mini │
├───────────────────────────────────────────────────────────┤
│ Live Alert Feed (streaming, virtualized)   │ Top Risk      │
│                                             │ Assets list   │
├───────────────────────────────────────────────────────────┤
│ MITRE Coverage Heatmap        │ Incident Timeline (sparkline)│
└───────────────────────────────────────────────────────────┘
```
**Components:** Risk Ring (org-level), KPI cards, Live Alert Feed (WS-driven, virtualized list), Twin mini-map (static top-down, click → full Twin), MITRE heatmap widget, incident sparkline.
**Interactions:** click any widget → deep-links to its full module; alert card click → Investigation Workspace; widgets are draggable/re-orderable (persisted per-user).
**States:** loading (skeleton cards), no-data (fresh install → guided "connect your first data source" empty state), degraded (WS disconnected → banner + cached-data timestamp).
**Accessibility:** widgets are landmarked (`role="region"` + `aria-label`), live feed uses `aria-live="polite"` throttled to avoid screen-reader flooding, drag-reorder has keyboard equivalent (context menu "Move up/down").
**Performance:** widgets fetch independently (no single blocking waterfall); alert feed virtualized; risk ring recalculation debounced against WS bursts.

## 10. Digital Twin Workspace
**Purpose:** spatial navigation of the physical estate as a security context lens.
**Layout:**
```
┌───────────────────────────────────────────┬───────────────┐
│  Breadcrumb: Building > Floor > Room       │  Object Panel │
│ ┌─────────────────────────────────────┐   │  (slides in   │
│ │                                       │   │  on select)   │
│ │        3D Scene (R3F canvas)          │   │  - Status     │
│ │   [bracket-framed focused object]     │   │  - Risk Ring  │
│ │                                       │   │  - Telemetry  │
│ └─────────────────────────────────────┘   │  - Actions     │
│  Floor switcher tabs │ 2D fallback toggle  │               │
└───────────────────────────────────────────┴───────────────┘
```
**Components:** 3D scene, floor-plan tab strip, room list (2D fallback table — same data as 3D), object detail slide-over, risk overlay toggle (heat-tint rooms by aggregate risk), search-within-twin.
**Interactions:** click room → camera fly-to + auto-open room object list; click object → bracket-frame highlight + detail panel; drag to orbit, scroll to zoom, double-click to reset camera; "View as table" toggle switches entire workspace to a flat, fully-accessible data table of the same room/object hierarchy.
**States:** loading (progressive: geometry first, telemetry streams in after), empty room (no objects registered — CTA "Add asset to this room"), telemetry-stale (object shown greyed with "last seen" timestamp instead of live dot).
**Accessibility:** 3D canvas itself is exempt from AA (per SDD §6) but is never the *only* way to reach the data — the "View as table" toggle is a fully keyboard/screen-reader operable equivalent showing identical hierarchy and risk data; canvas has an `aria-label` summarizing "3D twin, N rooms, table view available."
**Performance:** LOD (distant floors = low-poly blocks per SDD §32), instancing for repeated device types, telemetry via WS not polling, canvas suspends render loop when tab is backgrounded.

## 11. Network Visualization Workspace
**Purpose:** understand device connectivity and traffic anomalies.
**Layout:** full-canvas force-directed graph (D3) + left filter rail (by asset type, risk, subnet) + bottom timeline scrubber for historical replay.
**Components:** node = device (sized by risk, color by status), edge = connection (animated dash for active/anomalous flow), minimap corner overview, node detail popover on hover, click → Device Details panel.
**Interactions:** pan/zoom, click node to focus + dim unrelated edges, scrub timeline to replay traffic patterns, filter rail multi-select.
**States:** loading (graph builds progressively, nodes fade in), too-large-to-render (>N nodes → auto-cluster into subnet groups with expand-on-click), no-anomalies (calm state, explicitly reassuring, not just blank).
**Accessibility:** graph is supplemented by a sortable/filterable data table view (same toggle pattern as Twin); keyboard focus moves node-to-node via tab, arrow keys pan.
**Performance:** WebGL-backed D3 rendering for >500 nodes, edge-bundling to reduce visual/render clutter, replay scrubber pre-fetches windowed data rather than full history.

## 12. AI Analyst Interface
**Purpose:** conversational + structured AI assistance, always source-grounded.
**Layout:** right-docked panel (persistent, collapsible) available from any screen + a dedicated full-page "AI Analyst" mode for deep sessions. Chat-style thread; each AI message carries a "Sources" expandable footer linking the underlying events/assets it used.
**Components:** message thread, prompt input with suggested actions ("Summarize this incident," "Explain this alert," "Generate exec report"), source citation chips, "Insert into report" action, confidence/uncertainty label on each response.
**Interactions:** contextual invoke (right-click an alert → "Ask AI to explain") pre-fills the prompt with that object's context; regenerate/thumbs-down feedback captured for tuning.
**States:** thinking (streaming token animation, capped/subtle), low-confidence (visually distinct amber note: "Limited data — verify manually"), error (model/queue failure → explicit retry, never silently falls back to a guess).
**Accessibility:** streaming text respects screen readers via `aria-live="polite"` on completed chunks (not per-token), full keyboard operability, source chips are real focusable links not decorative.
**Performance:** responses stream (perceived latency), heavy report-generation runs async via Celery with a progress toast rather than blocking the panel (per SDD §14/§23).

## 13. Investigation Workspace
**Purpose:** the "detective's desk" — correlate event → asset → twin → incident in one view.
**Layout:** 3-pane — left: event/incident list & filters; center: selected item detail + AI explain; right: context rail (related asset card, twin mini-location, MITRE tags, related events timeline strip).
**Components:** correlated-event graph mini-view, evidence timeline, "promote to incident" action, assignment/status controls, comment thread.
**Interactions:** click related event in right rail → re-centers workspace on it (breadcrumb trail of visited items, back button); bulk-select events → "correlate as one incident."
**States:** empty (no selection → prompt to pick from list), partial-data (asset unmapped to twin → rail shows "not mapped" with CTA), resolved (read-only banner, edit requires reopen).
**Accessibility:** 3-pane layout collapses to single-column stack on narrow viewports with tab order left→center→right preserved; all pivots are real navigable links (browser back works).
**Performance:** center pane loads on selection without full page reload (client-side routing), right rail data lazy-loaded after center content paints.

## 14. Asset Inventory
**Purpose:** authoritative device/system registry.
**Layout:** filter rail (type, criticality, status, twin location) + data table (sortable, column-configurable) + bulk action bar on multi-select.
**Components:** table row (name, type icon, risk ring mini, status dot, location breadcrumb, last-seen), quick-view drawer on row click, "New Asset" modal, CSV import.
**Interactions:** row click → Device Details panel; column sort/resize/reorder persisted per-user; saved filter presets.
**States:** empty (no assets yet → import/connect CTA), filtered-empty (no matches → "clear filters" link), large dataset (server-side pagination + cursor, per SDD §21).
**Accessibility:** table uses semantic `<table>` markup with proper headers/scope, sortable headers announce sort direction, row actions reachable via keyboard menu (not hover-only).
**Performance:** virtualized rows, server-side filter/sort/pagination (no client-side full-dataset loads).

## 15. Device Details Panel
**Purpose:** single-device deep dive, reused as a slide-over from Twin/Network/Assets.
**Layout:** header (name, type, status, risk ring) → tabs: Overview | Telemetry | Vulnerabilities | Events | Location.
**Components:** telemetry sparkline charts, vulnerability list (linked to CVE detail), related-events mini-timeline, "Locate in Twin" button, ownership/criticality edit fields (role-gated).
**Interactions:** tab switch (no reload, client-state), edit fields inline with save/cancel, export device report.
**States:** offline device (greyed telemetry tab, last-seen prominent), no-vulnerabilities (positive empty state, not just blank), permission-denied edit (fields shown read-only with tooltip explaining role requirement).
**Accessibility:** tabs use proper `role="tablist"`/`tab`/`tabpanel` pattern with arrow-key navigation.
**Performance:** tabs lazy-load their data on first activation, not all upfront.

## 16. Vulnerability Dashboard
**Purpose:** prioritize remediation by exploitability + asset criticality.
**Layout:** top KPI strip (critical/high/med/low counts) + main table (CVE, affected assets, CVSS, status) + right-side CVE detail drawer.
**Components:** severity-colored badges, remediation status kanban toggle (List / Board view), bulk "assign remediation owner."
**Interactions:** click CVE → detail drawer with description + affected asset list + links to Threat Intel; board view supports drag between status columns (with keyboard alternative: status dropdown per card).
**States:** all-clear (calm positive state), stale-scan-data (banner: "Scan data is 34 days old").
**Accessibility:** board-view drag has a select+move keyboard flow; severity conveyed by color + text label + icon (never color alone).
**Performance:** table view is the default for large datasets (board view caps to a filtered subset to avoid rendering thousands of cards).

## 17. Threat Intelligence
**Purpose:** IOC/CVE reference and correlation surface.
**Layout:** tabbed: IOCs | CVEs | Feeds. IOC tab = searchable table (hash/IP/domain, type, source, first/last seen, matched-assets count).
**Components:** IOC detail drawer showing matched internal events, feed source health indicator, manual IOC add form.
**Interactions:** IOC row → "Hunt for this indicator" deep-links to Threat Hunting pre-filled.
**States:** feed-down (source health red + last-sync timestamp), no-matches (reassuring empty state, not alarming).
**Accessibility:** standard table pattern (as §14).
**Performance:** feed ingestion is async (Celery); UI shows sync status, never blocks on live feed fetch.

## 18. Incident Timeline
**Purpose:** chronological reconstruction of an incident's attack progression.
**Layout:** vertical timeline (time axis left, event cards right), MITRE technique tag per event, zoom/scrub control at top.
**Components:** event card (source, description, AI-tag, linked asset chip), phase markers (Initial Access → ... → Impact, per MITRE tactic categories present), export-to-report action.
**Interactions:** click event → Investigation Workspace centered on it; drag zoom to compress/expand time range; filter by tactic.
**States:** sparse-data (few events, timeline shows explicit gaps rather than implying continuity), in-progress incident (live-updating with a subtle "new event" indicator, not disruptive auto-scroll).
**Accessibility:** timeline is also available as a plain ordered list (`<ol>`) under the hood so screen readers get correct sequential semantics, not just absolutely-positioned divs.
**Performance:** virtualized for long incidents, phase markers computed server-side not client-recomputed per scroll.

## 19. Reports
**Purpose:** executive-ready output (AI-assisted generation per SDD §14).
**Layout:** report list (templates: Executive Summary, Incident Postmortem, Vulnerability Posture) + builder view (drag-in widgets/sections, AI "draft this section" per block) + PDF/preview pane.
**Components:** section blocks (text, chart, table), AI draft button per block, version history, share/export controls.
**Interactions:** async generation shows progress toast (per §12), edit AI-drafted text inline before export.
**States:** generating (progress, cancelable), draft-vs-final labeling always visible.
**Accessibility:** builder drag-reorder has keyboard equivalent (move up/down buttons); exported PDF retains heading structure for accessible PDFs.
**Performance:** heavy report jobs are async/Celery-backed, never block the UI thread; preview renders incrementally per section.

## 20. User Management
**Purpose:** admin control of accounts, roles, permissions (per SDD §19-20).
**Layout:** user table (name, role, last login, status) + role editor (permission matrix checkboxes grouped by module) + invite flow.
**Components:** permission matrix (rows=permissions, columns=roles), audit trail link per user, deactivate/reactivate action.
**States:** self-edit-restricted (can't remove own admin role — explicit disabled state with tooltip explaining why), pending-invite (distinct badge).
**Accessibility:** permission matrix is a real `<table>` with checkbox inputs, not a canvas/grid hack — fully keyboard operable.
**Performance:** matrix loads permission definitions once, cached client-side (rarely changes).

## 21. Authentication Screens
**Purpose:** secure, low-friction entry (JWT + optional SSO/MFA per SDD §18).
**Layout:** centered card, minimal chrome, product identity + tagline, SSO button(s) above local email/password (enterprise-first ordering).
**Components:** login form, MFA challenge screen, forgot-password flow, SSO redirect handling, session-expired re-auth modal (preserves in-progress work where possible).
**States:** invalid-credentials (specific but not overly revealing message), account-locked, MFA-required, SSO-error (explicit provider error surfaced, not swallowed).
**Accessibility:** form labels always visible (not placeholder-only), error messages tied to fields via `aria-describedby`, focus moves to first error on submit fail.
**Performance:** SSO redirect flow shows explicit loading state, token refresh happens silently in background without interrupting the user mid-task.

## 22. Profile & Settings
**Purpose:** personal preferences + org-level config (role-gated sections).
**Layout:** tabbed: Profile | Notifications | Appearance | Security (password/MFA) | Org Settings (admin-only, visually separated).
**Components:** notification channel toggles, theme/density selector (see §31), API token management (admin), session list with revoke.
**States:** unsaved-changes guard (confirm-on-navigate), org-settings-locked (non-admin sees read-only with explanation).
**Accessibility:** standard form patterns (§41), tab pattern per §15.
**Performance:** settings save optimistically with rollback-on-error toast, not full-page reload.

## 23. Search Experience
Global search (top bar) is scoped-aware: typing auto-detects intent (IP/hash → IOC search, "CVE-" prefix → CVE lookup, plain text → cross-module fuzzy search across assets/incidents/events). Results grouped by module with counts, keyboard-navigable (↑↓ + Enter).

## 24. Command Palette
`⌘K` / `Ctrl+K` opens a modal palette: navigate anywhere, run actions ("Create incident," "New report"), or launch AI Analyst with a prefilled query. Fuzzy-matched, recency-weighted, fully keyboard-driven, closes on `Esc`.

## 25. Notifications
Bell icon → slide-in drawer, grouped by Today/Earlier, each item = icon + message + relative time + module deep-link. Real-time via WS. Settings control which event types notify (per §22). Toasts (bottom-right, auto-dismiss 6s, pausable on hover, `aria-live="assertive"` only for critical severity) handle in-the-moment alerts; the drawer is the durable log.

## 26. Context Menus
Right-click on table rows, twin objects, and graph nodes surfaces a scoped action menu (view details, locate in twin, ask AI, assign, add tag). Always has a keyboard-accessible equivalent (a visible "⋮" menu button) — right-click is a shortcut, never the only path.

## 27. Empty States
Pattern: icon/illustration (simple line-art, not decorative stock art) + one-sentence explanation of *why* it's empty + one clear primary action. Never just "No data." Tone: direct, plain, an invitation to act (per copy guidelines).

## 28. Loading States
Skeleton screens (matching real layout shape) for initial loads >300ms; inline spinners only for small in-place actions (button submit); streaming/progressive reveal preferred over blocking spinners wherever data arrives incrementally (dashboard widgets, AI responses, Twin telemetry).

## 29. Error States
Every error names what happened and what to do next ("Couldn't load asset data — retry" + retry button), never a raw stack trace or generic "Something went wrong" alone (that's a fallback, not the default). Network/WS disconnects show a persistent, non-blocking banner with reconnect status, not a modal that blocks work.

## 30. Accessibility Guidelines
- WCAG 2.1 AA across all SOC screens (per SDD §6); color never the sole signal (severity = color + icon + text label everywhere).
- Full keyboard operability: every mouse-only interaction (drag-reorder, right-click, 3D orbit) has a keyboard equivalent.
- Visible focus rings on all interactive elements (2px, `--accent-primary`, never `outline: none` without replacement).
- `prefers-reduced-motion` respected globally — disables camera fly-tos, streaming token animation becomes instant reveal, chart transitions become instant.
- Screen-reader live regions throttled/batched (esp. live alert feed) to avoid overwhelming announcements.
- Digital Twin 3D canvas is the one explicit, documented AA exemption — mitigated by a mandatory equivalent table view (§10).

## 31. Responsive Design Strategy
SENTINEL-X is primarily a **desktop/large-display, multi-monitor SOC tool** — that's the design center, not an afterthought retrofit. Breakpoints: `≥1440px` (primary, multi-pane), `1024–1439px` (condensed panels, some rails collapse to icon-only), `<1024px` (tablet: single-pane stacked, 3-pane workspaces become tab-switched, still fully functional for on-call triage from a tablet — mobile phone support is out of scope for V1, matching the "usability over effects, real work happens at a desk" reality of a SOC per SDD product goals).

## 32. Design Tokens
Flat elevation model (no drop shadows as default — hairlines + subtle background-shade steps communicate layering, consistent with the "command clarity" philosophy and cheap to keep accessible in dark mode).
| Token | Value |
|---|---|
| `--surface-0` (app bg) | `#0B0F14` |
| `--surface-1` (panel) | `#131A22` |
| `--surface-2` (raised/hover) | `#1A222C` |
| `--border-hairline` | `#232C36` |
| `--accent-primary` | `#2DD4FF` |
| `--text-primary` | `#E6EDF3` |
| `--text-muted` | `#8B98A5` |
| `--radius-sm/md` | `4px / 8px` (small, deliberate — not fully rounded "friendly SaaS" corners; reads as instrumented, not soft) |
| `--focus-ring` | `2px solid var(--accent-primary)` |

## 33. Color Palette
Base per SDD §28, extended with semantic states:
| Role | Color |
|---|---|
| Info | `#3B82F6` |
| Success / Low risk | `#22C55E` |
| Warning / Medium risk | `#EAB308` |
| High risk | `#F97316` |
| Critical | `#EF4444` |
| AI-generated content marker | `#A78BFA` (violet — deliberately distinct from risk colors so AI output is never mistaken for a severity signal) |
Contrast: all text/background pairs verified ≥4.5:1; severity colors on dark surfaces verified ≥3:1 for non-text UI per WCAG 1.4.11.

## 34. Typography
Inter (UI) + JetBrains Mono (data/log/code) per SDD §29.
| Level | Size / Weight | Use |
|---|---|---|
| Display | 32px / 600 | Page titles only |
| H2 | 24px / 600 | Section headers |
| H3 | 20px / 500 | Panel titles |
| Body | 14px / 400 | Default UI text |
| Small | 12px / 400 | Captions, timestamps, table meta |
| Mono | 13px / 400 | IDs, hashes, log lines, code |
Line-height 1.5 body / 1.3 headings. No more than 3 weights in play at once on a single screen.

## 35. Grid System
12-column grid, 24px gutter, 1440px max content width for widget grids (Dashboard/Reports); workspaces (Twin, Network, Investigation) use flexible pane splits instead of the 12-col grid since they're canvas-first, not card-first.

## 36. Spacing System
4px base unit: `4 / 8 / 12 / 16 / 24 / 32 / 48 / 64`. Panel internal padding = 16px (desktop) / 12px (condensed breakpoint). Consistent spacing scale is enforced via tokens, never arbitrary pixel values in component code.

## 37. Component Library (inventory)
Buttons, Inputs/Forms, Cards, Tables, Tabs, Modals, Drawers/Slide-overs, Toasts, Notification Drawer, Command Palette, Context Menu, Risk Ring, Bracket Frame (panel/focus treatment), Status Dot, Severity Badge, Sparkline, Timeline, Data Table w/ virtualization, Chart wrappers (line/bar/heatmap), Skeleton Loader, Empty State, Breadcrumb, Tag/Chip, Avatar, Tooltip.

## 38. Buttons
Variants: Primary (filled, `--accent-primary`, dark text for contrast), Secondary (outline, hairline border), Ghost (text-only, for low-emphasis actions), Destructive (`#EF4444`, confirmation-gated always). Sizes: sm (28px) / md (36px, default) / lg (44px). States: default/hover(+`surface-2`)/active/disabled(opacity 0.4, cursor not-allowed)/loading(spinner replaces label, width preserved to prevent layout shift). Icon-only buttons always carry an `aria-label`.

## 39. Cards
Flat `--surface-1` background, 1px `--border-hairline`, `--radius-md`, 16px padding. Primary panels additionally get the bracket-frame signature at corners (SVG overlay, 12px reach, `--accent-primary` at low opacity, brightening on focus/active). No shadows; hover state = subtle `--surface-2` background shift, not a lift/shadow effect.

## 40. Tables
Sticky header, sortable columns (click + keyboard), resizable/reorderable columns (persisted per-user per SDD §24 state strategy), row-hover highlight, zebra-striping avoided in favor of hairline row dividers (cleaner at data density), row height options (compact/comfortable) in view settings, virtualized for >100 rows.

## 41. Forms
Label always visible above field (never placeholder-as-label), inline validation on blur (not on every keystroke), error text below field in `#EF4444` with icon, required fields marked with a text "(required)" not just an asterisk (screen-reader clarity), consistent field height (36px), grouped fields use fieldset/legend semantics.

## 42. Charts
D3/Chart-wrapper family sharing one visual language: `--accent-primary` for primary series, severity palette (§33) for categorical risk data, muted grey for comparison/baseline series, gridlines at `--border-hairline` opacity, tooltips follow the bracket-frame corner-tick treatment for consistency with the rest of the system, all charts have an accessible data-table fallback view (toggle icon top-right of every chart).

## 43. Icons
Lucide (per SDD §30), 20px default stroke-width 1.5, consistent 24px hit-target padding even at 16-20px visual size. Severity/status always paired with text, never icon-alone (§30).

## 44. Motion & Animation Guidelines
Per SDD §31: UI transitions ≤200ms (Framer Motion), 3D camera moves ≤600ms with ease-in-out, streaming text reveal capped to a readable pace (not instant-dump, not distractingly slow). Motion is used only to: (a) show spatial relationships (panel slide direction = where it came from), (b) confirm an action happened (button state change), (c) draw attention to genuinely new critical data (single subtle pulse, never looping/ambient animation on data that hasn't changed). `prefers-reduced-motion` disables all non-essential motion (§30).

## 45. Three.js Scene Layout
Per SDD §32: component tree mirrors domain hierarchy (Building>Floor>Room>Object). Camera defaults: isometric-ish 35° overview per floor, fly-to on room select, orbit-constrained (no roll, limited pitch) to prevent disorientation — this is a professional tool, not a game, so camera freedom is deliberately restrained. Focused object gets the bracket-frame signature rendered as a billboard overlay (always faces camera) rather than a 3D-embedded highlight mesh, keeping it legible at any viewing angle.

## 46. Heatmap Design
Used for MITRE ATT&CK coverage (Dashboard) and Twin room-risk overlay. Sequential single-hue scale from `--surface-1` (no data/no risk) through the risk palette (§33) to `#EF4444` (critical) — never a rainbow/diverging scale, which misleads on a single risk dimension. Every cell shows its numeric value on hover/focus, not color alone (§30).

## 47. Network Graph Design
Force-directed (D3-force), node size = risk weight, node color = status (severity palette), edge style = solid (established) vs. dashed-animated (active/anomalous flow). Clustering kicks in above a node-count threshold (§11) with cluster nodes showing an aggregate count badge. Legend is always visible, not tucked in a menu.

## 48. Dashboard Widgets
Each widget is a self-contained component with a consistent shell: title, optional info-icon tooltip explaining the metric, bracket-frame corners, a "view full module" link, and independent loading/error states (a single widget failing never breaks the rest of the dashboard — per SDD's event-driven, independently-fetched data flow).

## 49. UI Consistency Rules
- Severity is always color + icon + text, system-wide, no exceptions.
- The bracket-frame + risk-ring signature appears only on primary panels/focus states — never applied to secondary/tertiary UI, or it stops being a signature.
- A button's label never changes meaning across a flow (§2 principle #6).
- Every 3D/graph visualization has a table/list equivalent reachable without a mouse.
- Async/long-running actions always show progress + are cancelable where safe; nothing silently blocks the UI thread.
- One elevation model only (flat + hairlines) — no accidental shadow usage creeping in from a component library default.

## 50. Future UI Expansion Guidelines
- **ESP32 live sensors / occupancy (SDD roadmap #2):** extend the existing telemetry slide-over pattern (§10, §15) with an "Environment" tab — no new interaction pattern needed.
- **Ollama local-model indicator (roadmap #3):** AI Analyst panel (§12) gains a model-source badge ("Cloud" / "Local") next to the confidence label — additive, not a redesign.
- **Multi-tenant (roadmap #4):** the org/environment switcher in the top bar (§8) already reserves this slot; extend it from Prod/Demo to a full org-picker.
- **SOAR playbooks (roadmap #5):** Investigation Workspace's "promote to incident" action (§13) is the natural extension point for a "run playbook" action alongside it.
- **Red-team simulation overlay (roadmap #6):** reuse the Network Graph's animated-edge convention (§47) with a distinct dashed/violet style to visually separate "simulated" traffic from real anomalous traffic — never let simulated data share a visual language with real risk signals, to avoid analyst confusion during live incidents.

---
*End of UI/UX Design Bible — SENTINEL-X v1.0*
