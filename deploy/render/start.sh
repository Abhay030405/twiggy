#!/bin/bash
# Migrate, then run FastAPI and Caddy together. If either stops, the
# container exits and Render restarts it.
set -euo pipefail
# Render mounts Secret Files readable by root only. Copy the catalog for the
# app user, then drop to UID 10001 before anything else runs.
if [ "$(id -u)" = 0 ]; then
  install -d -o 10001 -g 10001 -m 500 /tmp/catalog
  install -o 10001 -g 10001 -m 400 "${DATA_DIR:-/etc/secrets}"/restaurants.json "${DATA_DIR:-/etc/secrets}"/dishes.json /tmp/catalog/
  export DATA_DIR=/tmp/catalog
  exec setpriv --reuid=10001 --regid=10001 --clear-groups --inh-caps=-all bash "$0" "$@"
fi
export PUBLIC_HOST="${PUBLIC_HOST:-${RENDER_EXTERNAL_HOSTNAME:-}}"
export PORT="${PORT:-10000}"
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips 127.0.0.1 &
caddy run --config /etc/caddy/Caddyfile --adapter caddyfile &
wait -n
exit 1
