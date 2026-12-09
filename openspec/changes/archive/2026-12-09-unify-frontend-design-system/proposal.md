# Proposal

## Why

Following the multi-stage Wattline frontend refactors (v4.1 resource management, group trend comparison, usage schedule, freeform allocation canvas, alert center, and managed SSH enrollment), newly added views and dialogs appended ad-hoc CSS and unstyled native controls on top of the earlier AN-27 redesign. This created visible design-system drift across the workbench: raw browser-default selects and inputs in the schedule and alert filters, legacy green-theme residue in the locale picker, chart tooltip, `nvidia-smi` panel, and status neutrals, bloated 42px allocation tags caused by global `button { min-height: 40px }` collisions, a 1-character-wide vertical `<caption>` rendering bug on narrow usage-schedule screens, unstyled pressed states on toggle controls, double-inset padding on management panels, uneven ASCII/Unicode navigation glyphs, and missing OS text-scale and forced-colors coverage.

Re-auditing and unifying the entire site against Google Chrome's `modern-web-guidance` **v1.0.4** (`583b65a74d801452949eee62242c1e432b804b1e`, published 2026-12-07) restores visual coherence, modern CSS cascade architecture, accessibility, and responsive resilience across every view without migrating frameworks or changing backend APIs.

## What Changes

- **Issue & Scope**: AN-369 — Site-wide design audit, component style unification, and standing project documentation across `wattline/static/index.html`, `wattline/static/monitor.css`, `wattline/static/monitor.js`, `wattline/static/groups.js`, `wattline/static/group-trends.js`, `wattline/static/schedule.js`, `wattline/static/allocation.js`, `docs/frontend-design-system.md`, `docs/frontend-redesign.md`, `AGENTS.md`, `README.md`, `openspec/config.yaml`, and synthetic browser smoke checks (`tools/browser_smoke.py`, `tools/resource_browser_smoke.py`, `tools/planning_browser_smoke.py`).
- **Layered CSS Architecture & Single-Source Design Tokens**: Reorganize `monitor.css` into explicit cascade layers (`@layer tokens, base, layout, components, views, utilities`), replace scattered hardcoded colors and radii with a coherent blue-slate design token system, and remove legacy green-theme residue (`.locale-control select`, `.chart-tip`, `.smi pre`, `.scope-note`, neutral badges, canvas text).
- **OS Text Scale & Root-Relative Typography**: Add `<meta name="text-scale" content="scale">` in `index.html`, remove fixed `14px` root sizing from `:root` in favor of `rem` typography tokens with WCAG 1.4.4-compliant fluid `clamp()` display sizing, and apply targeted `text-wrap: balance` (headings/headers) and `text-wrap: pretty` (body copy).
- **Unified Shell, Navigation Icons & Page/Panel Chrome**: Replace uneven ASCII/Unicode sidebar icons with uniform monochrome inline SVGs matching `.machine-icon`, unify `.page-title` headers with `.eyebrow` across all top-level views, and standardize `.panel` / `.panel-head` anatomy to eliminate double-inset padding and oversized browser-default `<h2>` headings (`#ssh-evidence`, `#alert-detail`, `#manage-tab-panel`, `.group-summary`).
- **Unified Form Controls, Toolbars & Interactive States**: Ensure `select` inherits typography and shares one control surface recipe across every view; move `accent-color: var(--accent-deep)` to `body` for consistent native checkboxes and progress elements; restrict hover styles with `:not(:disabled, [aria-disabled="true"])`; add consistent `[aria-pressed="true"]` visual states; align filter toolbars cleanly without wide artificial gaps.
- **Refactored View Harmonization**:
  - **Group Trends**: Harmonize split/overlay segmented toggle, ruler, and legend buttons with `.seg` and `.control` tokens while preserving all canvas accessibility and contrast contracts.
  - **Usage Schedule (`#schedule`)**: Fix the 390px vertical `<caption>` bug via `.sr-only`, unify filter bar controls, polish timetable tracks/blocks/anomalies, and add full `forced-colors` rules.
  - **Allocation Canvas (`#allocate`)**: Align container radii (`16px`) and header chrome with `.panel`, fix the 42px bloated `.alloc-tag .alloc-detach` collision (keeping >=24px WCAG 2.5.8 target sizing on desktop and >=44px on touch/narrow), refine room/cluster/card surfaces without double-boxed card headers, organize right-dock tools and segmented pool switcher, and eliminate mobile sticky draft bar overlap.
  - **Resource Management (`#manage`) & Alert Center (`#alerts`)**: Replace the jagged two-button machine list with structured rows, unify panel headers and table rows, add semantic status pills and active-row indication in the alert table, and structure `#alert-detail` facts.
  - **Native Dialogs**: Harmonize dialog widths, ensure `<select>` matches 44px height in forms, frame `#managed-ssh-fields` and `#registration-user` with clear visual grouping, add `.dialog-actions` top dividers, and wire `aria-labelledby` on dynamically created allocation dialogs.
- **Standing Project Documentation & Guardrails**: Author a dedicated standing design-system specification (`docs/frontend-design-system.md`) documenting the cascade layer architecture, token inventory, typography/text-scale rules, native form & toggle contracts, SVG iconography, panel/page-header/dialog anatomy, verified visual invariants, and a mandatory new-component checklist; wire concise references and mandatory guardrails into `AGENTS.md`, `README.md`, `openspec/config.yaml`, and `docs/frontend-redesign.md` so future contributors and agents cannot silently introduce inconsistent styles.
- **Acceptance Conditions**:
  - Every view (Overview rooms/clusters/machines, Machine/Storage/Group detail, Archive analysis, Alert center, Usage schedule, Allocation canvas, Resource management, and dialogs) uses unified design tokens, consistent control styling, and uniform panel chrome with zero green-theme residue.
  - All existing `pytest`, `node --check`, `node tools/test_i18n.cjs`, and synthetic Playwright smoke tests (`browser_smoke.py`, `resource_browser_smoke.py`, `planning_browser_smoke.py`) pass with 0 page errors and 0 document horizontal overflow from 320px to 1440px, plus new browser assertions covering the fixed regressions (schedule mobile caption, allocation tag compactness, styled selects, pressed toggle state, uniform SVG nav icons, OS text-scale meta, forced-colors).
  - Visual before/after screenshots across desktop (1440px) and mobile (390px) confirm resolution of all audited inconsistencies.
- **Compatibility Impact**: Zero backend API, SQLite schema, JSON configuration, archive format, or runtime dependency changes. Existing DOM IDs, `data-*` attributes, keyboard shortcuts, locale keys, non-green idle GPU semantics, and browser targets (current Chrome, Edge, Firefox, Safari) are preserved.

## Capabilities

### New Capabilities
- `frontend-design-system`: Site-wide Wattline visual design system, cascade-layered CSS token architecture, accessible native control conventions, and cross-view component consistency grounded in `GoogleChrome/modern-web-guidance` v1.0.4.

### Modified Capabilities
- None (all existing feature specifications for overview, focus layout, alerts, schedule, allocation canvas, resource groups, machine usage, and managed SSH remain behaviorally preserved and compatible).

## Impact

- Affected frontend files: `wattline/static/index.html`, `wattline/static/monitor.css`, `wattline/static/monitor.js`, `wattline/static/groups.js`, `wattline/static/group-trends.js`, `wattline/static/schedule.js`, `wattline/static/allocation.js`.
- Affected tests & docs: `tools/browser_smoke.py`, `tools/resource_browser_smoke.py`, `tools/planning_browser_smoke.py`, `docs/frontend-design-system.md`, `docs/frontend-redesign.md`, `AGENTS.md`, `README.md`, `openspec/config.yaml`.
- No backend Python product code, API routes, config formats, database schemas, or external dependencies are modified.
