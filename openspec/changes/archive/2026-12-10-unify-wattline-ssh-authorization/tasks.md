## 1. Shared platform identity and remote entry

- [x] 1.1 Use the managed key for grant and read-back. Remove both feature switches, verify targets using pinned read-only access, and test trusted management access, ordinary saves and legacy startup, including migration documentation and updated UI.
- [x] 1.2 Install a restricted remote dispatcher for collection and grants. Document target setup and exercise the dispatcher, original monitoring-only layout, rejection of unsupported targets, and real collection, preview, confirmation, read-back and personal login from one platform entry in the loopback-only OpenSSH fixture.

## 2. Verification and handoff

- [x] 2.1 Run focused and full tests, real isolated OpenSSH, strict validation and diff checks. Record commands and limitations and prepare the local Git bundle handoff. See [verification.md](verification.md).
- [x] 2.2 Obtain independent AN-407 approval before integration or archive. See [review and closeout](review-closeout.md).
