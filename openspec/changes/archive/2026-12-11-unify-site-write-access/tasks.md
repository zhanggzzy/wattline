## 1. Unified write model

- [x] 1.1 Remove SSH-specific admission from API and compute-assignment dispatch, preserve site and target checks, and cover direct HTTP and configured site boundaries with API tests.
- [x] 1.2 Remove the read-only UI branches and stale copy, update active docs, and exercise both assignment entry points and key/target editing in a synthetic non-loopback HTTP browser session.

## 2. Verification and handoff

- [x] 2.1 Run the full tests, four browser suites, isolated OpenSSH and strict validation, then record baseline/candidate evidence and hand off the local change.
- [x] 2.2 Independent reviewer verifies the candidate before coordination syncs and archives the change. See [review and closeout](review-closeout.md).
