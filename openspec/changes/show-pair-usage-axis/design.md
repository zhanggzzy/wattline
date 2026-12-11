## Context

The approved AN-406 preview has separate assignment and key-delivery lanes, date ticks, and an exact event list. In the baseline, `ssh_grants.py` emits only dated events. Pairing by adjacency would invent intervals when spans overlap, when a start is unknown, or when a cursor splits matching events.

## Goals / Non-Goals

Reuse the presentation conventions from `schedule.js` and the schedule CSS, while leaving Usage Schedule itself alone. Keep the existing pair selection, evidence rule, permissions, save flows, and release semantics. No runtime dependencies or new top-level view.

## Decisions

- Include identity and nullable bounds of the originating span with its dated endpoints, taken from the same read snapshot. Return whether an undated open span exists without assigning it a date.
- The plotting window is based on loaded dated events. A known bound outside it is clipped visibly; an unknown start is never drawn as elapsed time. A dashed open end means “no release recorded”, not “released at the edge”. Separate overlapping spans into sublanes. Group writes only at exactly identical recorded times.
- Render one HTML date axis for both lanes. Keep the newest-first `ol` of exact times available at every width and the only presentation at narrow sizes or scaled text when the chart no longer fits. Use browser-local times, as in the existing pair list, and identify the zone.
- Keep the native modal, heading focus, Escape and invoker focus return. Keep controls in-flow. Keep the cursor intact on a failed older read, and expose retries and loading in status text. Use the shared blue-slate palette and no animation.

## Risks / Trade-offs

Dense times can be too close to read from the proportional overview. The visible ordered list carries all exact times and repeated writes without fabricated spacing. Loaded windows are explicitly marked when there are older records; unknown or out-of-range intervals can't imply absence.
