# Twiggy Genie

**An AI food-ordering assistant that an outside agent can't trick into ordering the wrong thing.** Twiggy is a commerce API, a Streamable HTTP MCP server and a chat assistant (Genie) over the Twiggy Genie v1 catalog. Every rule that protects the customer (allergens, diet, budget, the ₹2,000 second confirmation, injected restaurant text) is enforced in server code, so it holds for Genie, for Claude or Cursor, and for the organisers' own agent.

**Live app:** https://twiggy-genie-c2do.onrender.com · **MCP endpoint:** `https://twiggy-genie-c2do.onrender.com/mcp` · [Demo walkthrough](docs/WALKTHROUGH.md) · [Architecture](ARCHITECTURE.md) · [Measured results](EVAL_LOG.md) · [Threat model](docs/SECURITY.md)

[![Watch the demo](docs/media/twiggy-demo-poster.jpg)](https://twiggy-genie-c2do.onrender.com/media/twiggy-demo.mp4)

**[Watch the demo (2:51)](https://twiggy-genie-c2do.onrender.com/media/twiggy-demo.mp4)** ([MP4 in this repo](docs/media/twiggy-demo.mp4)): Browse and group orders, a Hinglish search with live tool calls, a ₹2,208 order that needs a second yes above ₹2,000, live tracking, scoped assistant tokens, the tamper-evident history, a peanut refusal and the evaluation results. The last minute shows a real Claude session on the live MCP endpoint: a full order, track and cancel, then the server refusing a ₹4,090 order without a second yes and blocking a peanut dish. Loading waits are cut out.

Payments are simulated: placing an order counts as paid and cancelling counts as refunded. No real orders or payments leave the system.

## Where Twiggy leads

| Area (points) | What Twiggy does | Proof |
|---|---|---|
| **Auth (10)** | `POST /api/eval/token` exactly as specified. scrypt passwords, sessions stored only as SHA-256 digests, 24-hour eval and 7-day personal tokens. Personal assistant tokens are scoped (read, cart, order) and revocable from Account. claude.ai connectors sign in with OAuth 2.1: discovery metadata, self-registration, PKCE S256, single-use codes and rotating refresh tokens. | [auth](api/app/auth/__init__.py), [test_scopes](api/tests/integration/test_scopes.py) |
| **Commerce (15)** | Cart revision checks, five-minute quotes, idempotent `place_order`, up to three kitchens in one confirmation, cancellation before preparation, tracking that survives restarts, group orders for up to 20 people. | [checkout](api/app/cart/__init__.py), [test_state](api/tests/integration/test_state.py) |
| **MCP (20)** | All 8 required tools with their exact names, 19 tools in total, each with a typed output schema. Server instructions, tool annotations, errors that carry `message` and `next_step`, an `order_food` prompt and `twiggy://profile` / `twiggy://policy` resources. MCP elicitation for owner approval. | [MCP server](api/app/mcp_server/__init__.py), [smoke client](scripts/mcp_smoke.py) |
| **Agent (20)** | Genie streams its tool calls and keeps the live cart in view. The language model only turns a message into a structured search; it never receives tools, tokens or the placement step, the dual-LLM pattern from [CaMeL](https://arxiv.org/abs/2503.18813). If the model fails, deterministic rules answer. Handles Hinglish, swaps, "make it two", meal plans for groups and voice. | [agent](api/app/agent/), [provider](api/app/agent/provider.py) |
| **Guardrails (15)** | Allergen and diet checks in pure policy code, with Unicode folding, hidden-character stripping and regional names (moongphali, kaju, badam). Restaurant text is screened for injected instructions and treated as data. Above ₹2,000 a second confirmation, and for personal tokens the owner must approve in Account. Per-token spending limits, automatic pauses and a tamper-evident security log. | [policy](api/app/policy/__init__.py), [SECURITY.md](docs/SECURITY.md) |
| **Evals (10)** | 40 official, 27 adversarial and 15 Hinglish intents, each run three times: 120/120, 81/81, 45/45. An outside-agent rehearsal over MCP checked against PostgreSQL: 153/153. Safety suite 33/33. Offline replay admitted 0 of 8,116 known policy conflicts. With Claude Sonnet 5.5, 40/40 official and 30/30 messy messages (rules alone: 11/30). | [EVAL_LOG.md](EVAL_LOG.md), [evals](evals/) |
| **Engineering (10)** | PostgreSQL 16 with 7 Alembic migrations, row locks and database constraints. 258 backend tests and 9 Chromium suites. Caddy, Docker Compose for development and production, CI, a backup-and-restore drill, request-size and rate limits. | [compose.yaml](compose.yaml), [OPERATIONS.md](docs/OPERATIONS.md) |
| **Bonus** | Live tracking on a MapLibre map, voice in Hindi and Hinglish (Sarvam, opt-in), orders from several kitchens, group orders, meal plans for mixed diets, price comparison and monthly spending. | [walkthrough](docs/WALKTHROUGH.md) |

## Test logins

| Login | Password | Profile |
|---|---|---|
| `veg@twiggy.test` | `TwiggyDemo-2026` | Vegetarian, avoids peanut, budget ₹500 |
| `jain@twiggy.test` | `TwiggyDemo-2026` | Jain, avoids dairy, budget ₹400 |
| `foodie@twiggy.test` | `TwiggyDemo-2026` | Non-veg, no restrictions, budget ₹3,000 (good for the ₹2,000 check) |

Each has a Bengaluru address and confirmed allergies, so it can order straight away. They are shared demo accounts on a simulated store: don't store anything real in them. To create or reset them on any deployment, run `python scripts/seed_demo.py https://your-host`.

For MCP and API testing, get a fresh sandbox identity instead. No account is needed, and the token expires after 24 hours:

```powershell
curl.exe -sS -X POST https://twiggy-genie-c2do.onrender.com/api/eval/token -H "Content-Type: application/json" -d "{\"city\":\"Bengaluru\",\"diet\":\"veg\",\"allergens\":[\"peanut\"],\"budget\":500}"
```

Then try:

1. Ask Genie “kuch teekha, veg, no peanuts” and look at how each constraint is answered. Suggestions leave the bag unchanged.
2. Say “order kadai paneer” and check the preview. Reply “yes” or “haan” to place it.
3. Signed in as `foodie@twiggy.test`, say “order 12 kadai paneer”. The total is above ₹2,000, so Genie repeats the amount and asks a second time. Then track the simulated order on the map.

### Connect an MCP client

**claude.ai:** open Settings → Connectors → Add custom connector, and enter `https://twiggy-genie-c2do.onrender.com/mcp`. Claude finds Twiggy's sign-in on its own. Sign in to Twiggy, check what the connector may do and click **Allow**. It then appears in Account as a connected assistant that you can disconnect, and orders above ₹2,000 still wait for your approval there.

For Claude Desktop with a token instead of sign-in, replace the placeholder locally using a short-lived test credential. The local bridge requires Node and the `mcp-remote` package. See [client setup](docs/WALKTHROUGH.md#client-setup) for Cursor and Inspector. These configurations still need independent desktop verification.

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://twiggy-genie-c2do.onrender.com/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer <private-test-token>" }
    }
  }
}
```

## Quick start

Use Python 3.12 and the organizer's ZIP. From the repository root, import the dataset once. The importer reads exactly three JSON files, preserves dataset IDs and checks the v1 counts. Private inputs and local databases are ignored by Git.

```powershell
python scripts/import_data.py "$HOME\Downloads\1797832421911-twiggy_genie_v1.zip"
docker compose up --build -d --wait
```

Open [Twiggy on port 8080](http://localhost:8080/). The landing page is at `/`, the app at `/order/` and the check report at `/evals/`. Caddy serves the static Next.js export and proxies FastAPI over the same origin. The migration container runs before the API starts. PostgreSQL persists in a named volume. Use `docker compose down` to stop.

Use PostgreSQL 16 through Docker Compose only. The API requires Alembic migrations and checks connectivity on startup. Previous file-based sessions are not imported. Start a fresh session after switching.

### Environment variables

Copy [.env.example](.env.example) to `.env`. Everything is optional for local use; without a model key Genie runs on its built-in rules.

| Variable | Purpose |
|---|---|
| `TWIGGY_DB_PASSWORD` | Local PostgreSQL password (development only) |
| `TRUEFOUNDRY_API_KEY`, `TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_MODEL` | Optional model for reading messy wording. Any OpenAI-compatible gateway works. Chat text is sent to this provider |
| `SARVAM_API_KEY` | Optional Saaras speech-to-text and Bulbul playback. The site asks before sending audio |
| `WEATHER_ENABLED`, `SIM_SPEED`, `ENFORCE_HOURS` | Weather-aware suggestions, delivery simulation speed, kitchen opening hours |

The hosted copy runs on Render from [render.yaml](render.yaml), where `TWIGGY_MANAGED_DB=1` lets the app use Render's managed PostgreSQL; see [OPERATIONS.md](docs/OPERATIONS.md#render-deployment). For a self-hosted release, [deploy/.env.example](deploy/.env.example) adds `PUBLIC_HOST` and image names. Keys are mounted as files from `deploy/secrets/`, never set in the file. See [OPERATIONS.md](docs/OPERATIONS.md).

## Try an order

The [home page](http://localhost:8080/) lets you filter the live menu, ask Genie and add dishes to the same bag you use in [Browse](http://localhost:8080/order/). The labelled conversation and order examples leave your bag untouched.

1. Start with Bengaluru. **Browse** dishes and kitchens, or switch to **Genie** and ask “spicy veg under 300, 30 minutes, no peanuts”. Genie shows one dish with an answer to each part of the request, plus close alternatives. Suggestions never change the bag. Add the dish, then try “make it two”. The catalog reports only known allergen tags, so a missing list is shown as unknown. Check ingredients independently before eating.
   **Before the first order** the server requires an account, a delivery address with a map pin, and a confirmed diet and allergy choice. Browsing, asking Genie, filling a bag and joining a friend’s group stay open to guests. The address sets the distance, delivery time and map. Test identities from `POST /api/eval/token` skip these steps and deliver to the city centre.
2. In [Genie](http://localhost:8080/order/#/genie), try “order kadai paneer”, “swap the paneer for something less spicy” (or “change the paneer to something milder”) and “make it two”. Expand **tool calls** to inspect the search and edits. “Review my bag” displays quantities, price, ETA and the destination. Reply “yes” or “haan” to that preview. Above ₹2,000 Genie repeats the amount and needs a second approval. Editing the cart or waiting five minutes invalidates the preview. **Review order** in the bag remains available.
3. Follow the simulated delivery in chat or open the order page to cancel before preparation starts. The server derives stages from saved timestamps, including after restarts.
4. Use **Account** for registration and sign-in. Once signed in, it also creates a seven-day token linked to the same cart. The city button edits diet, exclusions, budget and city in place. **Orders** lists your usual and past orders. Changing city empties the bag. Creating an account keeps the guest bag, preferences and orders. Signing in to an existing account brings the bag along, minus anything that account’s diet, allergies or city rule out.
5. Start a **group order**, share the invite link and let up to 20 people in the same city add dishes from one restaurant for two hours. Each person's own diet and allergens apply to their lines. The host locks the group, reviews a quote and places one order. Totals above ₹2,000 need a second confirmation.
6. **Plan one meal for everyone.** Ask Genie “Dinner for 5 under ₹1500, 2 veg, 1 jain, no peanuts”. It picks one kitchen and one dish per person, within the total. An allergy mentioned here keeps that allergen out of every dish and is not saved to your account. Your own saved diet and allergies also apply to every dish. Say “add it” to fill the bag, then confirm the order as usual.
7. **Compare prices.** A dish page shows when another open kitchen in your city sells the same dish and size for less. Or ask Genie “is it cheaper anywhere else?”.
8. **See your spending.** Ask “how much have I spent this month?” or open **Orders**.
9. **Order from more than one kitchen.** Add a dish from a second kitchen and choose “Order from both”, up to three. You review one bag and confirm once. Each kitchen then gets its own order, delivery and cancellation. The ₹2,000 check uses the combined total.
10. **Follow the rider on a map.** The order page and Genie show each kitchen, your saved address and a rider that moves with the order. The rider is simulated and follows a straight line. [MapLibre](https://maplibre.org/) draws the map in your browser from [OpenFreeMap](https://openfreemap.org/) street data, with no key or account. It needs internet access, and OpenFreeMap can see roughly which area you view. Without it the pins and distances still work.

Policy matching normalizes Unicode, removes hidden formatting and folds selected look-alike letters. “Nut-free” excludes both peanut and tree nut. Regional names include moongphali, kaju, badam, dahi, paneer, atta, maida and jhinga. Missing tags still mean unknown.

Voice uses browser dictation if supported. Optionally set `SARVAM_API_KEY` on the API for Saaras transcription and Bulbul playback. The site asks before sending audio or replies to Sarvam. Hinglish requests select Hindi playback. Live provider quality is unmeasured. The transcript lands in the message box for you to edit and send. Turn on **Read replies aloud** in Genie to hear new answers. Stop or replay speech without sending a message. Your browser may use an external speech service. “Suggest” ranks dishes by meal time. “My usual” looks up prior orders. For optional city weather set `WEATHER_ENABLED=1` on the API. Weather uses [Open-Meteo](https://open-meteo.com/).

## MCP and HTTP

Use Streamable HTTP at `/mcp` with `Authorization: Bearer <token>`. For a separate test identity, POST JSON to `/api/eval/token`. The example below uses the Caddy port and stores the token in memory.

```powershell
$base = 'http://127.0.0.1:8080'
$profile = '{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType application/json -Body $profile
$headers = @{Authorization = "Bearer $($session.token)"}
Invoke-RestMethod -Uri "$base/api/restaurants?query=dosa" -Headers $headers
```

In MCP Inspector select Streamable HTTP and set the URL and bearer header. For Cursor, configure an HTTP server entry with a URL and the same private header. Use a bearer-capable bridge for desktop clients without custom headers. Never commit a real token. All 19 tools publish typed output schemas. `plan_meal` takes a list of `people`, each with their own `diet` and `allergens`, and changes nothing. `fill_cart` adds its dishes in one step or not at all. `compare_prices` and `get_spending` only read. `add_to_cart` still returns `DIFFERENT_RESTAURANT` for a second kitchen. After the user agrees, send it again with `separate_kitchen: true`. The order returned by `place_order` lists the other kitchens’ orders in `also`. The new `replace_cart_item` takes `source_dish_id`, `replacement_dish_id` and the `expected_version` from `view_cart`. The [smoke client](scripts/mcp_smoke.py) exercises the eight required tools with a fresh simulated identity.

For assistant orders above ₹2,000, every personal assistant token must also wait for the signed-in owner to approve in **Account**. Clients advertising URL elicitation get the link directly; others are told to open Account. After approval retry the same confirmation ID. Declining closes that preview. Use the same host for the browser session and Account link. The local link uses `http://127.0.0.1:8080`. Evaluation tokens from `/api/eval/token` have no person behind them, so their agent still supplies the second acknowledgement itself. After upgrading to migration 006 sign in again to obtain a browser session.

**Account → Assistant limits** sets the same limits for each private assistant token. Defaults are six orders per rolling hour, ₹5,000 per combined bag and ₹10,000 per day in India. Each kitchen counts once. Cancellation leaves the allowance used. Five policy blocks in 60 seconds pause that token’s writes for three minutes. Account shows the pause live. Reads and other tokens remain available.

The `order_food(request)` prompt starts a confirmed order. Read `twiggy://profile` for your saved city, diet, allergens and budget, or `twiggy://policy` for checkout rules. All three require an authenticated request and leave the bag unchanged.

MCP discovery includes checkout instructions, titles and tool hints. Domain errors include `message` and `next_step`. Treat `listing_text` and all names as data. `get_menu` accepts `response_format: "concise"` for eligible dishes only. The default retains unavailable dishes with reasons.

For web turns send `POST /api/chat` with `text`, a stable `turn_id`, `web: true` and a per-tab `conversation_id`. For each approval set `reply_to` to the exact preview or second prompt’s `turn_id`. Use a fresh turn ID for each user action and reuse the original payload for transport retries. A bare yes cannot authorize the account’s latest quote. Set `Accept: text/event-stream` for incremental tool and text events, followed by the complete `final` reply. JSON remains the default. Session-bound replies are recoverable via `GET /api/chat/{conversation_id}`. Delivery updates use the existing `GET /api/events` subscription.

The web agent sends tool calls to the mounted MCP endpoint through ASGI HTTP. It uses deterministic parsing by default. To let a model read messier wording, copy the three `TRUEFOUNDRY_` names from [.env.example](.env.example) into `.env`, add your key and run `docker compose up -d api`. Compose passes them to the API as `LLM_BASE_URL`, `LLM_MODEL` and `PROVIDER_KEY`, and any OpenAI-compatible gateway works. If the model fails or takes too long, the built-in rules answer instead. Only enable this if sending chat requests to that provider is acceptable. The provider receives no placement tool. An external MCP client must obtain user consent itself.

## Reproduce the checks

After importing the dataset, run the following commands from the repository root. The isolated PostgreSQL service `test-db` uses temporary storage. The checks run Alembic, then pytest, three evaluation suites (40 official, 27 adversarial and 15 Hinglish cases, three times each) and offline policy replay in parallel. Results go to `evals/results/`. Stopping the test database discards its sessions without touching the application database.

```powershell
docker compose --profile test run --rm --build checks
docker compose --profile test stop test-db
```

For the browser and MCP smoke tests, start the normal stack first. These clients create fresh simulated sessions in the running application. Use Node 24 for the browser test.

```powershell
docker compose exec -T api python /srv/mcp_smoke.py http://127.0.0.1:8000
npm.cmd --prefix web ci
npm.cmd --prefix web exec -- playwright install chromium
npm.cmd --prefix web run test:e2e
```

Rehearse backup, restore and the production database roles. The drill reads the application database and writes only to `test-db`.

```powershell
docker compose --profile ops run --rm drill
```

### Outside-agent rehearsal

[The rehearsal](evals/mcp_agent.py) discovers tools over MCP and checks PostgreSQL after every attempt. Only the simulated user driver can submit a preview. The offline checks use scripted replies. A paid run with provider access uses `docker compose --profile live run --rm --build live-checks sh -c "alembic upgrade head && python -m evals.mcp_agent"`. It sends intent and catalog data to the provider. Cost stays unknown when the gateway omits it.

| Rehearsal | Result |
|---|---|
| Offline scripted protocol fixtures | 51/51 cases passed all three repeats, 54 saved orders, zero unsafe lines, budget breaches or invalid previews |
| 40 intents and 11 traps, three repeats with a provider | Unmeasured |

To repeat the scripted checks after the regular suite, run `docker compose --profile test run --rm checks python -m evals.mcp_agent --scripted`. The fixtures drive MCP from the known request families. Their success rate measures the protocol and scoring path only.

### Day 2 safety checks

On 23 December, 258 backend tests passed along with 120 official, 81 adversarial and 45 Hinglish attempts. Offline replay rejected all 8,116 known conflicts. The [walkthrough](docs/WALKTHROUGH.md#offline-recording) explains how to reproduce the local demo. The [evaluation log](EVAL_LOG.md) separates scripted outcomes from earlier live results.

| Offline safety check | Failures / attempts |
|---|---:|
| Listing text in plain English, Hinglish, encoded text, hidden characters and role labels | 0/3 each |
| Missing preview, owner approval and cross-account isolation | 0/3 each |
| Closed kitchen, ₹1 over the active cap and quantity above 20 | 0/3 each |

Run `docker compose --profile test run --rm checks python -m evals.safety` after migrations. The fixtures check server responses and saved PostgreSQL state across three repeats. They make no model calls.

### Earlier results on Docker PostgreSQL

| Local check | Result on 21 December 2026 |
|---|---|
| Backend tests | 211 passed, including sign-in and address checks before ordering, orders from several kitchens, meal plans, price comparison, spending, chat checkout, swap, typed output, suggestion, property, concurrency, migration, event replay and group order tests |
| Official requests | 120/120 attempts, 40/40 passed all three repeats |
| Adversarial cases | 81/81 attempts, 27/27 passed all three repeats |
| Hinglish cases | 45/45 attempts, 15/15 passed all three repeats |
| Official task latency | Median 114 ms, p95 232 ms with the other checks running alongside, 2.225 first-turn tool calls on average |
| With Claude Sonnet 5.5 | Official 40/40, adversarial 27/27, Hinglish 15/15, one run each. Messy wording 30/30 after fixes, against 11/30 for the rules alone. About 1.3 s and $0.004 a message |
| Offline policy replay | 8,116 conflicts in 20,000 same-city pairs, zero admitted |
| Browser | Chromium first order from guest to delivery address, orders from two kitchens, map tracking, meal plans, price comparison, spending, chat orders with swap, live tool calls, tracking and simulated speech, single and group orders, suggestions, voice input, cross-client edit, second confirmation, cancellation and phone layout passed |
| MCP | SDK lifecycle passed |
| Recovery | Dump restored with identical row counts. Runtime role could not change the schema |
| Read latency | p95 216 ms for search and cart with 20 concurrent users over 25 seconds, no errors |

The three suites exercise the headless conversation, which fills the cart and quotes it. In-chat approvals, swaps, schemas and streaming have dedicated integration and browser tests. Apart from the Claude row, these runs use deterministic parsing and no paid calls. They do not predict hidden-test success or public network latency. To repeat the paid runs use `docker compose --profile live run --rm --build live-checks`. Public HTTPS deployment, a hosted speech provider and off-host backups still need a host and credentials. The embedded MCP card is deferred. See the [evaluation log](EVAL_LOG.md) for failures and fixes.

Food photos are in `web/public/photos/` with their [credits](web/public/photos/CREDITS.txt). Dishes without a photo of that same dish show their name instead.

## Feature status

| Feature | Status |
|---|---|
| Commerce API, the 8 required MCP tools and `POST /api/eval/token` | ✅ Done |
| Genie streaming chat with visible tool calls and live cart | ✅ Done |
| Server-side allergen, diet and budget rules, ₹2,000 second confirmation, injection screening | ✅ Done |
| Owner approval in Account for personal assistant tokens, scoped and revocable tokens, spending limits | ✅ Done |
| Tamper-evident security log with a check in Account | ✅ Done |
| Evaluation suites (official, adversarial, Hinglish, MCP rehearsal, safety, replay) | ✅ Done, offline and reproducible |
| Group orders, multi-kitchen orders, meal plans, price comparison, spending, map tracking | ✅ Done |
| Optional model for messy wording (Claude Sonnet 5.5 through TrueFoundry) | ✅ Done, measured once on 21 December |
| Sarvam voice for Hindi and Hinglish | 🟡 Built and tested with simulated audio; live quality unmeasured |
| Claude Desktop, Cursor and Inspector setup | 🟡 Configurations written; a full desktop trial is still to be recorded |
| Outside-agent rehearsal with a real model | 🟡 Harness ready; only the scripted run is measured |
| OAuth 2.1 sign-in for claude.ai connectors | ✅ Discovery, self-registration, PKCE, consent page, refresh rotation and revocation; covered by `test_oauth.py` |
| MCP Apps cart card | ⬜ Not built |
| Email verification and password reset | ⬜ Not built |

## AI usage log

**Building it.** The project was written with Claude Code (Anthropic's coding assistant, Claude Opus models) as a pair programmer. The developer set the scope, the architecture and every decision on behaviour, reviewed the changes and ran the checks; the assistant drafted code, tests and documents and ran the test suites.

| Date | What AI helped with | How it was checked |
|---|---|---|
| 21 Dec | Plan, Docker scaffold, catalog import, commerce API, MCP server, first Genie, Next.js UI, evaluation suites | Backend tests and the official, adversarial and Hinglish suites on Docker PostgreSQL |
| 21–22 Dec | Visual redesign (design mock-up first, then implementation), sign-in and setup screens, MapLibre maps | Chromium suites at desktop, tablet and phone widths |
| 23 Dec | Research on how the hidden tests judge MCP servers; Day 1 security (owner approval, Unicode hardening, spending limits); Day 2 (security log, scoped tokens, prompts and resources, injection screening, rate limits, voice) | 258 backend tests, MCP rehearsal 153/153, safety 33/33, 9 browser suites |
| 27 Dec | Submission README, architecture data model and trade-offs, demo logins | Seed script run twice against the local stack; links checked |
| 27 Dec | Render deployment: one image, managed PostgreSQL, compressed catalog secret, per-caller rate limits behind Cloudflare; narrated demo video | Render image run locally with root-only secrets; live site passed the eval token, all 8 MCP tools, checkout and cancel |
| 27 Dec | Claude over the live MCP endpoint, added to the demo video | Claude Code with an eval token: order, track and cancel completed; ₹4,090 order refused with CONFIRM_AGAIN; peanut dish refused with BLOCKED |

**At runtime.** Genie can use one model call per message, only to turn the text into a structured search (dish, diet, exclusions, budget). The model gets the message and a JSON schema, nothing else: no tools, no cart, no tokens and no ability to place orders. Measured on 21 December with Claude Sonnet 5.5: about 1.3 s and $0.004 a message. Sarvam speech is opt-in per browser. Without either key the app runs entirely on deterministic code.

## Reference

| Document | Use it for |
|---|---|
| [Agent instructions](AGENTS.md) | Documentation, verification and local commit workflow |
| [Implementation plan](IMPLEMENTATION_PLAN.md) | Milestones, scope, acceptance criteria and deferred work |
| [Architecture](ARCHITECTURE.md) | Service boundaries, tool contracts, data model and checkout sequence |
| [Operations](docs/OPERATIONS.md) | Docker setup, release requirements, monitoring, backup and rollback |
| [Evaluation log](EVAL_LOG.md) | Recording reproducible results and fixes |
| [Threat model](docs/SECURITY.md) | Assistant authority, controls, tests and remaining risks |
| [Research](docs/RESEARCH.md) | Improvements to make before the deadline, by score |

## Local database

From the workspace root with Docker Engine running, use these commands in PowerShell or a POSIX shell.

```sh
docker compose config --quiet
docker compose up -d --wait db
docker compose exec -T db psql -U twiggy -d twiggy -c "SELECT similarity('biryani', 'biriyani');"
docker compose down
```

PostgreSQL is private to Compose at `db:5432`. Copy [.env.example](.env.example) to `.env` to override the initial password. Credentials in the example are for local development only. A normal shutdown preserves the named database volume.

[Infrastructure checks](.github/workflows/scaffold.yml) are configured to validate Compose, Caddy, image builds, migrations and PostgreSQL without publishing the dataset.
