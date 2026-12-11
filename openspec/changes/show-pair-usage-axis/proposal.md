## Why

AN-417 follows AN-406's approved preview. The dated event list is precise but doesn't show at a glance how long an assignment lasted or whether a later assignment generated another write.

## What Changes

- Show two lanes on a shared horizontal date scale from either “used” list. Assignment spans end at the recorded release and public-key writes stay point events.
- Keep a paginated, dated, semantic history in the same read-only modal, including at narrow widths and increased text size. Distinguish incomplete history, loading, empty results and failure.
- Document the actual related UI and its design-system and browser verification.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `person-ssh-provisioning`: show the same read-only pair history as a proportional timeline plus the existing dated list.

## Impact

The timeline read response gains additive span metadata so overlapping intervals and paginated endpoints can be linked without guessing. No change to storage, cursor ordering, authorization, dispatch, retries, deduplication, assignment saves or existing schedule layout. Baseline is AN-406 reviewed commit `ef63f1f6da9f97fc8cff3d2a0afbea55b1a6505c`.
