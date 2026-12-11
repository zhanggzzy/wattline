## 1. Dispatch and history

- [x] 1.1 Wire trusted saves to durable dispatch and remove preview/confirm. Verify atomicity, target identity, both endpoints, concurrent edits, failure, re-addition, removal and migration.
- [x] 1.2 Provide symmetric evidenced history and a separate per-attempt ledger. Verify multiple keys aggregate and non-writes do not count.

## 2. Product surfaces

- [x] 2.1 Connect the real save actions and key editors and document the new workflow. Verify both editors, both saves, history, failure messaging and absence of preview in Chromium.

- [x] 2.2 Show latest delivery and release and add the shared read-only timeline. Verify two assignments, one release and one delivery from both views, stable IDs, pagination and unknown historical dates.

## 3. Delivery

- [x] 3.1 Run the complete regression and strict checks and the isolated single-key OpenSSH fixture. Record evidence and prepare the local candidate.
- [x] 3.2 Independent review via AN-414. See [review and closeout](review-closeout.md).

## Workflow follow-up

- Sync and archive only after the independent review.
