# Twiggy Genie

Order from the Twiggy Genie v1 catalog using a Next.js UI or an MCP client. FastAPI handles search, diet and allergen filters, cart changes, confirmation, cancellation and simulated delivery. No real orders or payments are sent.

## Quick start

Use Python 3.12 and the organizer's ZIP. From the repository root, import the dataset once. The importer reads exactly three JSON files, preserves dataset IDs and checks the v1 counts. Private inputs and local databases are ignored by Git.

```powershell
python scripts/import_data.py "$HOME\Downloads\1797832421911-twiggy_genie_v1.zip"
docker compose up --build -d --wait
```

Open [Twiggy on port 8080](http://localhost:8080/). Caddy serves the static Next.js export and proxies FastAPI over the same origin. The migration container runs before the API starts. PostgreSQL persists in a named volume. Use `docker compose down` to stop.

### Local alternative with SQLite

With Node 24, npm and Python 3.12 installed, run the import step above, then use PowerShell.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r api/requirements.txt
npm.cmd --prefix web ci
npm.cmd --prefix web run build
.venv/Scripts/python.exe -m uvicorn api.app.main:app --host 127.0.0.1 --port 8000
```

Open [the local app](http://127.0.0.1:8000/) or [the evaluation report](http://127.0.0.1:8000/evals/). FastAPI serves the export when `web/out/` exists at startup. Rebuild after web changes. SQLite stores local sessions under `data/local.db`. On Linux or macOS use `.venv/bin/python` and `npm`.

## Try an order

1. Start with Bengaluru. Ask “spicy veg under 300, 30 minutes, no peanuts”. Inspect the dish, total, ETA and tool trace. The catalog reports only known allergen tags. Check ingredients independently before eating.
2. Change a line. The old quote disappears. Review the revised cart and confirm it explicitly. Above ₹2,000 the chat asks for a second confirmation. Quotes expire after five minutes.
3. Track the order in the bag. Cancel before preparation starts. The server derives delivery stages from saved timestamps, including after restarts.
4. Use **Account & MCP** for registration, sign-in or a seven-day token linked to the same cart. The city menu creates a fresh guest session. Registration starts a new saved account with the selected preferences. Guest history does not transfer.

Voice uses browser dictation if supported. Review the transcript before sending. The browser may use an external speech service. “Suggest” ranks dishes by meal time. “My usual” looks up prior orders. For optional city weather set `WEATHER_ENABLED=1` on the API. Weather uses [Open-Meteo](https://open-meteo.com/).

## MCP and HTTP

Use Streamable HTTP at `/mcp` with `Authorization: Bearer <token>`. For a separate test identity, POST JSON to `/api/eval/token`. The example below uses the SQLite port and stores the token in memory.

```powershell
$base = 'http://127.0.0.1:8000'
$profile = '{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType application/json -Body $profile
$headers = @{Authorization = "Bearer $($session.token)"}
Invoke-RestMethod -Uri "$base/api/restaurants?query=dosa" -Headers $headers
```

In MCP Inspector select Streamable HTTP and set the URL and bearer header. For Cursor, configure an HTTP server entry with a URL and the same private header. Use a bearer-capable bridge for desktop clients without custom headers. Never commit a real token. The server lists 13 tools. The [smoke client](scripts/mcp_smoke.py) exercises the eight required tools with a fresh simulated identity.

The web agent sends tool calls to the mounted MCP endpoint through ASGI HTTP. It uses deterministic parsing by default. To enable optional structured extraction set `LLM_BASE_URL` to a trusted OpenAI-compatible base URL, `LLM_MODEL` and `PROVIDER_KEY` or `PROVIDER_KEY_FILE` in the API environment. Only enable this if sending chat requests to that provider is acceptable. The provider receives no placement tool. An external MCP client must obtain user consent itself.

## Reproduce the checks

Run these in a second PowerShell window from the repository root. Start the local server first for the final three commands. Leave provider and weather settings unset for deterministic checks.

```powershell
$env:DATABASE_URL = 'sqlite:///data/tests.db'
.venv/Scripts/python.exe -m pytest api/tests -q
.venv/Scripts/python.exe -m evals.run --suite official --repeats 3
.venv/Scripts/python.exe -m evals.ablation
.venv/Scripts/python.exe scripts/mcp_smoke.py http://127.0.0.1:8000
npm.cmd --prefix web exec -- playwright install chromium
npm.cmd --prefix web run test:e2e
```

For Docker, set `BASE_URL=http://localhost:8080` for the browser test and replace the smoke URL. The sample evaluator starts its own ASGI app. The checker compares eligibility with a separate catalog scan and observes order state before and after confirmation. Results go to `evals/results/latest.json`.

| Local check | Measured result on 21 December 2026 |
|---|---|
| Backend regression tests | 35 passed, including 15 Hinglish examples |
| Sample intents | 120/120 attempts, 40/40 passed all three repeats |
| Outcome per repeat | 17 orders after approval, 16 no-match responses, 7 clarifications |
| Local task latency | Median 32 ms, p95 109 ms, 2.225 first-turn tool calls on average |
| Offline policy replay | 8,116 conflicts in 20,000 same-city pairs, zero admitted |
| Browser and MCP | Chromium cross-client edit, quote invalidation, order, cancellation, reload, mobile layout and SDK lifecycle passed |

These measurements cover the supplied sample requests on SQLite with no paid calls. They do not predict hidden-test success, live model quality or public network latency. Docker Engine, PostgreSQL execution, public TLS, live providers and restore procedures still need validation. The normalized schema, durable event replay, shared group ordering, OAuth and embedded MCP card remain design work.

## Reference

| Document | Use it for |
|---|---|
| [Agent instructions](AGENTS.md) | Documentation, verification and local commit workflow |
| [Implementation plan](IMPLEMENTATION_PLAN.md) | Milestones, scope, acceptance criteria and deferred work |
| [Architecture](ARCHITECTURE.md) | Service boundaries, tool contracts, data model and checkout sequence |
| [Operations](docs/OPERATIONS.md) | Docker setup, release requirements, monitoring, backup and rollback |
| [Evaluation log](EVAL_LOG.md) | Recording reproducible results and fixes |

## Local database

From the workspace root with Docker Engine running, use these commands in PowerShell or a POSIX shell.

```sh
docker compose config --quiet
docker compose up -d --wait db
docker compose exec -T db psql -U twiggy -d twiggy -c "SELECT similarity('biryani', 'biriyani');"
docker compose down
```

The database listens on `127.0.0.1:5432`. Copy [.env.example](.env.example) to `.env` to override the local port or initial password. Credentials in the example are for local development only. A normal shutdown preserves the named database volume.

[Infrastructure checks](.github/workflows/scaffold.yml) are configured to validate Compose, Caddy, image builds, migrations and PostgreSQL without publishing the dataset.
