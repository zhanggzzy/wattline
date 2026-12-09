# Docker Compose integration closeout

AN-308, 2026-12-09 (Asia/Shanghai).

- Baseline `139938f35bc0a0d348f309381e80e6cf979ae6b4`; AN-352 candidate
  `6385d213887cab1eb6c75af9df7ca522e7660d89`. AN-351 Reviewer-DeepSeek
  (DeepSeek Flash) independently passed that candidate.
- Independent review used an isolated Colima Linux arm64 guest. It rebuilt
  the image without cache, reproduced the README startup, checked health,
  loopback-only listening, private request guards, Basic auth, read-only SSH
  and config mounts, persistence of SQLite/WAL and cold files after container
  replacement, and restoration of a stopped-state backup. It also verified
  the build-context exclusions with synthetic files. The test project was
  cleaned up.
- Mika re-ran both Compose config checks, `sh -n` on the smoke script,
  `py_compile` on the health probe, `node --check` on monitor.js, and the full
  pytest suite (140 passed and one existing deprecation warning). The README
  local curl now explicitly bypasses proxy environment variables, verified
  against a synthetic loopback listener. This was the only README adjustment;
  the independently reviewed deployment and runtime files are unchanged.
- Added both reviewed requirements to the canonical server-access spec without
  replacing existing requirements. OpenSpec 1.14.2 strict validation passed
  18/18 before archive and 17/17 after archive. To re-run the Compose smoke
  check now, use
  `sh openspec/changes/archive/2026-12-09-add-docker-compose-deployment/verify-compose.sh`
  from a checkout on the Linux Docker host.
- Docker Desktop, native Linux amd64, real Tailnet admission, real SSH and
  Feishu, actual cross-version upgrades, and import from a self-managed
  deployment were not tested. No user instance was deployed or upgraded.
  The potential future subpackage allowlist expansion and the minimum
  Compose version wording were nonblocking review suggestions, not changes.
