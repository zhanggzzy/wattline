#!/bin/sh
# Run on the Linux Docker host (from inside the guest for a VM-backed engine).
# Uses an isolated Compose project, free loopback port and disposable bind mounts.
set -eu
umask 077

repo=$(git rev-parse --show-toplevel)
state=$(mktemp -d "${TMPDIR:-/tmp}/wattline-compose.XXXXXXXX")
project=wattline-verify-$(basename "$state" | cut -d. -f2 | tr '[:upper:]' '[:lower:]')
rollback_image="$project-rollback:local"
export WATTLINE_CONFIG_DIR="$state/config" WATTLINE_DATA_DIR="$state/data" WATTLINE_SSH_DIR="$state/ssh"
export WATTLINE_INSTALL_FEISHU=0

compose() {
    docker compose --env-file /dev/null -p "$project" -f "$repo/compose.yaml" "$@"
}

ssh_compose() {
    compose -f "$repo/compose.ssh.yaml" "$@"
}

cleanup() {
    result=$?
    trap - EXIT
    ssh_compose down || result=1
    remaining=$(docker ps -aq --filter "label=com.docker.compose.project=$project") || result=1
    [ -z "$remaining" ] || result=1
    for image in "$project-wattline" "$rollback_image"; do
        if docker image inspect "$image" >/dev/null 2>&1; then
            docker image rm "$image" >/dev/null || result=1
        fi
    done
    sudo rm -rf -- "$state" || result=1
    if [ "$result" -eq 0 ]; then
        printf 'Cleaned project %s (containers, candidate image tags and fixtures)\n' "$project"
    fi
    exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
[ -z "$(ss -Hlt "sport = :$port")" ]
url="http://127.0.0.1:$port"
printf 'Synthetic project %s, loopback port %s\n' "$project" "$port"
sudo install -d -m 0700 -o 10001 -g 10001 "$WATTLINE_CONFIG_DIR" "$WATTLINE_DATA_DIR" "$WATTLINE_SSH_DIR"
sed "s/8090/$port/" "$repo/docs/examples/config.compose.example.json" > "$state/config.json"
install_config() {
    sudo install -m 0600 -o 10001 -g 10001 "$1" "$WATTLINE_CONFIG_DIR/config.json"
}
install_config "$state/config.json"
compose config -q
ssh_compose config -q

context="$state/context"
mkdir -p "$context/wattline/static" "$context/wattline/.ssh" "$context/wattline-local/data" "$context/docker"
cp "$repo/.dockerignore" "$context/.dockerignore"
printf 'FROM scratch\nCOPY . /\n' > "$context/Dockerfile"
touch "$context/wattline/__init__.py" "$context/wattline/static/index.html" "$context/docker/healthcheck.py"
touch "$context/.env" "$context/config.json" "$context/wattline-local/data/metrics.sqlite3" \
    "$context/wattline/.ssh/id_fixture" "$context/wattline/static/private.json" "$context/docker/private.key"
docker build --output "type=local,dest=$state/context-export" "$context"
manifest=$(cd "$state/context-export" && find . -type f | LC_ALL=C sort)
[ "$manifest" = "$(printf '%s\n' ./Dockerfile ./docker/healthcheck.py \
    ./wattline/__init__.py ./wattline/static/index.html)" ] || { printf '%s\n' "$manifest" >&2; exit 1; }
printf 'Synthetic configuration, data and key decoys excluded from build context\n'

compose build
compose up -d --wait --wait-timeout 60
compose ps
compose logs --tail=12 wattline
container=$(compose ps -q wattline)
[ "$(docker inspect --format '{{.HostConfig.NetworkMode}} {{.HostConfig.Privileged}} {{len .HostConfig.PortBindings}}' "$container")" = 'host false 0' ]
[ "$(compose exec -T wattline id -u)" = 10001 ]
compose exec -T wattline ssh -V
curl --noproxy '*' -fsS "$url/static/monitor.js" >/dev/null
curl --noproxy '*' -fsS "$url/api/snapshot" | python3 -c 'import json, sys; assert json.load(sys.stdin)["machines"] == []'
[ "$(ss -Hlt "sport = :$port" | awk '{print $4}')" = "127.0.0.1:$port" ]
for addr in $(ip -4 -o addr show scope global | awk '{sub(/\/.*/, "", $4); print $4}'); do
    if curl --noproxy '*' -s --max-time 2 "http://$addr:$port/" >/dev/null; then
        echo 'Unexpected HTTP response on a non-loopback address' >&2
        exit 1
    fi
done
printf 'Blank instance, packaged assets and exact loopback-only socket verified\n'

status() {
    curl --noproxy '*' -sS -o /dev/null -w '%{http_code}' --max-time 4 "$@"
}
person() {
    status -H 'Content-Type: application/json' --data "{\"name\":\"$1\"}" "$url/api/people"
}
[ "$(person 'Compose fixture')" = 201 ]
compose stop
compose run --rm --no-deps -T wattline python - <<'PY'
from pathlib import Path
import time
from wattline.history import History, WARM_MS

history = History(Path('/var/lib/wattline/data'))
history.prepare()
cutoff = int(time.time() * 1000) - WARM_MS
assert history.begin_archive(cutoff + WARM_MS) == cutoff + WARM_MS
history.append('a' * 32, 'epoch', {'observed_at': cutoff - 1, 'received_at': cutoff - 1,
    'source': 'ssh', 'boot': 'fixture', 'status': 'normal', 'metrics': {'cpu_percent': 37}})
assert history.pack(cutoff) == 1
history.finish_archive(cutoff + WARM_MS, cutoff, history.export(cutoff))
PY

check_state() {
    compose exec -T wattline python - "$1" <<'PY'
import gzip
from pathlib import Path
import sys
from wattline.history import History

history = History(Path('/var/lib/wattline/data'))
with history.connect(read=True) as db:
    assert db.execute('PRAGMA journal_mode').fetchone() == ('wal',)
names = set(history.people_and_assignees()[0].values())
assert names == set(sys.argv[1].split(',')), names
[(archive, size)] = history.published_archives()
assert size > 0 and '"cpu_percent":37' in gzip.decompress(archive.read_bytes()).decode()
print('SQLite/WAL mode, saved people and indexed gzip archive verified')
PY
}

compose up -d --wait --wait-timeout 60 --force-recreate
[ "$(compose ps -q wattline)" != "$container" ]
check_state 'Compose fixture'
docker image tag "$(compose images -q wattline)" "$rollback_image"
docker image save -o "$state/image.tar" "$rollback_image"
printf 'services:\n  wattline:\n    image: %s\n' "$rollback_image" > "$state/rollback.yaml"
compose stop
sudo tar -C "$state" -cpf "$state/state.tar" config data
sudo chmod 0600 "$state/state.tar"
sudo tar -tf "$state/state.tar" >/dev/null
compose up -d --wait --wait-timeout 60
[ "$(person 'After backup')" = 201 ]
check_state 'Compose fixture,After backup'
compose stop
sudo mv "$WATTLINE_CONFIG_DIR" "$state/config.after-upgrade"
sudo mv "$WATTLINE_DATA_DIR" "$state/data.after-upgrade"
sudo tar --numeric-owner -C "$state" -xpf "$state/state.tar"
docker image load -i "$state/image.tar"
compose -f "$state/rollback.yaml" up -d --wait --wait-timeout 60 --no-build
check_state 'Compose fixture'

printf 'Host monitor-node\n    HostName compute.example.invalid\n    IdentityFile /home/wattline/.ssh/fixture\n' > "$state/ssh-config"
sudo install -m 0600 -o 10001 -g 10001 "$state/ssh-config" "$WATTLINE_SSH_DIR/config"
python3 - "$state/config.json" > "$state/private.json" <<'PY'
import json
import sys
with open(sys.argv[1]) as file:
    config = json.load(file)
config['server'] = {'host': 'wattline.example.ts.net'}
print(json.dumps(config))
PY
install_config "$state/private.json"
ssh_compose up -d --wait --wait-timeout 60 --force-recreate
ssh_compose exec -T wattline ssh -G monitor-node </dev/null | awk '
    $0=="hostname compute.example.invalid" {host=1}
    $0=="identityfile /home/wattline/.ssh/fixture" {key=1}
    END {exit !(host && key)}'
ssh_compose exec -T wattline python -c 'import os; assert all(os.statvfs(path).f_flag & os.ST_RDONLY for path in ("/etc/wattline", "/home/wattline/.ssh"))'
[ "$(status "$url/")" = 400 ]
serve() {
    status -H 'Host: wattline.example.ts.net' -H 'X-Forwarded-Proto: https' "$@"
}
[ "$(status -H 'Host: wattline.example.ts.net' "$url/")" = 403 ]
[ "$(serve -H 'Tailscale-Funnel-Request: true' "$url/")" = 403 ]
[ "$(serve "$url/")" = 200 ]
[ "$(serve -H 'Origin: https://elsewhere.example.invalid' -H 'Content-Type: application/json' --data '{"name":"Denied"}' "$url/api/people")" = 403 ]
[ "$(serve -H 'Origin: https://wattline.example.ts.net' -H 'Content-Type: application/json' --data '{"name":"Accepted"}' "$url/api/people")" = 201 ]
check_state 'Compose fixture,Accepted'
printf 'Read-only bind mounts, offline SSH alias and simulated private request guards verified\n'
