# Proposal

## Why

AN-380's accepted SSH provisioning candidate and the current main workbench both changed Monitor initialization and the People entry. Integrating must preserve the reviewed SSH behavior and main's independent People page.

## What Changes

Reconcile initialization and move the candidate's per-person SSH history/count entry onto main's existing People page. Keep the existing directory dialog as an additional entry. Verify both branches' behavior together, independently review the merge result, and fast-forward remote main only after verification.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The reviewed person-ssh-provisioning and current workbench specs already cover this behavior.

## Impact

Monitor and People UI glue plus synthetic browser coverage. No new API, dependency, migration or deployment change beyond the reviewed candidate.
