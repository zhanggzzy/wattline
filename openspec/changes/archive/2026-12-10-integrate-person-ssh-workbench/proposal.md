# Proposal

## Why

AN-380's accepted SSH provisioning candidate and the current main workbench both changed Monitor initialization and the People entry. Integrating must preserve the reviewed SSH behavior and main's independent People page.

AN-389 found that the integration candidate drops Linux source observations whenever the inherited idle-memory tolerance differs from the stored machine value. This also blocks otherwise eligible SSH targets and leaves machine groups stale. AN-392 corrects this before integration.

## What Changes

Reconcile initialization and move the candidate's per-person SSH history/count entry onto main's existing People page. Keep the existing directory dialog as an additional entry. Verify both branches' behavior together, independently review the merge result, and fast-forward remote main only after verification.

Restore source observation, grant projection and persistence under global, room and cluster overrides. Reject in-flight results from superseded registrations. Verify the first sample, scope changes and boot changes using real Monitor observation with a synthetic collector. No change to SSH authorization rules.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The reviewed `person-ssh-provisioning` and current workbench and `machine-registry` specs already cover positive host evidence and evidence-based grouping. No requirement change is needed.

## Impact

Monitor, grant observation integration and People UI glue plus synthetic coverage. No new API, dependency, migration or deployment change beyond the reviewed candidate.
