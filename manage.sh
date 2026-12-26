#!/bin/sh
set -eu
cd "$(dirname "$0")"
name=${HW4_NAME:-hw4}
port=${HW4_PORT:-8765}
case "$name" in ''|*[!a-zA-Z0-9_-]*) echo "Invalid HW4_NAME" >&2; exit 1;; esac
image="localhost/$name"
stop() {
 for role in web db runner; do
  if podman container exists "$name-$role"; then
    [ "$(podman inspect --format '{{index .Config.Labels "course"}}' "$name-$role")" = hw4-grader ] || exit 2
    podman rm -f -t 2 "$name-$role" >/dev/null
  fi
 done
}
case "${1:-up}" in
up|build)
 if ! podman image exists docker.io/library/python:3.12-slim; then podman pull docker.io/library/python:3.12-slim; fi
 for role in runner db web; do
   podman build --pull=never --target "$role" -t "$image-$role:final" .
 done
 [ "${1:-up}" = build ] && exit 0 || :
 stop
 for vol in db-link runner-link records; do
    podman volume exists "$name-$vol" || podman volume create "$name-$vol" >/dev/null
 done
 set -- -d --label course=hw4-grader --read-only --security-opt=no-new-privileges --cap-drop=ALL --pull=never
 podman run "$@" --name "$name-runner" --network=none --memory=192m --cpus=1 --pids-limit=32 \
    --cap-add=SETUID --cap-add=SETGID --cap-add=KILL --tmpfs=/tmp:rw,nosuid,nodev,noexec,size=8m,mode=0711 \
    -v "$name-runner-link:/ipc-runner" "$image-runner:final"
 podman run "$@" --name "$name-db" --network=none --memory=256m \
    -v "$name-records:/data" -v "$name-db-link:/ipc-db" "$image-db:final"
 podman run "$@" --name "$name-web" --memory=512m --pids-limit=96 --tmpfs=/tmp:rw,nosuid,nodev,noexec,size=128m \
    -p "127.0.0.1:$port:8080" -v "$name-runner-link:/ipc-runner:ro" -v "$name-db-link:/ipc-db:ro" \
    -e GRADER_MODEL="${GRADER_MODEL:-llama3.2:3b}" -e GRADER_OLLAMA_URL="${GRADER_OLLAMA_URL:-http://host.containers.internal:11434}" \
    "$image-web:final"
 podman exec "$name-web" python ready.py
 echo "http://127.0.0.1:$port"
 ;;
down) stop;;
exec) shift; exec podman exec "$name-web" "$@";;
test) podman exec "$name-web" python -m unittest discover -v;;
status) podman ps -a --filter "name=$name-";;
*) echo "sh manage.sh up|down|build|test|status|exec" >&2; exit 2;;
esac
