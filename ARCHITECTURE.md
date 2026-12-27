# Twiggy Genie architecture

**How Twiggy is built and why.** The [README](README.md) covers setup and results. Sections that describe future hardening say so.

## Implementation status

The [Genie chat architecture](docs/GENIE_CHAT_ARCHITECTURE.md) covers the design and remaining verification for web checkout, swaps, typed MCP results, streaming, tracking and speech. The current implementation is described below.

The application uses a read-only v1 catalog in memory and synchronous SQLAlchemy transactions. Alembic revision 002 provisions the normalized schema: accounts, members, sessions, carts, cart items, previews, orders, order events, turns, stream events and groups. The catalog itself is not in PostgreSQL, so dish and restaurant IDs are validated by the application instead of foreign keys.

Commerce commands work on one account at a time. A write locks the account row, loads its rows, applies the command and saves the difference in one commit. PostgreSQL enforces one cart row per owner and kitchen, quantities of 1–20, one active quote per account and unique order confirmation IDs. A single checkout can cover up to three kitchens. Migration 007 adds a per-account checksum and a [security log](docs/SECURITY.md#decision-history) for commerce decisions. Upgrading from revision 001 keeps profiles, live quotes and orders. A cart without a live quote is emptied, because old rows did not record its restaurant.

Every change appends numbered rows to a per-account event log and sends a PostgreSQL notification with an opaque account key. One listener wakes the affected browser streams. Reconnecting browsers send their last event ID and receive missed events followed by a current snapshot. A ticker persists due order stages once, including after a restart. Guests with no live session are removed hourly.

Group orders lock the group row first, then member accounts in key order. Each member edits only their own lines under their own diet and allergens. Only the host can lock, quote and place. Any change clears the quote.

The app hashes passwords with scrypt and stores only digests of session credentials. Assistant and browser credentials last seven days. Evaluation credentials last 24 hours. REST and MCP share one command service. Genie uses an in-process HTTP transport to reach the Streamable HTTP MCP endpoint. The model adapter can extract constraints. Deterministic code selects tools, checks policy and handles consent. Remote MCP clients such as claude.ai connectors can also sign in with OAuth 2.1 ([oauth](api/app/oauth.py)). A `401` from `/mcp` points them to the discovery metadata. They register themselves, send the person to the `/connect/` consent page and trade a single-use code and its PKCE verifier for an ordinary assistant token with the same scope, limits and owner approval. Still planned: Argon2id, trigram venue suggestions and the embedded MCP card.

## Deployment and code boundaries

```mermaid
flowchart TD
    Browser[Next.js web UI] -->|HTTPS session and SSE| Edge[Caddy]
    External[Inspector, Cursor, Claude, evaluator] -->|HTTPS bearer| Edge
    Edge -->|static assets| Web[Next.js static export]
    subgraph API [One FastAPI process]
        HTTP[REST and SSE]
        MCP[Stateless MCP endpoint]
        Agent[Genie turn handler]
        Service[Catalog, cart, checkout and orders]
        Rules[Pure policy functions]
        Events[Listener and order ticker]
        HTTP -->|chat| Agent
        Agent -->|HTTP MCP client| MCP
        HTTP -->|commerce| Service
        MCP --> Service
        Service --> Rules
        Events --> HTTP
    end
    Edge -->|/api| HTTP
    Edge -->|/mcp| MCP
    Agent -->|message and schema| Model[Optional language model]
    HTTP -->|opt-in voice| Speech[Optional Sarvam adapter]
    Service -->|security decisions| History[Owner security log]
    History --> DB
    Service -->|transaction| DB[(PostgreSQL 16)]
    DB -->|notification| Events
    Events -->|read and persist due transitions| DB
```

Use Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 with synchronous psycopg, Alembic and the official Python MCP SDK. Pin a tested dependency set in a lockfile. Use the [Streamable HTTP binding](https://modelcontextprotocol.io/specification/latest/basic/transports) with JSON tool responses and explicit resource IDs. Keep browser event streams separate from MCP transport. Test the exact mounted path, including absence of unintended redirects.

One process keeps the initial ticker and deployment simple. PostgreSQL owns all state required after a restart. Genie calls a fixed internal URL over async HTTP. Never hold a transaction, DB connection or synchronous worker while waiting for the model or a nested MCP call. Cap simultaneous agent turns so external clients and checkout retain capacity.

## Web application

Use **Next.js App Router and TypeScript** under `web/src/app/`. For the first release, use a [Next.js static export](https://nextjs.org/docs/app/guides/static-exports) served by Caddy. This keeps Node.js in the build stage and leaves FastAPI as the only application server.

Export the page shells at build time. Use Client Components to fetch session-specific data from same-origin `/api` routes and subscribe to `/api/events` after mount. Close the stream on unmount. FastAPI owns cookies, CSRF checks, authentication and all writes. Keep user data and credentials out of generated HTML and browser bundles. Avoid request-time Next.js handlers and Server Actions in this deployment.

Use `/` for the landing page, `/order/` for the app and `/evals/` for the sanitized report. Screens inside the app use the URL fragment (`#/genie`, `#/kitchen/R085`, `#/checkout`), so Back, refresh and direct links work on static hosting. Group invites carry their code as `/order/#join=…`. Browsers never send fragments to a server, and the app removes the code from the address bar.

The landing page shares the app's store and bag. Motion handles its animations. GSAP eases mouse-wheel scrolling by moving the native scroll position, so sticky sections keep working. Do not wrap the page in a transformed scroller. Touch, keyboard and reduced motion use native scrolling.

Browse and Genie share one server cart. Full web turns use the same MCP client as headless turns. Discovery returns a structured comparison, explicit orders and edits can produce a quote, and only an exact affirmative tied to a preview can place an order. The landing demonstration uses read-only mode. The bag screen supplies its own displayed quote and approval stage.

Migration 003 extends `turns` with a session and conversation digest, a request fingerprint and a checkpoint for the latest committed tool effect. Existing account locks serialize approval against the active quote. The first high-value approval records its turn ID. A second answer must reference a prompt containing that first approval. Chat restores up to 20 replies from the current session. Turns expire through the existing daily retention policy. A retry after a partial cart edit asks for reconciliation rather than repeating the change.

## Identity and authorization

| Surface | Identity | Controls |
|---|---|---|
| Web `/api` | Opaque server session | Secure, HttpOnly, SameSite cookie, CSRF protection and origin validation for writes. Rotate at sign-in and revoke at logout. Use [Argon2id for passwords](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). |
| External `/mcp` | Bearer token | Issue `twg_` plus 32 random bytes encoded for transport. Return once, store SHA-256 digest, scope, expiry and revocation. Missing or invalid credential returns 401. Test the challenge and client compatibility against the brief. |
| Genie → `/mcp` | Short-lived user-scoped delegation | Bind to session, user and conversation. Grant the model loop only allowed tools. Keep the placement scope in the trusted confirmation handler. |
| `POST /api/eval/token` | Isolated test identity | Validate `{diet, allergens, city, budget}`, normalize city case, default budget to ₹500, derive coordinates from that city's mean and return `{"token":"…" }`. Rate-limit and expire test accounts after the evaluation window. |

Derive the actor from authentication. Require it in every user-owned repository call. Query by owner and resource together. Return identical not-found responses for inaccessible and unknown IDs. Reject unexpected fields such as caller-supplied owner, unit price, address or preapproval. Never send credentials, full addresses, raw restaurant descriptions or confirmation IDs to the model. Limit sign-up, login, eval provisioning and model calls separately by IP and identity.

## Public tools and services

REST routes below are proposed. Preserve exact required MCP names. Generate both adapters from shared typed request and result models with examples, limits, error codes and next actions. Mark reads and destructive actions appropriately. Tool hints do not enforce policy.

| MCP tool | REST equivalent under `/api` | Minimum contract |
|---|---|---|
| `search_restaurants` | `GET /restaurants` | query, city, cuisine, diet, max_price, min_rating, max_eta_minutes, spice_min/max, open_only, sort_by, limit → eligible dishes, counts, distance, status and ETA |
| `get_menu` | `GET /restaurants/{id}/menu` | restaurant_id → cleaned menu with eligibility reasons, prices and IDs. Separate unavailable items from recommendations. |
| `add_to_cart` | `POST /cart/items` | dish_id, quantity → versioned cart or typed failure with up to three eligible alternatives |
| `view_cart` | `GET /cart` | lines, version, total, ETA and warnings |
| `preview_order` | `POST /previews` | quote, expiry, confirmation_id, destination summary, ETA breakdown and requires_high_value_ack |
| `place_order` | `POST /orders` | confirmation_id, acknowledge_high_value → stable order ID, status and ETA |
| `track_order` | `GET /orders/{id}` | order_id, default latest owned order → timeline and remaining minutes |
| `cancel_order` | `POST /orders/{id}/cancel` | order_id, reason → cancelled or too late |

Add `update_cart_item`, `clear_cart` and `get_profile` first. Add `get_usual`, `get_suggestions` and `create_group_order` with their features. `plan_meal` and `compare_prices` read the catalog in `api/app/catalog/plan.py`, and `get_spending` reads the owner's orders. `fill_cart` applies the same policy to each dish on a copy of the bag, then saves all of it or none. In web chat a yes to a plan only fills the bag. Placement still needs its own approval. A bag may hold up to three kitchens, but only when `add_to_cart` is sent with `separate_kitchen`. Migration 004 allows one `carts` row per kitchen, and each line still references its own. One approval places one order per kitchen in a single transaction. The last order keeps the approved confirmation ID, so a retry finds it, and the others add a suffix to stay unique. The ₹2,000 rule and spending cap use the combined total. `GET /api/orders/{id}/map` returns the kitchen, the destination and the travel times to the owner only. Placement requires three things in this order: a member account, a saved address and a confirmed diet and allergy choice. `cart.missing` returns `SIGN_IN_REQUIRED`, `ADDRESS_REQUIRED` or `PREFERENCES_REQUIRED`. The approval gate, `place_order` and group checkout all call it, so a guest’s own MCP token cannot skip a step. Only accounts created by `POST /api/eval/token` carry the `sandbox` marker that exempts them, and registering clears it. Migration 005 adds `address`, `confirmed` and `sandbox` to `accounts`. The address stays out of the profile, model prompts, URLs and logs. It appears to its owner in the cart, quote and order as `deliver_to`, and group members never receive the host’s. `catalog.nearby` recalculates distance and time from the address. An order stores its own destination, so a later move does not change it. Registering upgrades the guest account in place, then revokes every earlier session. Group joining, editing and checkout are web endpoints under `/api/groups`. Accept case-insensitive catalog IDs after canonicalization. Treat opaque tokens and confirmation IDs as case-sensitive. Bound response sizes and include a continuation cursor where needed.

A blocked command returns a stable code, a human explanation and a next action. Example for an illustrative request with no eligible substitutes in that restaurant:

```json
{
  "code": "ALLERGEN_CONFLICT",
  "message": "This dish lists shellfish. Your cart has not changed.",
  "alternatives": [],
  "next_action": "search_restaurants"
}
```

### High-value assistant approval

Migration 006 distinguishes web, evaluation and assistant credentials and adds a per-preview decision. Stateless MCP records advertised elicitation capability on the token at initialization or in request metadata. Once enabled it cannot be downgraded for that token. An order above ₹2,000 with the acknowledgement flag creates a pending decision under the account lock. URL clients receive MCP error -32042 with the fixed Account URL. Form-only clients get a direction to Account. The URL carries no credential or approval. The signed-in owner reviews the current preview and submits a decision using a browser session. Decline invalidates the preview. Approval permits a retry by the same token, subject to the original version, expiry, policy and idempotency checks.

A personal assistant token always waits for the owner's decision in Account above ₹2,000, whether or not its client advertises elicitation. Only evaluation tokens keep the two-confirmation contract with a self-reported acknowledgement, because their sandbox users have no signed-in browser to ask. The order snapshot records the approval source.

### Connected assistants

`POST /api/token` takes an optional name and cumulative scope. Settings live in the session guard. The read scope can query profile, history, catalog, bag and tracking. The cart scope adds bag edits and previews. The order scope adds placing, cancelling, opening groups and chat. The owner's browser lists active grants through `GET /api/assistant/tokens` and removes one with `DELETE /api/assistant/tokens/{ref}`. The opaque reference cannot authenticate. Revocation closes a waiting approval bound to that credential. Evaluation tokens retain all commerce operations.

### Assistant limits

The signed-in browser sets limits with `PUT /api/assistant/limits`. The profile holds the settings and each session holds its own usage. Placement checks the combined total and kitchen count under the account lock. The daily counter uses Indian local time. An exact retry returns the saved result without another charge. An aborted transaction saves no charge. These counters bound gross placed orders, including cancellations.

Five BLOCKED tool results in a rolling minute pause writes for that private token for 180 seconds. The server emits an account event and includes the latest pause end time in state snapshots. Expired pauses clear on read. Browsers remain usable. Evaluation tokens allow 100 orders per hour, ₹1,000,000 per day and per bag, and 100 refusals in a minute. The general cart cap still applies.

## Data model

PostgreSQL holds every piece of state that must survive a restart. The read-only v1 catalog (restaurants and dishes) is loaded into memory at start-up, so its IDs are checked in code rather than by foreign keys. This is the schema at Alembic revision 008.

```mermaid
erDiagram
    accounts ||--o| members : "signs in as"
    accounts ||--o{ sessions : "issues (browser, assistant, eval)"
    accounts ||--o{ carts : "one per kitchen"
    carts ||--o{ cart_items : contains
    accounts ||--o| previews : "one active quote"
    previews ||--o| orders : "confirmation_id authorizes"
    accounts ||--o{ orders : places
    orders ||--|{ order_events : "timeline"
    accounts ||--o{ turns : "chat turns"
    accounts ||--o{ events : "live update log"
    accounts ||--o{ security_log : "hash-chained decisions"
    oauth_clients ||--o{ oauth_grants : "sign-ins"
    accounts ||--o{ oauth_grants : "allows"
    accounts ||--o{ groups : hosts
    groups ||--o{ group_members : has
    group_members ||--o{ group_items : picks
    groups |o--o| orders : "places one"

    accounts {
        string key PK
        json profile "city, diet, allergens, budget, limits"
        json address
        bool confirmed "allergies confirmed"
        bool sandbox "eval identity"
        int version "cart revision"
        json audit_head "seq and checksum of last log entry"
    }
    sessions {
        string key PK "SHA-256 of the token"
        string owner FK
        bigint expires
        json guard "kind, scope, elicitation, pause"
    }
    cart_items {
        string owner PK
        string dish_id PK
        string restaurant_id
        int quantity "CHECK 1-20"
    }
    previews {
        string confirmation_id PK
        int cart_version
        int total "CHECK > 0"
        float expires_at "5 minutes"
        string first_yes "turn of the first approval"
        json approval "owner decision above 2000"
        json snapshot
    }
    orders {
        string id PK
        string confirmation_id UK "one order per quote"
        int total
        bool cancelled
        json snapshot "lines, address, kitchens"
    }
    security_log {
        bigint seq PK
        json entry "decision and previous checksum"
        string checksum
    }
    oauth_clients {
        string id PK "registered by the client"
        json redirect_uris
    }
    oauth_grants {
        string id PK
        string challenge "PKCE S256"
        string code_hash "single use"
        string refresh_hash "rotated on refresh"
        string access_key "session it issued"
    }
```

The constraints do real work. A unique `confirmation_id` on orders makes `place_order` idempotent. Quantity and total checks reject impossible lines even if code has a bug. Every write locks the account row first, so two tabs, Genie and an outside agent can't interleave on one cart.

### Storage design notes

Some notes below describe planned hardening, such as trigram search and versioned profiles; the status section above says what is built.

- **Identity** — version profiles when diet, exclusions, city or destination change. Keep sessions and tokens separately revocable. Index token digest uniquely.
- **Catalog** — preserve dataset IDs. Check price, spice and prep bounds. Index city and availability, trigram name search and tagged exclusions. Store cleaned text and flags separately from restricted raw input.
- **Cart** — enforce one open cart per user via partial unique index, unique `(cart_id, dish_id)` and quantity checks. Use composite foreign keys to keep lines in the cart restaurant. Store active constraints, revision and versioned mutation history for evals.
- **Preview and order** — store owner, cart ID and version, profile revision, policy revision, expiry, consumed time and canonical quote snapshot. Orders retain the item and address snapshot and a unique non-null confirmation reference. Add a unique cart reference if checkout closes the cart permanently.
- **Agent and events** — enforce unique `(conversation_id, client_turn_id)`. Store quote reference, approval stage and distinct approval turn IDs. Deduplicate order events by order and status. Persist a per-user stream cursor with durable changes. Limit sensitive data retention.

## Checkout and concurrency

The preview is a quote. Its existence alone does not establish human consent.

```mermaid
sequenceDiagram
    actor User
    participant Genie as Genie controller
    participant MCP as MCP service
    participant DB as PostgreSQL
    Genie->>MCP: preview_order
    MCP->>DB: Validate and save quote for 5 minutes
    MCP-->>Genie: Quote, revision, expiry and amount
    Genie-->>User: Show server quote and ask
    User->>Genie: Explicit affirmative turn
    opt Amount above ₹2,000
        Genie-->>User: Repeat exact amount and ask again
        User->>Genie: Distinct affirmative turn
    end
    Genie->>MCP: place_order with bound quote
    MCP->>DB: Lock, recheck, insert order, close cart and emit event
    DB-->>MCP: Commit
    MCP-->>Genie: Stable order ID
    Genie-->>User: Show order and timeline
```

**Preview.** Generate `cnf_` plus 128 random bits. Use a canonical serialization of ordered dish IDs, quantities, current unit prices, restaurant, destination, total, ETA inputs, cart version and constraint revisions. Persist a digest and the quote the user saw. Changing a line and then reverting it still advances the version. Expire at database time plus five minutes.

**Genie.** Bind the pending approval to actor, conversation and preview. Atomically advance the approval stage only for a new, matching user turn. A duplicated first turn cannot supply the second approval. Check stored approvals in the placement service for delegated Genie credentials. Persist the pending command so a lost reply can be recovered with the same confirmation ID.

**Independent MCP.** Require the owner’s valid quote and `acknowledge_high_value=true` above ₹2,000. Explain the second prompt in the tool description and error. External assistants control their own conversation. A boolean and quote ID cannot prove the user answered twice. If real-money orders are introduced, require a separate authenticated user approval screen bound to the quote before external placement.

**Placement transaction**

1. Locate the quote by actor and ID. Acquire locks in consistent order across all writers — profile, original cart, preview, then relevant catalog rows in sorted order. Re-read after locking. Include closed carts for retry lookup.
2. If already consumed, return its existing order even after expiry. Otherwise reject expired, closed or changed state. Use the database clock after lock acquisition.
3. Reprice using authoritative rows. Check hours policy, diet, exclusions, explicit limits, quote digest, approval stage and high-value acknowledgement. Return `CART_CHANGED` or `PREVIEW_EXPIRED` with a re-preview action when appropriate.
4. Insert the order, mark the quote used, close the cart, save the initial timeline event and enqueue its stream change in **one commit**. Issue no network calls inside the transaction.
5. Return the committed ID. If the response is lost, retry the same quote. Two different valid previews for a single cart must still yield one order because the first transaction closes that cart. For add/edit commands use owner-scoped idempotency keys and expected versions where available. Without a retry key, reread before retrying a non-idempotent add.

## Key trade-offs

| Decision | Why | What it costs |
|---|---|---|
| **The model never gets tools.** It only turns a message into a structured search; code chooses and calls the tools. | An injected listing or a confused model can't add, change or place anything. Every guardrail is ordinary, testable code. This is the dual-LLM idea from [CaMeL](https://arxiv.org/abs/2503.18813). | Genie is less free-form than a tool-calling agent, and unusual requests fall back to a clarifying question. |
| **Rules first, model optional.** Deterministic parsing answers when no key is set or the provider fails. | The demo and the hidden tests never depend on a third party being up. Evaluations are reproducible at zero cost. | Rules alone read 11 of 30 messy messages; the model reads 30 of 30. |
| **One FastAPI process for REST, MCP, chat and the order ticker.** | One deployable unit, one transaction model, no queue to run. Genie reaches MCP through the same HTTP endpoint outside agents use, so both paths are tested together. | Scaling out needs the ticker moved to a single leader first. Rate limits are kept in process memory. |
| **The catalog lives in memory, not in PostgreSQL.** | The v1 dataset is read-only and small, so search is fast and needs no index tuning. | Dish IDs can't be foreign keys; the application validates them. |
| **Stateless Streamable HTTP MCP.** | Any client can call any instance, retries are safe, and there is no session to lose. | Client capabilities such as elicitation are remembered on the token instead of the MCP session. |
| **Owner approval only for personal tokens.** Eval tokens keep the agent's second acknowledgement. | Real accounts get proof that a person approved; the brief's automated flow still works for sandbox users, who can't reach a real account. | A sandbox agent can approve its own high-value test order, by design. |
| **Static Next.js export behind Caddy.** | No Node server in production; FastAPI is the only application server and owns every cookie and write. | No server-side rendering of personal pages. They load after mount, behind a short skeleton. |
| **Simulated payment and delivery.** | Lets the whole order life cycle be tested and tracked without a payment provider. | No refunds or payment failures to model beyond cancellation. |

## Tracking, events and degradation

At placement store UTC transition instants for PLACED, ACCEPTED (+20 seconds), PREPARING (+45 seconds), OUT_FOR_DELIVERY (+longest prep) and DELIVERED (+prep and travel). Scale simulated offsets by a positive `SIM_SPEED` once. Preserve quoted real-world ETA separately. Under the order lock, cancel only while the clock-derived state is PLACED or ACCEPTED. At exactly the preparation instant cancellation fails. CANCELLED is terminal.

The ticker persists missing transitions in time order after a restart. A [PostgreSQL notification](https://www.postgresql.org/docs/16/sql-notify.html) carries only an opaque wake-up ID. Allocate stream sequence numbers by locking the user's stream row in the same transaction as the change. Fetch authorized rows after the last delivered cursor on reconnect and periodically after missed wake-ups. If history expired, refetch cart and order snapshots. Never hold a DB connection per browser stream.

Use `POST /api/chat` for turns and `GET /api/events` for authenticated SSE. Persist `cart-updated`, `confirm-required` and `order-status`. Keep `text-delta`, `tool-start` and `tool-end` transient, with a saved final response for refresh. Heartbeat every 15 seconds and disconnect slow consumers with a bounded queue. Test timing through the public proxy.

On LLM failure keep manual browsing, cart and tracking available. If PostgreSQL fails, fail readiness and reject writes. If the ticker stalls, reads still derive status from time. Add replicas only after measured saturation. Before scaling out, coordinate the ticker via a database lease, share rate limits and test multi-worker SSE replay. A single VM remains a single point of failure.
