## MODIFIED Requirements

### Requirement: Explicit host-source target binding

Only a current primary Linux SSH compute source with positive host-scope observations SHALL qualify. A binding SHALL pin its endpoint, non-privileged account and host public key to a durable registration generation. The server SHALL verify the pinned restricted entry with the shared key without sending any person key. The client SHALL NOT assert verification.

#### Scenario: Projection or endpoint changes
- **WHEN** source membership, primary source, host eligibility or binding changes
- **THEN** old previews and queued attempts cannot write, even if the previous values return
- **AND** no binding is migrated to a new primary or registration; ordinary metric refreshes cause no invalidation
- **AND** conflicting active endpoints or multiple effective bindings block writes; replacing an endpoint retains the old slot

#### Scenario: Unverified or unsupported target
- **WHEN** a source is ineligible, lacks trusted target information, or the restricted helper cannot prove access with exactly one shared platform authorization in its checked files
- **THEN** verification or grant preview is denied without a person-key write

#### Scenario: Save target details
- **WHEN** a trusted operator saves the endpoint and independently obtained host public key
- **THEN** Wattline checks the pinned host and restricted entry before recording the binding
- **AND** the form and API require no verification flag and the check does not write a person key

### Requirement: Default provisioning on trusted instances

Provisioning SHALL be available without an instance or target feature switch. Management writes SHALL require the existing Host, Origin and JSON boundary and a trusted local or authenticated management entry. Remote dispatch SHALL also require a verified eligible target, exact preview and explicit confirmation.

#### Scenario: Ordinary saves and untrusted entry
- **WHEN** an operator makes ordinary assignment, canvas or enrollment changes
- **THEN** the existing workflow continues without sending keys
- **WHEN** an unauthenticated remote client uses the ordinary HTTP dashboard
- **THEN** remote authorization management writes are denied

#### Scenario: First preview with managed SSH trust
- **WHEN** a trusted operator requests an explicit preview on an eligible machine with no binding and existing matching managed SSH host trust
- **THEN** Wattline uses that endpoint and host pin to check the restricted entry and build the preview
- **AND** the operator does not repeat setup or send a key before confirming the preview

## REMOVED Requirements

### Requirement: No delivery when upgrading from separate provisioning credentials

**Reason**: No production instance runs the separate-credential implementation. Obsolete options, database structures and probe commands are not supported.
**Migration**: Use the current single-key configuration and matching packages. No compatibility bridge or automatic cleanup of user data or remote authorization is provided.
