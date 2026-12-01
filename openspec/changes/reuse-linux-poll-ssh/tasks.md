# Tasks

## 1. Implementation

- [x] 1.1 Add and document the instance-wide default-on Linux policy and wire private, bounded OpenSSH transport reuse into scheduled sampling. Verify eligibility, subprocess options and lifecycle through targeted tests.
- [x] 1.2 Verify three complete scheduled samples over one transport from an old configuration with an isolated Linux sshd. Exercise separate connections with explicit opt-out, reconnect, trust rejection and sampler cleanup. Preserve a runnable fixture and record outputs.

## 2. Verification and handoff

- [x] 2.1 Run the Wattline suite, OpenSpec strict and Git diff checks. Record the actual baseline, evidence and remaining limits for patch-based handoff. [Verification](verification.md)
- [x] 2.2 Complete independent AN-257 review and record its result. [Verification](verification.md#independent-review)
- [ ] 2.3 Integrate the reviewed change and verify the resulting main SHA when authorized.

## Workflow follow-up

- Keep the change active for independent review. Sync and archive only after the repository review requirements are met.
