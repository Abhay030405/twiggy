#!/bin/bash
# Migrate, then run FastAPI and Caddy together. If either stops, the
# container exits and Render restarts it.
set -euo pipefail
# Render mounts Secret Files readable by root only, at most 500 KiB each.
# Copy the catalog for the app user (a file over the limit is uploaded as
# NAME.json.gz.b64, gzip then base64), then drop to UID 10001.
if [ "$(id -u)" = 0 ]; then
  src="${DATA_DIR:-/etc/secrets}"
  install -d -o 10001 -g 10001 -m 700 /tmp/catalog
  for name in restaurants dishes; do
    if [ -f "$src/$name.json" ]; then
      cp "$src/$name.json" "/tmp/catalog/$name.json"
    else
      base64 -d "$src/$name.json.gz.b64" | gunzip > "/tmp/catalog/$name.json"
    fi
    chown 10001:10001 "/tmp/catalog/$name.json"
    chmod 400 "/tmp/catalog/$name.json"
  done
  chmod 500 /tmp/catalog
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
