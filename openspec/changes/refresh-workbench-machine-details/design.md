# Design

## Context

The resource shell restores routes from the URL and renders from snapshot state. The directory editor already reconciles successful mutations locally and bumps the snapshot revision, but closing it only repaints an open assignee picker, leaving the backing list stale. Host measurements come from identity-verified per-source observations, and canonical machine views can project multiple sources.

## Goals / Non-Goals

- Preserve operator focus, localized responsive layout, and the existing design system.
- Add useful live detail without changing login/collection authentication, historical formats, or deployment.
- Avoid extrapolating host identity, hardware capacity or rates from containers and partial evidence.

## Decisions

- Keep the native directory editor shared with assignment controls. Add a first-level #people route and repaint the backing view only on successful mutations when the dialog closes. Preserve optimistic snapshot revision handling and avoid refetching for an unsaved edit.
- Balance the detach column with an equal empty column on the opposite side of the label and account for the thicker task border. Both columns use the same zoom-aware target size. Unlike centering the text inside its old flex item, this centers actual text against the outer label without overlapping the button. Chromium checks each rendered text line with DOM Range bounds, preserving vertical alignment and wrapping.
- Keep the alias as secondary context when a measured hostname exists. Do not reuse that hostname for routing. Prefer optional unprivileged Linux sysfs or Windows CIM model fields, falling back to a single-line registration field validated through the existing settings path and omitted safely by older clients. Do not report the monitor container's model as the mounted target's.
- Present logical CPU count/architecture, discrete resource sections and existing GPU drilldown rather than a second indistinguishable aggregate table. Derive observed GPU models/count/VRAM from visible inventory, showing total only for complete, expected-count-consistent inventory with all sizes available. Preserve explicit CPU and memory observation scope.
- Read byte counters from the host network view on Linux under the existing system check. Read the namespace link via `os.readlink`, available on Python 3.8 unlike `Path.readlink`. If the link is unreadable, omit usable network data and keep collecting the other metrics. Compare monotonic timestamps and per-interface counts only for one source/boot with identical observed interfaces and nondecreasing counters within the freshness window. Use rates per interface, not a link total or percentage. Keep only transient baseline state, leaving cumulative counters and new network data out of history. No additional SSH command round trip, interface configuration, or package dependency.
- Keep the package metadata in pyproject.toml as the single release source. Read the project file directly in a source checkout and its built distribution metadata in a wheel installation. Expose the same value in the API, workbench, and CLI. A set of compatible improvements advances 0.1.0 to 0.2.0.

## Risks / Trade-offs

- Stacked Linux links can count the same traffic on multiple interfaces. Display separate rows and explain their scope.
- Mounted proc or SSH restrictions can obscure network or system metadata. Fail closed and present unavailable values instead of a host claim.
- Existing clients can still read SSH evidence and all previous snapshot fields. Keep historical write schemas unchanged and keep machine description optional.
- Windows network counters are not added in this Linux observation change, and container network counters are deliberately not substituted for hosts.

## Migration Plan

No data migration, runtime permission change or release operation. Restarting a future upgraded product starts rate baselines anew. Older settings documents omit the optional description safely. A downgrade after writing the new setting needs the pre-upgrade settings backup because the previous reader rejects unknown fields.
