# Docker and operations

The [local stack](../compose.yaml) runs PostgreSQL, migrations, FastAPI and Caddy. Import the private v1 inputs using the [quick start](../README.md) first. The [production template](../deploy/compose.production.yaml) needs real application images, database roles, secrets and DNS before deployment. Example image names are placeholders. This runbook includes future release requirements and has not been rehearsed on a live host. Backup, restore and role separation are rehearsed locally with `docker compose --profile ops run --rm drill`. That drill does not cover off-host copies, encryption or schedules.

## Verify the scaffold

Run from the repository root. These two checks parse the Compose models without connecting to the engine.

```sh
docker compose config --quiet
docker compose --env-file deploy/.env.example -f deploy/compose.production.yaml config --quiet
```

With a Docker engine, run the [local quick start](../README.md#local-database) and the proxy validation in [CI](../.github/workflows/scaffold.yml). The local PostgreSQL entrypoint loads [pg_trgm](../deploy/postgres/01-extensions.sql) on first initialization. On an existing volume, apply the idempotent SQL as an authorized database administrator and verify with the similarity query. Changing an environment variable does not rotate an existing database password.

### Upgrade to migration 006

Run Alembic before starting the API. Readiness checks both new columns. Legacy credentials have no recorded session type. Treat them as assistant credentials. Presenting one as a browser cookie returns 401 so the website can obtain a fresh guest session. Sign back in to restore access to the saved member account. Existing guest bags cannot be recovered through a renewed browser session. The migration leaves existing orders intact.

A downgrade drops assistant counters, credential types and independent approval decisions. Stop checkout before rolling back and invalidate outstanding previews before resuming on an older version.

## Image contracts

| Container | Build and runtime requirements |
|---|---|
| `db` | PostgreSQL 16, persistent `pgdata`, TLS or private-network access only. No production host port. Use the same reviewed image digest for restore tests. |
| `migrate` | Same image as API, contains Alembic, migrations and CLI. Run `alembic upgrade head` once with a migration-only credential. Fail the release on nonzero exit. |
| `api` | Build `api/Dockerfile` from the repository root. Multi-stage Python 3.12 build with locked dependencies, no compilers in runtime. Run as UID/GID 10001 with a read-only filesystem and writable temporary directory. Include `app.main:app`, `uvicorn` and the Python health probe. |
| `edge` | Build `web/Dockerfile` from the root. In the Node build stage, run `npm ci` then `npm run build` in `web/`. Copy the contents of `web/out/` into `/srv` of a pinned Caddy 2 image. Mount the [Caddyfile](../deploy/Caddyfile) read-only. Persist certificate data and config. |

Configure Next.js with `output: 'export'` and `trailingSlash: true` in `web/next.config.ts`. Each page gets a directory with an index file. Check direct loads and refreshes of `/`, `/order/` and `/evals/`, a real `/_next/static/` asset and a 404 for a missing asset. Verify `/api`, `/mcp` and SSE still reach FastAPI through Caddy.

Both Dockerfiles use the repository root as build context. Keep the root [.dockerignore](../.dockerignore) effective and copy only required paths. Build for the actual host CPU architecture. Publish immutable image digests after tests. Keep provider keys out of the frontend bundle and build arguments.

Use [Compose dependency conditions](https://docs.docker.com/compose/how-tos/startup-order/) for the initial sequence of healthy DB → successful migration → ready API → Caddy. Readiness must allow initial catalog provisioning. Check catalog completeness independently before serving traffic. [Caddy reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) forwards API, MCP and health paths without rewriting them. Verify SSE delivery from a second network before launch.

## Public traffic and provider controls

Keep the single Uvicorn worker behind Caddy. Only the proxy should reach the API port. Rolling one-minute quotas live in the worker. Restarting it clears the counters. Scaling out requires a shared limiter. The API allows 180 evaluation-token requests per IP, 20 per IP for each other public write route, 10 assistant token issues, 30 chat requests, 12 voice requests and 240 tool requests per account. HTTP 429 includes a Retry-After delay in seconds. Chat text is limited to 500 characters, request bodies to 64 KiB and voice uploads to 2 MiB. Evaluation credentials expire after 24 hours and the hourly cleanup removes unreferenced sandbox users.

Before enabling the hosted model, replace any previously shared key and set a monthly ceiling at the provider. Put the fresh key only in the mounted provider secret. Verify the endpoint and model alias in the production environment file against your provider account. An empty key leaves deterministic parsing active. Use the provider tests with a fake gateway for offline verification. Set PUBLIC_HOST to the bare DNS name so MCP accepts its host and HTTPS origin.

### Optional speech

Serve over HTTPS outside localhost. The browser asks before sending recordings or replies to Sarvam. Credentials stay inside FastAPI. Raw audio goes to `POST /api/voice/transcribe`, with a 20-second browser cutoff and 2 MiB server limit. `POST /api/voice/speak` takes a reply and language. Audio is transient. Check provider availability with a fresh key before a live demo. The offline browser test uses generated audio and simulated responses.

## Render deployment

The submission runs on Render from [render.yaml](../render.yaml): one Docker web service, `twiggy-genie` (Starter, $7 a month, never sleeps), and a private PostgreSQL 16, `twiggy-db` (Basic 256 MB, $6 a month). [deploy/render/Dockerfile](../deploy/render/Dockerfile) builds the static site and the API into one image. Caddy listens on Render's `$PORT`, serves the site and forwards `/api`, `/mcp`, `/healthz` and `/readyz` to FastAPI on `127.0.0.1:8000`, the same routing as [deploy/Caddyfile](../deploy/Caddyfile). The start script runs `alembic upgrade head` before both processes start, and the container exits if either stops.

The app accepts a database outside Docker Compose only when `TWIGGY_MANAGED_DB=1`, which the Blueprint sets. It also converts Render's `postgresql://` URL to the psycopg driver. Without the flag, a stray `DATABASE_URL` can't point the app or the tests at another database. `PUBLIC_HOST` defaults to Render's `RENDER_EXTERNAL_HOSTNAME`, so cookies are marked secure and MCP accepts the public hostname.

1. Validate with `render blueprints validate render.yaml`. In the Render Dashboard, create a Blueprint from this repository and review both plans before applying it.
2. When the Dashboard asks, enter `PROVIDER_KEY` (the TrueFoundry key) and optionally `SARVAM_API_KEY`. Leave `PROVIDER_KEY` empty to run Genie on the rules alone.
3. On `twiggy-genie`, add the catalog as Secret Files: `restaurants.json` as it is, and `dishes.json` as `dishes.json.gz.b64`, because Render limits each file to 500 KiB. Make it with `gzip -9 -c data/dishes.json | base64 -w 0 > dishes.json.gz.b64`. Render mounts them root-only in `/etc/secrets`; the start script copies and unpacks them for UID 10001. The catalog stays out of git.
4. Check `https://<service>.onrender.com/readyz`, then run step 7 below against that address.

Render's public hostnames sit behind Cloudflare, so Caddy passes Cloudflare's `CF-Connecting-IP` to FastAPI as the caller's address; Cloudflare overwrites any value a client sends. Without that header it reads the address from the right of `X-Forwarded-For`, trusting only private ranges. Either way rate limits apply per caller.

## First release on an always-on host

1. Verify an approved VM, storage budget, clock synchronization and DNS. Allow public TCP 80/443, restrict SSH to administrators and keep the database private. Use a separate staging host or isolated project, volume, credentials and hostname.
2. Copy `deploy/.env.example` to ignored `deploy/.env` on the host. Replace all image references with reviewed digests and set the actual DNS hostname. Validate the resolved image list before pulling. Never use the example registry as a deployment target.
3. Provision five private files under `deploy/secrets/`. Use a random database administrator password in `db_admin`, distinct database URLs in `migration_url` and `runtime_url`, the model credential in `provider_key` and the speech credential in `sarvam_key`. Keep the latter two files empty for offline operation. URLs use host `db`, database `twiggy` and the synchronous psycopg driver. Grant read access only to the intended container identity. Test secret-file access as UID 10001.
4. Start `db` alone. As administrator run [roles.sql](../deploy/postgres/roles.sql) with two generated passwords. It implements the following: create separate login roles for migrations and runtime. Let the migrator own the application schema. Grant runtime only schema usage, required table DML and sequence access through scoped grants and default privileges. Deny role creation and DDL. Verify a runtime schema change fails. Keep the administrator secret out of application containers.
5. Back up existing state. Run the migration and review its exit status. Use `python scripts/import_data.py <archive>` at the repository root before starting the API. Both JSON catalog files are mounted read-only. The database URLs must use `postgresql+psycopg://` with URL-encoded credentials. The application currently uses the synchronous driver. Keep the provider file empty and model settings unset for deterministic mode.
6. Start API then edge, check certificate issuance and verify `/healthz`, `/readyz`, unauthenticated MCP rejection, eval token issuance, tool discovery, search, checkout, retry and SSE reconnect. Use disposable simulated profiles. Record revision, digests and smoke results.
7. Create the README's shared demo logins with `python scripts/seed_demo.py https://<host>` from any machine. Running it again resets their address, diet and allergies. Then open the site in a private window and sign in as `veg@twiggy.test`.

Use the production selector consistently. The following **future deployment commands** assume the prerequisites above. Pause after starting the DB to provision the roles. Pause after migration to seed and validate the catalog. The last command starts only the two remaining services after the earlier checks.

```sh
docker compose --env-file deploy/.env -f deploy/compose.production.yaml config --images
docker compose --env-file deploy/.env -f deploy/compose.production.yaml pull
docker compose --env-file deploy/.env -f deploy/compose.production.yaml up -d --wait db
docker compose --env-file deploy/.env -f deploy/compose.production.yaml run --rm --no-deps migrate
docker compose --env-file deploy/.env -f deploy/compose.production.yaml up -d --no-deps --wait api
docker compose --env-file deploy/.env -f deploy/compose.production.yaml up -d --no-deps edge
```

## Delivery pipeline

GitHub Actions needs an account in good billing standing. A `startup_failure` with no jobs can mean the account is locked. The current workflow checks infrastructure, image builds, migrations and a PostgreSQL account transaction. The following additional stages require trusted inputs and deployment credentials.

1. **Pull request** — lint and type-check Python and TypeScript, verify migration history, run unit, property, PostgreSQL, MCP and browser tests. Use fixtures for provider calls. Check for committed secrets and vulnerable dependencies.
2. **Release candidate** — build once, generate a software inventory, scan images, record digests and stage those exact images. Exercise five intents, boundary totals, cross-client edits and a lost checkout response. Keep paid tests on trusted workflows with explicit cost and timeout limits.
3. **Promotion** — serialize deployments. Use a restricted deploy account with verified SSH host keys, protected environment credentials and a backup checkpoint. Run additive migrations compatible with the previous API. Delay dropping old fields until rollback is unnecessary. Smoke test externally before recording the release as good.

## Operating targets and response

These are initial acceptance targets to test on the chosen VM. No production performance has been measured.

| Signal | Initial target or trigger | Response |
|---|---|---|
| Availability | Probe every 5 minutes from outside. Alert after two failures. | Check DNS, certificate, Caddy, process and database in order. |
| Latency | With 20 concurrent clients for 10 minutes, p95 catalog and cart reads below 500 ms, excluding model time. | Inspect slow SQL, pool wait and CPU. Bound agent concurrency before increasing workers. |
| Reliability | 5xx above 1% for 5 minutes at meaningful volume, or a failed checkout probe | Pause rollout, inspect request IDs and compare previous release. |
| Integrity | Any duplicate, wrong-owner or policy-violating order | Suspend placement on all interfaces, preserve evidence, investigate, add regression and retest before reopening. |
| Events | Connected cart updates within 2 seconds at p95 | Check listener and ticker lag. Reconcile using durable state and cursors. |
| Storage | Disk above 80% or latest backup older than 26 hours | Check volume growth, rotated logs and backup delivery. Test restoration. |

Implement `/healthz` for process liveness and `/readyz` for database connectivity and supported schema. A provider outage should degrade chat independently. Emit structured logs with request ID, client type, command, result code, duration and release revision. Use low-cardinality metrics for blocks, conflicts, provider limits, token cost and connection pressure. Exclude raw prompts, authentication headers, addresses, audio and quote IDs. Keep detailed diagnostics private.

## Recovery and rollback

- **Lost response during placement** — retry with the same confirmation ID. Inspect the existing order before any new preview. Never repeat an uncertain cart increment without reconciliation.
- **Bad application release** — stop promotion. Restore the previous API and edge image digests, verify schema compatibility and repeat external smoke tests. Prefer a forward migration for data fixes. Never automatically downgrade the database or overwrite live state with a backup.
- **Failed migration** — leave traffic on the compatible release where safe, inspect migration state and repair in staging before resuming. A single VM may require a maintenance window.
- **Host loss** — target at most 24 hours of data loss and two hours to recover for this simulator. Schedule nightly encrypted off-host `pg_dump -Fc` backups, retain seven daily copies and record checksums. Keep role provisioning, secrets and deployment manifests recoverable separately. Restore into an empty isolated DB, verify schema, catalog totals, ownership, event continuity and order uniqueness, then run checkout and tracking probes before switching traffic. Record actual duration and loss window. These targets require a successful rehearsal.
