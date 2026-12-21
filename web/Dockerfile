FROM node:24-bookworm-slim AS build
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1
COPY web/package*.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --no-audit --no-fund --prefer-offline --fetch-retries 5 --fetch-timeout 120000
COPY web/ ./
RUN npm run build
FROM caddy:2-alpine
COPY --from=build /srv/out/ /srv/
COPY deploy/Caddyfile /etc/caddy/Caddyfile
