# Design

## Context

See `proposal.md` for motivation and audited visual defects. Wattline is a zero-build, framework-free static frontend (`index.html`, `monitor.css`, and six vanilla JS files) verified by three isolated Playwright suites (`tools/browser_smoke.py`, `tools/resource_browser_smoke.py`, `tools/planning_browser_smoke.py`) plus `node tools/test_i18n.cjs` and `pytest`.

Key existing behavioral and test contracts that MUST remain intact:
- Dark rail `#101f35` (`rgb(16, 31, 53)`), monochrome sidebar glyph `#c3cee0` (`rgb(195, 206, 224)`), rail status dots (`#6bd4ad`, `#ffc66f`, `#fa9b8b`), and white `.machine-panel` (`rgb(255, 255, 255)`).
- Canvas stroke contracts asserted by smoke tests: `#e9f0ec` gridlines in `drawChart`, `#aebcce` missing-bucket hatch and `#496781` cursor in `group-trends.js`, `#000000` forced-colors stroke and `outlineStyle === 'solid'` on `#trend-layout-split`.
- Solid border on `.allocation-room`, dashed border on `.allocation-cluster`, `min-height: 420px` on `#allocation-viewport`, 3-card overview grid reflow at `<=975px`, neutral non-green `.status.free`, and `>=44×44` touch targets on narrow/coarse-pointer screens.

## Goals / Non-Goals

**Goals:**
- Establish a maintainable, layered CSS architecture (`@layer tokens, base, layout, components, views, utilities`) grounded in `GoogleChrome/modern-web-guidance` **v1.0.4** (`583b65a74d801452949eee62242c1e432b804b1e`).
- Eliminate all identified visual drift and layout bugs across Overview, Group Trends, Machine/Storage/Group Detail, Alert Center, Usage Schedule, Allocation Canvas, Resource Management, and Dialogs.
- Preserve every existing DOM ID, `data-*` hook, keyboard shortcut, localization key, API call, and smoke test contract.

**Non-Goals:**
- No frontend framework adoption, CSS preprocessor, bundler, or new runtime dependency.
- No backend Python API, SQLite schema, configuration, or deployment changes.
- No dark-mode theme toggle (the app retains its light workbench + dark sidebar identity, while reinforcing `prefers-contrast: more`, `forced-colors: active`, and `prefers-reduced-motion: reduce`).
- No new localization keys unless strictly required (existing localized strings cover all headers and labels).

## Decisions

### 1. Cascade Layers & 3-Tier Design Tokens (`css.md` §2 & §5)
- **Decision**: Structure `monitor.css` with `@layer tokens, base, layout, components, views, utilities;` and consolidate all repeated media queries and duplicate selectors into a single authoritative definition per component.
- **Rationale**: `monitor.css` had grown via three chronological override blocks (lines 1–273, 275–368, 375–763), causing accidental leakage (e.g., global `button { min-height: 40px }` inflating `.alloc-tag .alloc-detach` to 40px) and conflicting `@media (max-width: 730px)` rules. Cascade layers give predictable precedence without BEM bloat or `!important`.
- **Alternative considered**: Appending a fourth override block at the bottom of `monitor.css`. Rejected because it would compound specificity debt and leave contradictory rules behind.

### 2. Root-Relative Typography & OS Text Scale (`respect-os-text-scale.md`, `typography.md`, `improve-text-layout-and-legibility.md`)
- **Decision**: Add `<meta name="text-scale" content="scale">` in `index.html`, remove `font: 14px/1.6` from `:root`, set `body { font-family: var(--font-sans); font-size: var(--text-body); line-height: 1.55; }` where `--text-body: 0.875rem`, and define all font sizes in `rem` tokens. Use `clamp(1.5rem, 1.15rem + 1.1vw, 2.25rem)` for `h1` (max/min ratio `1.5 <= 2.5`), targeted `text-wrap: balance` on headings/headers, and `text-wrap: pretty` on `<p>`.
- **Rationale**: At default 16px root, `0.875rem` renders identically at 14px while respecting OS Dynamic Type / Font Size preferences and WCAG 1.4.4 zoom.
- **Alternative considered**: Keeping `14px` on `:root`. Rejected because it violates `modern-web-guidance` `respect-os-text-scale.md` and blocks OS text scaling.

### 3. Unified Native Form Controls & Toggle Pressed States (`forms.md`, `brand-consistent-forms.md`, `toolbar.md`, `css.md` §3)
- **Decision**: Include `select` in `button, input, select, textarea { font: inherit; }`, apply `accent-color: var(--accent-deep)` globally on `body`, style native inputs/selects uniformly via shared tokens, gate hover effects with `:not(:disabled, [aria-disabled="true"])`, and give `.control[aria-pressed="true"]` a consistent cobalt active style (`--accent-bg`, `--accent-border`, `--accent-deep`).
- **Rationale**: Eliminates raw browser-default `<select>` / `<input>` widgets in Schedule, Alerts, Trend Source, and Allocation Dock while making toggle state immediately readable across all refactored pages without inventing custom JS widgets.

### 4. Uniform Inline SVG Navigation Icons (`icons.md`)
- **Decision**: Replace mixed CSS-box / ASCII / Unicode characters (`overview-icon`, `!`, `▦`, `⬚`, `≡`) in `#rail-links` with 18×18px inline `<svg viewBox="0 0 24 24" aria-hidden="true">` icons using `stroke="currentColor"` and `stroke-width="1.75"`, matching `.machine-icon`.
- **Rationale**: Guarantees pixel-aligned icons across expanded rail, collapsed rail, narrow 5-column mobile bar, and `forced-colors` mode without external icon fonts or assets.

### 5. Flush Panel Chrome & Component Refinements Across Refactored Views (`card.md`, `responsive-table.md`, `dialog.md`)
- **Decision**:
  - Give `.panel` consistent `16px` (`--radius-xl`) chrome and flush `.panel-head` dividers; remove double padding on `.panel.resource-panel` by separating `.panel-head` from padded body/table regions.
  - Fix Schedule mobile `<caption>` with `.sr-only` so it stays screen-reader accessible without collapsing into a vertical 1-char column.
  - Fix Allocation `.alloc-tag .alloc-detach` to use compact `24×24px` sizing inside sleek rounded pills (and `44×44px` on `pointer: coarse`), give `.allocation-card` a clean integrated header instead of a boxed button inside a box, convert the right-dock pool switcher to `.seg`, align canvas container corners to `16px`, and make mobile `.allocation-draft` flow cleanly at the bottom without covering room cards.
  - Upgrade Resource Management's Machines tab to structured full-width rows displaying machine icon, name, address, status pill, and Configure action while keeping `[data-host]` and `[data-manage-machine]` intact.
  - Upgrade Alert Center with styled filter controls, semantic status pills, selected-row highlight (`aria-current="true"`), and structured `#alert-detail` card header + tabular metadata.
  - Refine `#machine-dialog` width (`540px`), uniform `44px` select height, inset `#managed-ssh-fields` card, spaced `#registration-user` section, `.dialog-actions` divider, and `aria-labelledby` on `allocationDialog()`.

### 6. Project Documentation & Future-Component Guardrails
- **Decision**: Publish `docs/frontend-design-system.md` as the single standing reference for Wattline's frontend design tokens, CSS layers, component anatomy, accessibility baselines, verified test invariants, and new-component checklist; add concise pointers and hard constraints to `AGENTS.md` (first file read by repo agents), `openspec/config.yaml` (auto-injected into every OpenSpec `propose`/`apply` run), `README.md`, and `docs/frontend-redesign.md`.
- **Rationale**: Recording design rationale only in a historical redesign note (`docs/frontend-redesign.md`) failed to prevent drift across subsequent v4.1 refactors because agents and maintainers consult `AGENTS.md`, `README.md`, and `openspec/config.yaml` first. Co-locating a short enforceable rule block in those entry points and linking to one detailed specification doc keeps maintenance lightweight while preventing future divergence.

## Risks / Trade-offs

- **[Risk] Changing CSS selectors or colors breaks exact assertions in existing Playwright smoke suites** → Mitigation: Audited every `getComputedStyle`, `to_have_css`, `bounding_box`, and canvas stroke assertion in `tools/*.py` upfront; preserve exact verified tokens (`#101f35`, `#c3cee0`, `#6bd4ad`, `#ffc66f`, `#fa9b8b`, `#ffffff`, `#e9f0ec`, `#aebcce`, `#496781`) and re-run all three browser suites after every major change.
- **[Risk] Switching from `:root { font: 14px }` to `rem` tokens subtly shifts line wrapping on 320px / 731px / 975px boundary widths** → Mitigation: Map `rem` tokens cleanly to exact 16px-root equivalents (`0.875rem = 14px`, `0.8125rem = 13px`, `0.75rem = 12px`) and run the full viewport sweep (320px through 1440px, including 514/515/516, 729/730/731/732, 759/760/761, 974/975/976/977) in both `zh-CN` and `en`.
- **[Risk] Compacting `.alloc-tag .alloc-detach` reduces touch target size on touch devices** → Mitigation: Keep `min-block-size: 24px; min-inline-size: 24px` on fine-pointer desktop (WCAG 2.5.8) and keep mobile editing on `<960px` using the `>=44px` `.allocation-mobile` cards and `#allocation-edit-dialog` (plus `@media (pointer: coarse)` target sizing).
