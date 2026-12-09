#!/usr/bin/env bash
# Run from the repository root. The first image is the just-built Wattline
# candidate. The optional second image supplies cached Debian 12 sshd tools.
set -euo pipefail
candidate="${1:?pass the local Wattline candidate image}"
sshd_base="${2:-$candidate}"
fixture="$PWD/tests/fixtures/managed_ssh_container.py"
example="$PWD/docs/examples/config.compose.example.json"
fixture_image="wattline-managed-ssh-fixture:run-$$"

docker build -f - --tag "$fixture_image" \
  --build-arg "CANDIDATE=$candidate" --build-arg "SSHD_BASE=$sshd_base" . <<'IMAGE'
ARG CANDIDATE=wattline-managed-candidate:local
ARG SSHD_BASE=wattline-managed-candidate:local
FROM ${CANDIDATE} AS candidate
FROM ${SSHD_BASE}
USER root
RUN if ! test -x /usr/sbin/sshd || ! command -v setpriv >/dev/null; then \
      apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends openssh-server util-linux; \
    fi && if ! getent passwd 10001; then \
      groupadd -g 10001 wattline && useradd -u 10001 -g 10001 -d /home/wattline wattline; \
    fi
COPY --from=candidate /usr/local/bin/wattline-ssh-askpass /usr/local/bin/
COPY --from=candidate /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
IMAGE

external=$(docker volume create)
data=''
cleanup() {
  if [ -n "$data" ]; then docker volume rm "$data" >/dev/null; fi
  docker volume rm "$external" >/dev/null
}
trap cleanup EXIT
data=$(docker volume create)

docker run --rm --network none --entrypoint python \
  --mount "type=bind,src=$fixture,dst=/fixture.py,readonly" \
  --mount "type=volume,src=$external,dst=/home/wattline/.ssh" \
  "$fixture_image" /fixture.py seed
docker run --rm --network none --entrypoint python \
  --mount "type=bind,src=$fixture,dst=/fixture.py,readonly" \
  --mount "type=volume,src=$external,dst=/home/wattline/.ssh,readonly" \
  --tmpfs /var/lib/wattline/data:rw,nosuid,nodev \
  "$fixture_image" /fixture.py exercise /var/lib/wattline/data

docker run --rm --network none --user 0:0 --entrypoint /bin/sh \
  --mount "type=volume,src=$data,dst=/var/lib/wattline/data" "$candidate" \
  -c 'chown 10001:10001 /var/lib/wattline/data && chmod 700 /var/lib/wattline/data'
boot() {
  docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges:true --entrypoint python \
    --mount "type=bind,src=$fixture,dst=/fixture.py,readonly" \
    --mount "type=bind,src=$example,dst=/etc/wattline/config.json,readonly" \
    --mount "type=volume,src=$data,dst=/var/lib/wattline/data" \
    "$candidate" /fixture.py empty
}
first=$(boot)
second=$(boot)
test "$first" = "$second"
printf '%s\n' 'PASS: packaged app launched twice with an empty config, no SSH mount and the same persistent key'
