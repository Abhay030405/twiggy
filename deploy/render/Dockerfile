# One Render web service: Caddy serves the static site on $PORT and forwards
# /api, /mcp and the health checks to FastAPI on 127.0.0.1:8000, the same
# routing as deploy/Caddyfile. Render terminates TLS in front of it.
FROM node:24-bookworm-slim AS web
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund --fetch-retries 5 --fetch-timeout 120000
COPY web/ ./
RUN npm run build

FROM caddy:2-alpine AS caddy

FROM python:3.12-slim AS packages
COPY api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --timeout 120 --retries 10 --prefix=/install -r /tmp/requirements.txt

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    XDG_DATA_HOME=/tmp/caddy XDG_CONFIG_HOME=/tmp/caddy
WORKDIR /srv
COPY --from=packages /install /usr/local
COPY --from=caddy /usr/bin/caddy /usr/local/bin/caddy
COPY api/app ./app
COPY api/migrations ./migrations
COPY api/alembic.ini .
COPY --from=web /srv/out/ /srv/site/
# The demo video plays from the site, since GitHub won't preview large files.
COPY docs/media/twiggy-demo.mp4 /srv/site/media/twiggy-demo.mp4
COPY deploy/render/Caddyfile /etc/caddy/Caddyfile
COPY deploy/render/start.sh /usr/local/bin/twiggy-start
# Starts as root only to copy the root-only Secret Files; start.sh then
# drops to UID 10001 for migrations, FastAPI and Caddy.
CMD ["bash", "/usr/local/bin/twiggy-start"]
