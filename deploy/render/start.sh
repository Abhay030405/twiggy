#!/bin/bash
# Migrate, then run FastAPI and Caddy together. If either stops, the
# container exits and Render restarts it.
set -euo pipefail
export PUBLIC_HOST="${PUBLIC_HOST:-${RENDER_EXTERNAL_HOSTNAME:-}}"
export PORT="${PORT:-10000}"
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips 127.0.0.1 &
caddy run --config /etc/caddy/Caddyfile --adapter caddyfile &
wait -n
exit 1
