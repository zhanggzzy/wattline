# Tasks

## 1. Package and document Compose

- [x] 1.1 Add the image, allowlisted build context, health probe, Compose files and blank config. Render both Compose variants, build the image, and verify the runtime user, package, and SSH client.
- [x] 1.2 Document first start, private access, SSH, and offline upgrade/restore in README and link the private deployment guide. Exercise the documented command sequence with synthetic state.

## 2. Integration and review

- [x] 2.1 Verify isolated startup, loopback-only access, the unchanged private request guards, persistence and cleanup. Run repository tests and strict/diff checks, and record evidence and limits in `verification.md`.
- [x] 2.2 Independently review the exact candidate and verification evidence in AN-351. Reviewer-DeepSeek passed candidate `6385d213887cab1eb6c75af9df7ca522e7660d89`.

## Workflow follow-up

- Sync applicable specs and archive only after a passing independent review. Mika handles main integration and remote SHA verification; do not deploy an instance in this workflow.
