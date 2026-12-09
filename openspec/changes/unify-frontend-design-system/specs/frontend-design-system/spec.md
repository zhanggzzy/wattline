# frontend-design-system Specification

## Purpose

Defines Wattline's unified site-wide frontend design system, layered CSS architecture, root-relative typography, accessible native controls, and cross-view component consistency grounded in Google Chrome's `modern-web-guidance` v1.0.4.

## ADDED Requirements

### Requirement: Single-source design tokens and layered CSS architecture

Wattline's stylesheet SHALL organize styles in explicit CSS cascade layers (`@layer tokens, base, layout, components, views, utilities`) backed by semantic blue-slate surface, border, text, status, and geometry custom properties on `:root`, without legacy green-theme residue or competing append-only rule redefinitions.

#### Scenario: Unified palette across workbench surfaces
- **WHEN** an operator views the overview, machine details, alert center, usage schedule, allocation canvas, resource management, or `nvidia-smi` raw sample block
- **THEN** topbar language selector, chart tooltips, raw sample code blocks, scope notices, neutral status pills, and panel borders all derive from the shared blue-slate token system with no green-tinted surface or border overrides, while preserving the dark `#101f35` sidebar, monochrome `#c3cee0` sidebar silhouettes, and non-green neutral idle GPU state.

### Requirement: Operating-system text scaling and relative typography

The document SHALL opt into operating-system text scaling via `<meta name="text-scale" content="scale">`, SHALL avoid locking `:root` or `html` to a fixed pixel `font-size`, and SHALL express text sizes in `rem` tokens with fluid display headings keeping the maximum size at or below 2.5 times the minimum.

#### Scenario: Text scales cleanly without clipping
- **WHEN** the page loads with a changed root font scale (including 200% / 32px root size at an 850 CSS px viewport with expanded sidebar) or narrow 320 CSS px viewport
- **THEN** headings wrap cleanly without overflow, body descriptions and interactive text controls size from content via `min-block-size` rather than fixed clipping heights, `rem`-based multi-column views (such as Usage Schedule) switch to stacked semantic cards via scalable `@container` breakpoints rather than clipping content behind `overflow: hidden`, and document horizontal scroll width does not exceed the viewport width.

### Requirement: Uniform native controls, brand accent, and interactive states

All interactive form controls (`input`, `select`, `textarea`, `button`) across every view and modal dialog SHALL inherit document typography, share consistent border/radius/focus styling, apply the brand `accent-color` globally to native checkboxes and progress indicators, restrict hover styling to enabled controls, and expose a clear visual active state for pressed toggle controls (`aria-pressed="true"`).

#### Scenario: Schedule, alert, and allocation controls match the workbench system
- **WHEN** an operator opens Usage Schedule, Alert Center, Allocation Canvas, or Machine/Group/Global dialogs
- **THEN** every `<select>`, `<input>`, and `<button>` renders with unified workbench border, radius, and padding rather than unstyled browser defaults, disabled controls do not change on hover, and active toggle buttons (such as list mode, layout-only lock, link visibility, and pool tabs) show a distinct pressed visual state.

### Requirement: Consistent shell navigation icons, page headers, and panel chrome

Global sidebar navigation entries SHALL use uniform monochrome inline `<svg aria-hidden="true">` icons matching the stroke language of machine silhouettes. Top-level pages SHALL present consistent `.page-title` headers, and panels SHALL use flush `.panel-head` headers without double-inset padding or unstyled browser-default heading sizes.

#### Scenario: Cross-view visual continuity across desktop and mobile
- **WHEN** an operator navigates among Overview, Alert Center, Usage Schedule, Allocation Canvas, Resource Management, and Machine Detail on 1440 CSS px desktop and 390 CSS px mobile viewports
- **THEN** all five sidebar navigation entries align cleanly in expanded, collapsed, and mobile layouts, localized `.eyebrow` headers use bilingual locale keys rather than hardcoded English in Chinese UI, panel headings share the same scale and full-width divider geometry, and Resource Management machines use structured rows rather than jagged button pairs.

### Requirement: Accessible, non-overlapping refactored views and dialogs

Refactored views and native `<dialog>` overlays SHALL maintain readable spacing, non-overlapping layouts, WCAG-compliant target sizes, accessible naming, and complete `forced-colors: active` / `prefers-contrast: more` / `prefers-reduced-motion: reduce` support.

#### Scenario: Narrow Usage Schedule caption and mobile Allocation Canvas layout
- **WHEN** an operator views Usage Schedule or Allocation Canvas at 390 CSS px or 320 CSS px
- **THEN** the Usage Schedule semantic table caption remains screen-reader accessible without rendering as a vertical single-character column, and the Allocation Canvas draft bar does not obscure room cards while mobile controls retain at least 44×44 CSS px targets.

#### Scenario: Allocation Canvas tags, touch targets, forced-colors states, and native dialog accessibility
- **WHEN** an operator inspects machine cards on the desktop Allocation Canvas, switches to narrow mobile or coarse-pointer touch input (including zooming out the canvas stage), enables `forced-colors: active` and moves keyboard focus on and off active Alert Center or Allocation Canvas controls, or opens machine/allocation dialogs
- **THEN** detachable cluster, assignee, and task tags remain compact on fine-pointer desktop (not stretched to 40px by global button rules) while keeping `>= 24×24 CSS px` detach targets, narrow mobile (`<= 959px`) and `pointer: coarse` controls (including dock toolbar actions and zoomed stage tag detach buttons across the 60%–140% zoom range) maintain `>= 44×44 CSS px` rendered touch targets, active Alert Center rows (`.alert-row-selected` / `[aria-current="true"]`) and pressed segmented pool tabs (`.seg button[aria-pressed="true"]`) retain visible `Highlight` borders when unfocused AND display a distinct outer `:focus-visible` ring (`3px solid CanvasText`, `outline-offset: 3px`) when keyboard-focused, Managed SSH and assignee pickers inside `#machine-dialog` are visually grouped with uniform 44px field heights, and dynamically created allocation dialogs reference their heading via `aria-labelledby`.

### Requirement: Documented design-system constraints in repository entry points

Repository documentation SHALL maintain a standing frontend design-system guide (`docs/frontend-design-system.md`) covering CSS layer placement, token usage, typography/text-scale rules, native form and toggle states, iconography, panel/dialog anatomy, accessibility modes, and verified invariants, and SHALL reference these constraints from `AGENTS.md`, `README.md`, and `openspec/config.yaml` so subsequent frontend additions remain consistent.

#### Scenario: A maintainer or agent adds a new frontend view or component
- **WHEN** a contributor starts a new frontend change by reading `AGENTS.md`, `README.md`, and `openspec/config.yaml`
- **THEN** the mandatory frontend design-system constraints and standing guide `docs/frontend-design-system.md` are immediately discoverable before editing stylesheets or templates.
