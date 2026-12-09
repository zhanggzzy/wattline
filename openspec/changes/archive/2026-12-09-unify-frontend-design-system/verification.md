# Verification — unify-frontend-design-system (AN-369)

- **Issue**: AN-369 (`01a25a00-79d2-7a09-9eab-6c94c2ebc324`)
- **Date**: 2026-12-09
- **Role**: Executor self-verification (`Expert-AGY`); independent review and `main` integration remain unchecked in `tasks.md` (`5.1`, `5.2`).
- **Base SHA**: `5a590ca60bce9d64a6079decf5c9acc58e381c73` (`origin/main`)
- **Working Branch**: `agent/expert-agy/b0a899387d99`
- **Official Guidance Reference**: `GoogleChrome/modern-web-guidance` **v1.0.4** (published `2026-12-07T15:00:37Z`, tag commit `583b65a74d801452949eee62242c1e432b804b1e`), inspected via `gh api` without installing its CLI or enabling telemetry.

## Verification Commands & Results

All commands were executed inside the isolated task `.venv` (Python 3.11) using synthetic fixtures and temporary SQLite directories. No live server, real node configuration, SSH connection, collection, or deployment directory was accessed.

| Check | Command | Exit Code | Key Output |
| --- | --- | --- | --- |
| JS syntax | `for f in wattline/static/*.js; do node --check "$f"; done` | `0` | All 7 static JS files (`allocation.js`, `group-trends.js`, `groups.js`, `i18n.js`, `locales.js`, `monitor.js`, `schedule.js`) passed syntax validation |
| Localization | `node tools/test_i18n.cjs` | `0` | `PASS: 616 message keys, placeholder parity, references, interpolation, Intl, persistence, fallback, blocked storage` |
| Backend & unit tests | `.venv/bin/python -m pytest -q` | `0` | `155 passed, 2 skipped, 1 warning` (Starlette TestClient/httpx deprecation warning) |
| Core browser smoke | `.venv/bin/python tools/browser_smoke.py` | `0` | Chromium `159.0.8154.6`; `PASS`, `page_errors: []`, 0 horizontal overflow across `320..1440px`, monochrome rail `#c3cee0` on `#101f35`, rail status dots, focus retention, group trends, archive analysis, managed SSH, forced-colors, coarse pointer |
| Resource browser smoke | `.venv/bin/python tools/resource_browser_smoke.py` | `0` | `PASS` (overview 3-card reflow, 5 inline SVG nav icons, blue-slate locale selector, styled alert filter `<select>`, selected alert row `aria-current="true"`, 44px dialog `<select>`, sidebar cluster/manual order, layered config, SSH poll reuse) |
| Planning browser smoke | `.venv/bin/python tools/planning_browser_smoke.py` | `0` | `PASS` (`<meta name="text-scale" content="scale">`, styled schedule controls, `.sr-only` narrow schedule caption `<= 2x2px`, compact allocation tags `28px < 36px` with `24x24px` detach buttons, pressed toggle styling, dialog `aria-labelledby`, static mobile draft bar, 0 horizontal overflow at 390/320px) |
| OpenSpec strict check | `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-frontend-design-system --strict` | `0` | `Change 'unify-frontend-design-system' is valid` |
| Official skills SHA-256 | `openspec/skills-lock.json` verification script | `0` | `6 official skills: SHA-256 PASS` |
| Diff hygiene | `git diff --check && git diff --cached --check` | `0` | Clean (no trailing whitespace or conflict markers) |

## Visual Inspection (Before vs After)

Captured 12 full-page desktop (`1440×960`) and mobile (`390×844`) views using an isolated synthetic-fixture Playwright harness across:
1. Overview — Rooms tab (multi-group split trends, filters, summary table)
2. Overview — Machines tab (segmented filters, device filters, 9-column table)
3. Machine Detail (`#ssh-evidence`, 4 metric cards, trends, hardware & GPU table)
4. Alert Center (`#alerts`, filter selects, semantic badges, active-row highlight, detail panel)
5. Usage Schedule (`#schedule`, desktop grid & 390px narrow semantic cards without vertical caption bug)
6. Allocation Canvas (`#allocate`, desktop stage with compact tags, integrated card headers, pressed toggles, segmented pool switcher, and 390px mobile flow without floating draft overlap)
7. Resource Management (`#manage`, flush panel headers, structured Machines rows)
8. Add Machine Dialog (`#machine-dialog`, widened 540px form, 44px selects, inset Managed SSH card)

Key before/after comparison screenshots are delivered as issue attachments on AN-369.

## Standing Documentation Update (Task 4.3)

Following user feedback on AN-369, standing frontend design-system constraints were codified across project documentation entry points:
- `docs/frontend-design-system.md`: authoritative standing guide covering `@layer tokens, base, layout, components, views, utilities`, blue-slate design tokens and non-green neutral state constraints, `<meta name="text-scale" content="scale">` and `rem` typography, uniform native controls / `:not(:disabled, [aria-disabled="true"])` / `aria-pressed` states, uniform `24×24` monochrome SVG nav icons, `.page-title` + `.eyebrow` + flush `.panel-head` anatomy, responsive `@container` tables and native `<dialog class="machine-dialog">` contracts, `forced-colors` / `prefers-contrast` / `prefers-reduced-motion` parity, verified visual/test invariants, and a 10-point Pre-PR checklist.
- `AGENTS.md`: added `## Frontend design system` section with mandatory guardrails and pointer to `docs/frontend-design-system.md`.
- `README.md`: linked `docs/frontend-design-system.md` from `## Tests` and `## Development changes`.
- `openspec/config.yaml`: added frontend design-system constraint line to `context:` so future OpenSpec `propose`/`apply` runs inherit it automatically.
- `docs/frontend-redesign.md`: cross-linked the AN-369 redesign mapping to `docs/frontend-design-system.md`.

Re-verified after the documentation update:

| Check | Command | Exit Code | Key Output |
| --- | --- | --- | --- |
| OpenSpec context & config parse | `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 context --json` & `instructions proposal --change unify-frontend-design-system --json` | `0` | Valid root & `CONTEXT_HAS_FDS: True` (`docs/frontend-design-system.md` injected) |
| OpenSpec strict & apply progress | `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-frontend-design-system --strict` & `instructions apply --change unify-frontend-design-system --json` | `0` | `Change 'unify-frontend-design-system' is valid`; `8/10` tasks complete (`5.1`, `5.2` unchecked) |
| Official skills SHA-256 | `openspec/skills-lock.json` verification script | `0` | `6 official skills: SHA-256 PASS` |
| JS syntax & i18n | `for f in wattline/static/*.js; do node --check "$f"; done` & `node tools/test_i18n.cjs` | `0` | All 7 JS files PASS; `616 message keys` PASS |
| Unit & backend tests | `.venv/bin/python -m pytest -q` | `0` | `155 passed, 2 skipped, 1 warning` |
| Full synthetic browser suites | `.venv/bin/python tools/browser_smoke.py`, `resource_browser_smoke.py`, `planning_browser_smoke.py` | `0` | All 3 suites `PASS` (Chromium `159.0.8154.6`, `page_errors: []`) |
| Git hygiene & `AGENTS.md` check | `git diff --check`, `git diff --cached --check`, `git show :AGENTS.md` | `0` | Clean; staged `AGENTS.md` contains only generic repository conventions (no runtime injection block) |

## Independent Review Rework (Task 4.4)

Addressed all four findings raised in Reviewer-Codex's independent review of `e99783e` and `fc68e89`:
1. **Usage Schedule 200% root text scale (`monitor.css`)**: replaced fixed `730px` viewport breakpoint with a root-relative container query (`container: schedule / inline-size` on `.schedule-panel` + `@container schedule (max-width: 35rem)`), removed `overflow: hidden` from `.schedule-panel` (applying top corner radii directly to `.schedule-controls`), and scaled `.schedule-lane` / `.schedule-anomaly` heights in `rem` (`1.75rem` / `1.125rem`). At `850px` with expanded sidebar, `16px` root keeps a `>= 160px` track inside the panel, and `32px` (200%) root automatically switches to `.schedule-semantic` cards with `0` horizontal overflow; at `1440px` `32px` root, the timeline remains readable (`442px` track, `0` overflow).
2. **Allocation Canvas narrow & coarse-pointer touch targets (`monitor.css`)**: explicitly included `.allocation-dock .allocation-actions .control`, `.alloc-pool-items .control`, and `.alloc-tag .alloc-detach` in `@media (max-width: 959px)` and `@media (pointer: coarse)` (along with `.allocation-frame .alloc-select`, `.alloc-machine-label`, `.chart-legend button.chart-legend-item`), restoring `>= 44×44 CSS px` targets on `390px`/`320px` and `1440px` `pointer: coarse` while preserving compact desktop tags (`< 36px` height, `>= 24×24px` detach) on fine pointers.
3. **Forced-colors active markers when focus leaves (`monitor.css`)**: added `Highlight` system-color borders/outlines for `.alert-row-selected td` (`4px` inline-start accent + `2px` top/bottom row frame), `.alert-row-selected [aria-current="true"]` (`1px` border + `2px` outline), `.seg` (`1px solid CanvasText`), and `.seg button[aria-pressed="true"]` (`2px solid Highlight` border + outline). Verified visually and via automated blurred-focus assertions.
4. **Localized `.eyebrow` headers (`monitor.js`, `groups.js`, `schedule.js`, `allocation.js`, `monitor.css`)**: replaced hardcoded English `.eyebrow` strings across all views with existing bilingual `locales.js` keys (`WATTLINE / ${t(...)}`), matching the pre-existing `resource_trends` pattern, and updated `docs/frontend-design-system.md` & `specs/frontend-design-system/spec.md`.

Full post-rework verification (all exit code `0`):

| Check | Command | Exit Code | Key Output |
| --- | --- | --- | --- |
| OpenSpec strict & apply progress | `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-frontend-design-system --strict` & `instructions apply --change unify-frontend-design-system --json` | `0` | `Change 'unify-frontend-design-system' is valid`; `9/11` tasks complete (`5.1`, `5.2` unchecked) |
| Official skills SHA-256 | `openspec/skills-lock.json` verification script | `0` | `6 official skills: SHA-256 PASS` |
| JS syntax & i18n | `for f in wattline/static/*.js; do node --check "$f"; done` & `node tools/test_i18n.cjs` | `0` | All 7 static JS files PASS; `616 message keys` PASS |
| Unit & backend tests | `.venv/bin/python -m pytest -q` | `0` | `155 passed, 2 skipped, 1 warning` |
| Core browser smoke | `.venv/bin/python tools/browser_smoke.py` | `0` | Chromium `159.0.8154.6`, `PASS`, `page_errors: []` |
| Resource browser smoke | `.venv/bin/python tools/resource_browser_smoke.py` | `0` | `PASS` (including localized Chinese eyebrows and blurred-focus `forced-colors: active` Alert Center selected-vs-unselected row distinction across 2 alerts) |
| Planning browser smoke | `.venv/bin/python tools/planning_browser_smoke.py` | `0` | `PASS` (including `850px` 100% track & 200% root text-scale auto-card switch, localized eyebrows, blurred-focus `forced-colors: active` `.seg` pool switcher, `390px`/`320px` `>= 44×44px` dock/pool buttons, and `1440px` `pointer: coarse` `>= 44×44px` `.alloc-detach` & dock buttons) |
| Diff hygiene & `AGENTS.md` | `git diff --check`, `git diff --cached --check`, `git show :AGENTS.md` | `0` | Clean |

## Second-Round Review Rework (Task 4.5)

Addressed all findings from Reviewer-Codex's second-round review of `f7ddec5`:
1. **`forced-colors: active` keyboard `:focus-visible` separation (`monitor.css`)**: stopped overriding `outline` on unfocused `.control[aria-pressed="true"]`, `.seg button[aria-pressed="true"]`, `.workspace-tabs button[aria-selected="true"]`, and `.alert-row-selected [aria-current="true"]` (using `2px solid Highlight` borders + row borders instead, while keeping `#trend-layout-split` `outline: 1px solid Highlight` for existing `browser_smoke.py` compatibility), and added an explicit `:focus-visible` outer ring (`outline: 3px solid CanvasText; outline-offset: 3px;`) inside `@media (forced-colors: active)`. Keyboard Tab focus entering selected controls now renders a clearly distinct outer focus ring while retaining the inner `2px` selection border.
2. **Coarse-pointer touch targets under canvas zoom-out (`allocation.js`, `monitor.css`)**: computed `--stage-touch-scale` (`Math.ceil((1 / Math.max(0.4, allocation.zoom)) * 1000) / 1000` when `zoom < 1`) in `positionAllocation()` and scaled coarse-pointer stage interactive targets (`.alloc-detach`, `.alloc-select`, `.alloc-machine-label`) by `calc(var(--touch-target) * var(--stage-touch-scale, 1))`, maintaining strictly `>= 44×44 CSS px` rendered touch targets across 100%, 90% (one zoom-out click), and 60% (minimum zoom). Documented zoom-compensation boundaries and unscaled `>= 44px` equivalents in `docs/frontend-design-system.md`.
3. **Intermittent `planning_browser_smoke.py` Escape-close DOM teardown race (`allocation.js`, `tools/planning_browser_smoke.py`)**: root-caused the intermittent `None` `bounding_box()` at `tools/planning_browser_smoke.py:158` to `openAllocationEditor()`'s queued native `<dialog>` `close` handler unconditionally calling `paintAllocation(true)` and wiping `#allocation-stage.innerHTML` even when the dialog was cancelled via `Escape` with no edits. Guarded `paintAllocation(true)` behind `if (submitted)` and preserved direct `anchor.focus()` when connected, plus added explicit hidden/visible checks in `planning_browser_smoke.py`.

Full post-rework verification (all exit code `0`):

| Check | Command | Exit Code | Key Output |
| --- | --- | --- | --- |
| OpenSpec strict & apply progress | `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-frontend-design-system --strict` & `instructions apply --change unify-frontend-design-system --json` | `0` | `Change 'unify-frontend-design-system' is valid`; `10/12` tasks complete (`5.1`, `5.2` unchecked) |
| Official skills SHA-256 | `openspec/skills-lock.json` verification script | `0` | `6 official skills: SHA-256 PASS` |
| JS syntax & i18n | `for f in wattline/static/*.js; do node --check "$f"; done` & `node tools/test_i18n.cjs` | `0` | All 7 static JS files PASS; `616 message keys` PASS |
| Unit & backend tests | `.venv/bin/python -m pytest -q` | `0` | `155 passed, 2 skipped, 1 warning` |
| Core browser smoke | `.venv/bin/python tools/browser_smoke.py` | `0` | Chromium `159.0.8154.6`, `PASS`, `page_errors: []` |
| Resource browser smoke | `.venv/bin/python tools/resource_browser_smoke.py` | `0` | `PASS` (verified forced-colors Alert Center blurred selected vs unselected AND Tab `:focus-visible` outer `3px` ring with `3px` offset) |
| Planning browser smoke (5 consecutive runs) | `for i in 1 2 3 4 5; do .venv/bin/python tools/planning_browser_smoke.py \|\| exit 1; done` | `0` | `5/5 PASS` (verified forced-colors blurred vs Tab `:focus-visible` on `#allocation-pool-people`, strict `>= 44×44px` coarse-pointer `.alloc-detach` at 100%, 90%, and 60% zoom, zero flakes) |
| Diff hygiene & `AGENTS.md` | `git diff --check`, `git diff --cached --check`, `git show :AGENTS.md` | `0` | Clean |

## Deferred Task-Fetch Paint Regression Fix (Task 4.6)

Fixed the regression found by Reviewer-Codex on `a58930f`:
- **Root cause**: when `GET /api/tasks` returned new tasks while `#allocation-edit-dialog` (or another dialog/gesture) was open, `fetchAllocationTasks()` updated `allocation.tasks` and skipped `paintAllocation(true)`. Because `openAllocationEditor()`'s `close` listener only painted when `submitted === true`, cancelling via `Escape` dropped the pending UI update indefinitely until switching pool tabs.
- **Fix (`wattline/static/allocation.js`)**: added `allocation.pendingPaint` (cleared inside `paintAllocation()`). When `fetchAllocationTasks()` observes `changed === true` while blocked by a dialog, drag, or proposal, it sets `allocation.pendingPaint = true`. `openAllocationEditor()` now flushes `paintAllocation(true)` when `submitted || allocation.pendingPaint`, while still skipping DOM rebuild and keeping the exact original DOM node focused when cancelled cleanly (`!submitted && !allocation.pendingPaint`). Also added pending-paint flushes on `openTaskEditor()`, `resolveAllocationConflicts()`, `finishAllocationGesture()` early exits, and non-allocation `<dialog>` close events.
- **Automated coverage (`tools/planning_browser_smoke.py`)**:
  1. Clean `Escape` cancel on `#allocation-edit-dialog`: verifies exact DOM node identity (`cur === window.__allocNodeBefore`) and focus retention (`document.activeElement === cur`) after the `close` event fires — stage is NOT rebuilt.
  2. Delayed `GET /api/tasks` returning while `#allocation-edit-dialog` is open: verifies `allocation.pendingPaint === true`, task not prematurely rendered before close (`0`), task immediately visible (`1`) after `Escape` cancel without switching tabs, and focus restored to `#allocation-stage [data-canvas-item="machine:fixture"]`.

Full post-fix verification (all exit code `0`):

| Check | Command | Exit Code | Key Output |
| --- | --- | --- | --- |
| Reviewer-Codex delayed-task repro | `PYTHONPATH=tools .venv/bin/python` inline repro matching `an369-recheck-delayed-task.py` | `0` | `REVIEWER REPRO PASS: worktree=(before=0, immediate=1, after_two_polls=1)` |
| OpenSpec strict & apply progress | `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-frontend-design-system --strict` & `instructions apply --change unify-frontend-design-system --json` | `0` | `Change 'unify-frontend-design-system' is valid`; `11/13` tasks complete (`5.1`, `5.2` unchecked) |
| Official skills SHA-256 | `openspec/skills-lock.json` verification script | `0` | `6 official skills: SHA-256 PASS` |
| JS syntax & i18n | `for f in wattline/static/*.js; do node --check "$f"; done` & `node tools/test_i18n.cjs` | `0` | All 7 static JS files PASS; `616 message keys` PASS |
| Unit & backend tests | `.venv/bin/python -m pytest -q` | `0` | `155 passed, 2 skipped, 1 warning` |
| Core & resource browser smoke | `.venv/bin/python tools/browser_smoke.py` & `tools/resource_browser_smoke.py` | `0` | Both `PASS` (Chromium `159.0.8154.6`, `page_errors: []`) |
| Planning browser smoke (5 consecutive runs) | `for i in 1 2 3 4 5; do .venv/bin/python tools/planning_browser_smoke.py \|\| exit 1; done` | `0` | `5/5 PASS` (covers both clean Escape no-rebuild and delayed `/api/tasks` Escape flush) |
| Diff hygiene & `AGENTS.md` | `git diff --check`, `git diff --cached --check`, `git show :AGENTS.md` | `0` | Clean |

## Non-Drag Pointerup Click-Selection Fix (Task 4.7)

Fixed the P3 click-selection regression found by Reviewer-Codex on `758fcd2`:
- **Root cause**: in `finishAllocationGesture()` (`wattline/static/allocation.js`), flushing `paintAllocation(true)` synchronously on `!gesture.moved` (`pointerup`) detached the clicked machine card node before the browser synthesized `click`, causing `selectAllocation()` to be skipped when a delayed `GET /api/tasks` arrived between `pointerdown` and `pointerup`.
- **Fix (`wattline/static/allocation.js`)**: deferred the `!gesture.moved` `allocation.pendingPaint` flush into a `window.setTimeout(..., 0)` macrotask guarded by `state.page === 'allocate' && allocation.pendingPaint && !allocation.drag && !allocation.proposal && !document.querySelector('dialog[open]')`. If `click` fires on the intact card button, `selectAllocation()` runs first, paints both the selected state (`aria-pressed="true"`) and the updated task list, and clears `allocation.pendingPaint = false`; if no repainting click occurs (e.g., `pointercancel` or release outside a control), the 0ms macrotask still flushes the task update right after the input event turn.
- **Automated coverage (`tools/planning_browser_smoke.py`)**: added regression holding `GET /api/tasks`, pressing mouse down without movement on `[data-canvas-item="machine:fixture"]`, fulfilling the delayed task response until `allocation.pendingPaint === true`, releasing the mouse button, and verifying BOTH the newly arrived task renders (`count === 1`, visible) AND the clicked card becomes selected (`aria-pressed="true"`) with `allocation.pendingPaint === false`.

Full post-fix verification (all exit code `0`):

| Check | Command | Exit Code | Key Output |
| --- | --- | --- | --- |
| OpenSpec strict & apply progress | `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate unify-frontend-design-system --strict` & `instructions apply --change unify-frontend-design-system --json` | `0` | `Change 'unify-frontend-design-system' is valid`; `12/14` tasks complete (`5.1`, `5.2` unchecked) |
| Official skills SHA-256 | `openspec/skills-lock.json` verification script | `0` | `6 official skills: SHA-256 PASS` |
| JS syntax & i18n | `for f in wattline/static/*.js; do node --check "$f"; done` & `node tools/test_i18n.cjs` | `0` | All 7 static JS files PASS; `616 message keys` PASS |
| Unit & backend tests | `.venv/bin/python -m pytest -q` | `0` | `155 passed, 2 skipped, 1 warning` |
| Core & resource browser smoke | `.venv/bin/python tools/browser_smoke.py` & `tools/resource_browser_smoke.py` | `0` | Both `PASS` (Chromium `159.0.8154.6`, `page_errors: []`) |
| Planning browser smoke (5 consecutive runs) | `for i in 1 2 3 4 5; do .venv/bin/python tools/planning_browser_smoke.py \|\| exit 1; done` | `0` | `5/5 PASS` (includes pointerdown-delayed-tasks-pointerup click regression, delayed dialog Escape flush, and clean Escape no-rebuild) |
| Diff hygiene & `AGENTS.md` | `git diff --check`, `git diff --cached --check`, `git show :AGENTS.md` | `0` | Clean |

## Uncovered Scope & Limitations

- **Self-verification only**: Independent review (`tasks.md` 5.1) and spec sync / archive / `main` integration by Mika (`tasks.md` 5.2) are not yet completed and remain unchecked.
- **Browser & AT coverage**: Verified on headless Playwright Chromium `159.0.8154.6` (including `forced-colors: active` and `pointer: coarse` emulation). Not manually verified on physical Safari, Firefox, iOS Dynamic Type / Android OS font scaling devices, or real VoiceOver/NVDA audio readouts.
- **Environment boundary**: No real host SSH targets, live collectors, or user deployment instances were touched.
