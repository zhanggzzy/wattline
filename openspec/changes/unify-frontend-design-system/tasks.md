# Tasks

## 1. Document Metadata, Tokens, and Layered Stylesheet Architecture

- [x] 1.1 Add `<meta name="text-scale" content="scale">` in `wattline/static/index.html`, remove legacy green-theme residue, and reorganize `wattline/static/monitor.css` into explicit `@layer tokens, base, layout, components, views, utilities` with blue-slate surface/text/status tokens, root-relative `rem` typography, global `accent-color`, unified native form controls (`input`, `select`, `textarea`), `:not(:disabled, [aria-disabled="true"])` hover guards, unified `.control[aria-pressed="true"]` states, targeted `text-wrap`, scrollbar styling, and complete `prefers-contrast: more` / `forced-colors: active` / `prefers-reduced-motion: reduce` support; verify existing browser smoke checks pass with 0 page errors and 0 horizontal overflow.

## 2. Shell, Navigation Icons, Page Headers, and Panel Chrome

- [x] 2.1 Replace mixed CSS/ASCII/Unicode icons in `#rail-links` (`wattline/static/monitor.js`) with uniform monochrome inline `<svg aria-hidden="true">` icons matching `.machine-icon`, unify `.page-title` headers with `.eyebrow` across top-level views, harmonize `.panel` / `.panel-head` anatomy across Overview, Machine/Storage/Group Detail (`#ssh-evidence`, `.group-summary`, `related_*`), and update `monitor.js`/`group-trends.js` canvas label colors from legacy green to slate while preserving verified stroke contracts; verify `node --check` on all static JS files and `tools/browser_smoke.py` + `tools/resource_browser_smoke.py` pass.

## 3. Refactored Views and Native Dialog Unification

- [x] 3.1 Harmonize Usage Schedule (`wattline/static/schedule.js`) by hiding `.schedule-semantic caption` visually via `.sr-only` to fix the narrow-viewport vertical character bug, aligning filter controls and tracks with shared workbench tokens; verify `tools/planning_browser_smoke.py` passes and 390px/320px captures show clean reflow.
- [x] 3.2 Harmonize Allocation Canvas (`wattline/static/allocation.js`) by aligning stage container radii and headers with `.panel`, fixing bloated 42px `.alloc-tag .alloc-detach` targets to compact accessible pills, eliminating double-boxed machine card headers, converting the right-dock pool toggle to `.seg`, preventing mobile sticky draft overlap, and adding `aria-labelledby` on dynamically created allocation dialogs; verify `tools/planning_browser_smoke.py` passes at 1440px, 390px, and 320px.
- [x] 3.3 Harmonize Resource Management (`wattline/static/groups.js`), Alert Center (`wattline/static/monitor.js`), and native dialogs (`wattline/static/index.html`, `wattline/static/monitor.css`): upgrade the Machines management tab to structured rows, add semantic status pills and selected-row state (`aria-current="true"`) in Alert Center, widen `#machine-dialog` with uniform 44px selects and inset Managed SSH / assignee grouping, and add `.dialog-actions` top dividers; verify `tools/resource_browser_smoke.py` and `tools/browser_smoke.py` pass.

## 4. Regression Coverage, Documentation, and Full Verification

- [x] 4.1 Add automated browser assertions in `tools/planning_browser_smoke.py` and `tools/resource_browser_smoke.py` verifying `<meta name="text-scale">`, styled schedule/alert selects, compact allocation tags (`height < 36px`), non-vertical schedule mobile caption, unified SVG nav icons, pressed toggle styling, and dialog `aria-labelledby`; update `docs/frontend-redesign.md` with the v1.0.4 (`583b65a74d801452949eee62242c1e432b804b1e`) audit and design-system mapping.
- [x] 4.2 Run full verification (`pytest -q`, `node --check` on all static JS files, `node tools/test_i18n.cjs`, `browser_smoke.py`, `resource_browser_smoke.py`, `planning_browser_smoke.py`, `openspec validate unify-frontend-design-system --strict`, `git diff --check`), inspect before/after visual screenshots across desktop and mobile, and record real commands, exit codes, and limitations in `openspec/changes/unify-frontend-design-system/verification.md`.
- [x] 4.3 Document the standing frontend design system, component anatomy, verified invariants, and new-component checklist in `docs/frontend-design-system.md`, and add concise guardrails and pointers in `AGENTS.md`, `README.md`, `openspec/config.yaml`, and `docs/frontend-redesign.md`; verify `openspec validate unify-frontend-design-system --strict`, `git show :AGENTS.md`, `git diff --check`, and regression checks pass.
- [x] 4.4 Address Reviewer-Codex independent review findings: switch Usage Schedule to a scalable `@container schedule (max-width: 35rem)` breakpoint without `overflow: hidden` clipping and `rem` lane heights, restore `>= 44×44px` Allocation Canvas dock/pool/detach targets on narrow screens and `pointer: coarse`, add `Highlight` forced-colors active markers for Alert Center `.alert-row-selected` and `.seg button[aria-pressed="true"]` when focus leaves, localize all `.eyebrow` headers via existing `locales.js` keys, update `docs/frontend-design-system.md`, and add automated regressions covering all four findings.

## 5. Independent Review and Integration

- [ ] 5.1 Independent review of diff, OpenSpec change, verification record, and visual evidence by an independent reviewer.
- [ ] 5.2 Sync specs, archive change via official OpenSpec skills, and integrate into `main` by Mika after independent review passes.
