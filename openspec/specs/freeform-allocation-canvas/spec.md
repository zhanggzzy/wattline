# freeform-allocation-canvas Specification

## Purpose

Provides an interactive 2D spatial canvas for organizing rooms, overlapping cross-room logical clusters, canonical machines, people, and committed lightweight task notes while sharing one authoritative transactional backend with forms.

## Requirements

### Requirement: Freeform spatial containers and canonical machine uniqueness

The `#allocate` view SHALL render a freeform 2D spatial canvas where solid-border room frames (`0..1`, mutually non-overlapping), dashed-border logical cluster frames (`0..M`, allowed to span rooms and overlap each other), canonical machine cards, draggable people tokens, and draggable lightweight task notes are directly manipulable, and every verified machine SHALL appear at most once on the canvas. Canvas tools and the people/task pool SHALL reside together in a unified right dock.

#### Scenario: Machine inside overlapping cross-room logical clusters
- **WHEN** a machine belongs to two overlapping dashed logical cluster frames spanning different solid room frames
- **THEN** the machine appears once on the canvas, displays both cluster tags, and counts once in each cluster and overview total

### Requirement: Committed lightweight task notes decoupled from assignees and execution

M3 SHALL deliver lightweight operator-authored task notes (`work_tasks`, `resource_tasks`) draggable onto machines and editable via keyboard, inspector, and narrow forms. Task notes SHALL NOT modify assignees or `Shared`, SHALL NOT alter `#schedule` registration spans, SHALL NOT appear in Feishu replies, and SHALL NOT trigger scheduling, SSH, or permission roles.

#### Scenario: Drag a task note with reference contact onto a machine
- **WHEN** an operator drags a task note referencing person A onto a machine assigned to person B (or unassigned) and saves the batch draft
- **THEN** the task note persists on the machine, the machine's assignees remain unchanged (person A is not added), `#schedule` registration spans remain unchanged, and no remote command or job scheduler is triggered

#### Scenario: Detach a task note or delete its reference contact
- **WHEN** an operator removes a task note from a machine or deletes an unused directory person referenced only as a task note's display contact
- **THEN** the machine's assignees and `#schedule` history remain untouched, and deleting the unused person clears only the display-only `owner_person_id` reference

### Requirement: Explicit separation of layout movement and business relation changes

Moving or resizing frames, dragging within the same container, using layout-only lock mode, or nudging with arrow keys SHALL update only local coordinates with zero draft or audit side effects. Dropping a machine onto overlapping cluster frames in relation mode SHALL open an in-place disambiguation popover, and invalid person or task drops SHALL reject with zero side effects.

#### Scenario: Drop machine into overlapping dashed cluster frames
- **WHEN** an operator drags a machine into an area covered by two overlapping dashed cluster frames in relation mode
- **THEN** an in-place confirmation popover lets the operator choose target room/clusters, apply layout-only positioning, or cancel back to the original coordinates

#### Scenario: Drop person or task onto room background
- **WHEN** an operator drags a person token or task note onto a room frame background or empty canvas
- **THEN** the drop is rejected with visual feedback, the token returns, and no business draft or history entry is created

### Requirement: Per-resource optimistic concurrency on batch allocation save

`POST /api/allocations/batch` SHALL validate `expected_resource_revision` per affected resource inside a single SQLite transaction that writes `resource_change_log` (and M2 `resource_assignment_spans` strictly for assignee/shared changes). Unrelated edits SHALL NOT block saving, whereas concurrent or ABA edits on any resource in the batch SHALL atomically roll back with HTTP 409 and field-level conflict details.

#### Scenario: Unrelated resource modified concurrently vs same resource modified concurrently
- **WHEN** another operator modifies an unrelated machine while a batch draft targets a different machine, and later modifies a machine included in the draft (including ABA)
- **THEN** the first batch save succeeds with HTTP 200 and updates M2 history, while the second rolls back atomically with HTTP 409 conflict details

### Requirement: Keyboard business reachability, selection sync, and narrow-screen equivalents

All key allocation business tasks SHALL be keyboard-completable via `Tab`, `Enter`/`Space` selection across canvas items and right-dock pools (preserving focus), the `M` modal, inspector, and `Cmd/Ctrl+Z`. Arrow keys SHALL nudge focused/selected layout coordinates with zero business draft; pointer pan/resize stay non-business layout actions. Narrow screens (`< 960 CSS px`) SHALL provide `>= 44x44 CSS px` equivalent forms.

#### Scenario: Select pool item, edit machine, and nudge layout with keyboard only
- **WHEN** an operator focuses a person or task in the right-dock pool and presses `Enter` or `Space`, focuses a machine and presses `Enter` then `ArrowRight` (layout nudge), and presses `M` to edit room, clusters, assignees, and task notes
- **THEN** the pool item selects and highlights associated machines while preserving focus, `ArrowRight` shifts only coordinates with zero business draft, and `M` enters the draft stack and returns focus to the machine on close

#### Scenario: Nudge a room frame with keyboard and respect layout boundaries
- **WHEN** an operator focuses a solid room header, presses `Enter` and an arrow key, and later uses zoom or auto-layout buttons via keyboard
- **THEN** the room and its member machines shift coordinates with collision protection and zero business draft, while freehand stage panning and corner resizing stay clearly scoped as non-business visual layout gestures

### Requirement: Centered assignment and task labels

Machine cards on the allocation canvas SHALL horizontally center the actual person and task label text within each label's outer border and vertically center it relative to the existing remove control without reducing interactive target sizes.

#### Scenario: Labels with remove controls
- **WHEN** the operator views a card with assigned people and tasks
- **THEN** at 1440px and 1024px in the desktop browser check, each rendered text line's horizontal center is within 1 CSS px of its label's outer center and the text block's vertical center is within 1 CSS px of the corresponding remove control
- **AND** long text wraps without overlapping the remove control, which remains usable with the existing touch and zoom sizes
