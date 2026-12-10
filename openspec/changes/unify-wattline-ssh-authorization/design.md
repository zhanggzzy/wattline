## Context

The baseline has a persistent managed collection Ed25519 pair and a separate grant identity. Managed and external Linux collection already send the complete probe as a Python command, including the identity-only and reusable-session variants.

## Goals / Non-Goals

Support both functions on one vetted Linux endpoint without a second key or a forced command that interprets client-supplied code. Preserve existing collection-only setup, grant gates, storage, authority reconciliation and person login. Do not change enrollment, add Windows grants, or push or deploy the candidate.

## Decisions

- Use the instance-managed Ed25519 key for fresh grant and read-back connections, preserving exact host and account binding and ignoring SSH config, agents, multiplexing and password auth. Keep the existing dedicated-key file checks and staging. Leave external collection behavior intact. When opting an external Linux source into both capabilities, point its scoped SSH alias at this same platform identity and host pin rather than keeping another Wattline authorization.
- Install one root-managed forced entry with OpenSSH restrictions. Match the existing probe command byte-for-byte against the root-installed probe and allow only its known modes (including a bounded session deadline). Run the installed probe directly. Validate both one-shot and session payloads as SSH monitoring and pin filesystem inputs on the server. Never evaluate the received command or let it select files, executables or additional arguments. This allows unchanged collection clients and existing registry rows to work without negotiating fallback or adding a collection-mode migration.
- The combined restricted endpoint has no feature parameter. Legacy collection-only setups keep their existing command and are not automatically reconfigured. Verify the endpoint with a pinned read-only request before storing target trust. Forgetting a verified endpoint invalidates the binding locally and never sends a remote revocation.
- Remove both feature switches and keep trusted management access as an authorization boundary: loopback peer and authority on a plain local instance, or the existing authenticated Basic or private Tailnet entry. The ordinary unauthenticated network dashboard remains available but cannot send access-management requests.
- Ignore legacy config-file fields with a warning. In the database migration invalidate old previews and suspend old target verification until reverified; startup settles sending attempts as possible residue and cancels now-invalid queued work. Existing person grants and evidence remain unchanged.

## Risks / Trade-offs

- A leaked managed private key can exercise both operations on a combined target even outside the app. To return to collection only, replace the server-side endpoint with an operator-approved collection-only configuration. Existing collection-only shell authorizations retain their pre-upgrade access level and are not restricted automatically.
- Exact command matching means a controller with changed probe bytes needs the corresponding target package. The old and new packages can interoperate if those bytes match. A mismatch fails closed. Root controls package, forced command, authorized files, shell/rc/environment and SSH policy.

## Migration Plan

Pause new confirmations and let active dispatches settle. Preserve app state and identify both legacy remote keys by fingerprint. In an operator-controlled session, install the matching endpoint and replace the old layout with one restricted line for the shared key, manually removing only the old platform lines after verifying the exact diff. Keep all people and unrelated entries. Test collection first, remove the deprecated local fields, then reverify the target. Rollback requires operator restoration of the original config, pre-upgrade database and SSH authorization layout. Neither deployment nor rollback removes granted person keys.
