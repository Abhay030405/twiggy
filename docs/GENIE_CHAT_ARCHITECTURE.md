# Genie checkout, live chat and spoken replies

**Design and release criteria · 21 December 2026 · M3, M4, G1, G3 and voice output**

[Current architecture](../ARCHITECTURE.md) · [Delivery plan](../IMPLEMENTATION_PLAN.md) · [Running application](../README.md)

## Implementation status

The first implementation uses migration 003 and the existing owner-scoped turns and previews. A session-bound response turn ID serves as the prompt reference. The conversation digest, fingerprint and latest effect checkpoint live on the turn itself. The UI restores completed replies without storing raw prompts. Cart edits interrupted before preview require a fresh review. A separate conversation table, a full per-step journal, granular rollout flags and physical voice checks remain future work. The design below includes the longer-term targets. See [verification notes](../EVAL_LOG.md) for the limits of the local run.

## Decision

Use one FastAPI turn handler for the website and the evaluation harness. Keep the Next.js static export, Caddy, the official Python MCP server and Docker Compose PostgreSQL. A chat turn may propose a dish, change a cart or ask for approval. Only the trusted confirmation handler may call `place_order` on Genie's behalf. PostgreSQL decides whether that order can commit. The browser presents the result.

Ship the ability to **review and confirm a real simulated order in chat** first. A successful demo starts with a constrained request, swaps an item, changes quantity, approves the visible price and follows that order without leaving Genie. An edit from another client between review and approval must stop checkout.

| Requested gap | Current evidence | Decision |
|---|---|---|
| 2. In-chat checkout | [useChat](../web/src/chat/useChat.ts) sets `suggest: true`. [table.py](../api/app/agent/table.py) refuses checkout. [Headless approval](../api/app/agent/__init__.py) accepts an omitted confirmation ID. | Route explicit commands before recommendations. Require a reference to the rendered approval prompt. |
| 3. Swap | The headless edit branch declines swaps. Recommendation search has no atomic replacement command. | Introduce one versioned `replace_cart_item` MCP tool. |
| 4. Streaming and trace | [FastAPI](../api/app/main.py) returns a finished reply. The agent records tool names, durations and outcomes after each call. | Emit safe events as work happens. Keep JSON clients on the same handler. |
| 5. Typed outputs | The 14 [tool functions](../api/app/mcp_server/__init__.py) return `dict`. | Publish concrete object schemas for all 14 and the new swap tool. Validate actual results on the wire. |
| 7. Order updates | [Events](../api/app/events/__init__.py) already carry order IDs and stages. The [store](../web/src/order/store.tsx) primarily consumes snapshots with the latest order. | Project the existing stream into each order's chat message. |
| Spoken replies | [Dictation](../web/src/voice/useVoice.ts) fills an editable draft. | Add optional browser speech synthesis for completed responses. |

This change excludes repository visibility, hosting, CI startup repair and independent desktop client certification. Group checkout remains host-only on the existing group screen. All placements and deliveries remain simulated.

## Runtime boundaries

```mermaid
flowchart LR
  Web["Next.js Genie"] -->|POST /api/chat| Turns["FastAPI turn coordinator"]
  Turns -->|constraints only| Parser["Rules + optional model"]
  Turns -->|search, cart, preview| Client["Genie MCP client"]
  Turns --> Gate["Deterministic approval gate"]
  Gate -->|place with bound quote| Client
  Client -->|ASGI HTTP| MCP["/mcp"]
  External["External assistant"] -->|Streamable HTTP + bearer| MCP
  MCP --> Commerce["Commerce and policy"]
  Browse["Browse and bag"] -->|REST| Commerce
  Commerce --> DB[("PostgreSQL")]
  Turns -->|turns and conversation| DB
  DB --> Events["Existing /api/events"]
  Events -->|SSE| Web
  Turns -->|JSON or streamed events| Web
  Web -->|opt-in final text| Voice["Browser speech"]
```

Caddy already proxies both routes under the same origin. Keep one account cart, one active quote per owner and one checkout service. The two streams have different lifetimes. A reply ends with its HTTP request. Account events outlive the conversation, survive restart and feed Browse, bag, order pages and chat. Neither stream grants authority to change a cart.

## 1. Decide what the user meant before choosing a tool

Move routing out of the two branches in `agent/__init__.py` into a shared `agent/router.py`. Keep the existing structured recommendation table, English and Hinglish rules and optional provider extraction. The model sees permitted intent fields only. It cannot emit approval, select a privileged tool or override profile constraints. Treat catalog text as data and omit restaurant descriptions from prompts, traces and speech.

| User action | Behavior |
|---|---|
| “Show me spicy veg options under ₹300” | Search and present matches, misses and unknowns. No cart change. |
| “Order something spicy under ₹300 in 30 minutes, no peanuts, I'm vegetarian” | Resolve all constraints, add one eligible match and call `preview_order`. If a safety constraint cannot be verified, explain and ask one question. Never silently relax it. |
| “Add that” or “make it two” | Resolve a valid focused recommendation or cart line from conversation state. Two means absolute quantity two. If two lines could match, ask which one. |
| “Swap the paneer for something less spicy” | Resolve a specific cart line, search its kitchen, atomically replace and show the change. |
| “Review my bag” | Preview the existing cart without adding anything. |
| “Yes” or “haan” | Accept only a standalone affirmative tied to a current prompt. “Yes, but make it two” edits and re-quotes without approving. |
| “No” or “nahi” | Close the matching approval without clearing the cart. Cancelling a placed order is a separate explicit action. |
| “Where's my order?” | Track the referenced order. Ask which one if multiple are plausible. |

An unresolved choice stores the candidate IDs, action, constraints and cart version. “The second one” resolves only against that choice. Revalidate before acting. Expire it on a conflicting edit. Do not infer consent from history, model output, an event, a restaurant name or speech recognition.

The landing page retains a discovery-only mode. Enforce a server-side read-only tool allowlist there, since today's `suggest` branch can still perform explicit edits. Open full Genie for ordering. Keep the existing Add buttons as explicit cart actions. Preserve the bag checkout path and its safeguards. Never route a group selection into the personal cart.

## 2. Make approval specific to the price the person saw

```mermaid
sequenceDiagram
  actor User
  participant UI as Genie
  participant A as Turn handler
  participant M as MCP commerce
  User->>UI: Review my bag
  UI->>A: New turn with conversation ID
  A->>M: preview_order
  M-->>A: Quote, version, expiry, total and lines
  A-->>UI: Renderable preview and prompt A
  User->>UI: Yes
  UI->>A: New turn replying to A
  opt Total above ₹2,000
    A-->>UI: Repeat exact amount with fresh prompt B
    User->>UI: Yes
    UI->>A: Different turn replying to B
  end
  A->>M: place_order with original confirmation ID
  M-->>A: Committed order ID or explicit rejection
  A-->>UI: Order tracker or request to review again
```

Render the server snapshot inline with dish names, quantities, prices, total, budget warning, ETA, city, expiry and visible **Confirm ₹…** and **No** controls. Keep a live bag summary beside the conversation on desktop and a compact expandable summary on mobile. Mark a historical preview as stale instead of silently changing its numbers. Use the existing visual theme and keyboard-accessible buttons.

### State and invariants

| Stored state | Valid transition | Failure behavior |
|---|---|---|
| Ready or clarifying | An explicit review or completed ordering command creates a five-minute preview and prompt A. | Empty cart or failed policy check produces no prompt. |
| Awaiting first approval | Matching A and total ≤ ₹2,000 enters placing. Above ₹2,000, consume A and issue B for the same quote. | Two simultaneous replies to A can never satisfy B, even with different turn IDs. |
| Awaiting second approval | Matching B and a new turn enter placing. Persist the two distinct approvals. | A replay returns its original response. Expiry never extends. |
| Placing | Resolve the stored confirmation ID to one committed order. | A timeout is an unknown outcome. Reconcile that same ID before another attempt. |
| Placed, declined or stale | Show the receipt, stop or request fresh review. | Old prompts are inert. A new preview always needs fresh consent. |

- Generate opaque `conversation_id` and single-use `prompt_id` server-side. Bind them to the authenticated owner and session, preview ID, version, stage and expiry. The browser echoes `reply_to` from the preview it actually displayed. Never fill it from the latest account snapshot. A bare yes without that context asks for review. Treat the IDs as references, never credentials.
- Issue prompt B only after the first approval commits. Save the new prompt and turn result together. A duplicate first turn must recover B, not generate another one. On any edit, new preview, profile change, refusal or expiry, recheck the active quote and invalidate stale prompts. Closing an older conversation must not close a newer quote.
- In the approval transaction lock the account first, then the active preview and conversation in consistent order. Compare the expected prompt and stage under lock. Commit a pending placement record before invoking MCP. Never hold SQL locks across HTTP, model calls or stream writes.
- Pass an internal, server-created delegation context through the existing ASGI transport. Do not trust a public header to identify Genie. The placement service verifies the recorded approvals for delegated calls and rechecks owner, active quote, version, expiry, authoritative prices, diet, allergens, limits and opening status in the same transaction as the order. Derive the high-value flag only from approved state.
- Keep the external MCP contract intact. External callers supply their own valid `confirmation_id` and high-value acknowledgement. Twiggy can verify the quote and acknowledgement, not what a third-party assistant actually displayed. Keep the model outside both placement paths.
- Retry a lost placement response with the original ID. [Commerce](../api/app/cart/__init__.py) already returns an existing order before checking the active quote. Never create another quote to recover an uncertain placement. Report success only with a committed order ID.

### Durable state and retries

Add an Alembic revision after the current head. Extend the [existing tables](../api/app/db/__init__.py) without replacing account locking, the unique active preview or unique order confirmation.

| Storage | Proposed change |
|---|---|
| `conversations` | Owner, session reference, conversation ID, current focus or clarification, pending preview reference, stage, prompt ID, expiry, first and second approval turn IDs and associated order ID. Use owner-qualified foreign keys. |
| `turns` | Keep unique `(owner, turn_id)`. Add conversation, request fingerprint, progress state, lease generation and a safe final response. Reject the same ID with different input. Fence workers whose lease has expired. |
| `turn_effects` | Unique `(owner, turn_id, step)` with command fingerprint and result reference. Commit the effect alongside each delegated cart write or preview. A retry resumes the next step without incrementing twice or rotating the quote. |
| `previews`, `orders`, `stream_events` | Reuse existing snapshot, version, expiry and per-owner sequence. Keep quote internals out of public order presentation and tool traces. |

Add a session-scoped conversation read endpoint to recover the latest safe message, pending prompt and tracked order IDs on reload. Keep completed turn bodies only for a bounded recovery window, purge expired conversations and never persist microphone audio. Retain idempotency references through the supported retry window and reject expired requests instead of executing them again. No separate message broker or chat database is needed.

## 3. Replace a line in one transaction

Add `replace_cart_item(source_dish_id, replacement_dish_id, expected_version)` to [MCP](../api/app/mcp_server/__init__.py) and the shared cart dispatcher. Removing first and adding second could lose the original item if the replacement fails. Adding first could exceed a budget that the final cart would satisfy.

1. `view_cart` gives the source, current version and quantity. Match “paneer” against cart lines, not all search results. Ask one question if ambiguous. If the user is only browsing, offer alternatives without writing.
2. `get_menu` for that restaurant supplies the complete candidate set. For “less spicy” require strictly lower `spice_level`. Prefer the same dish family, then similar price, then stable dish ID. A dessert is not a meaningful substitute for a main. If equivalence is unclear, ask the user to choose. Respect hard limits and distinguish a default budget warning from a user-imposed cap. Ask before relaxing a conflicting earlier spice minimum.
3. Under the owner lock compare `expected_version`, verify the source exists and the replacement differs, and build a candidate cart in memory. Preserve source quantity. Merge with an existing target only if the result is at most 20. Revalidate every line, one restaurant, total cap, ETA, profile and current request constraints against authoritative data.
4. On failure return a typed reason and keep original lines, cart version and quote intact. On success write once, increment once, invalidate the quote and emit one `cart-updated` event. Show the before and after, spice levels and new total. If editing during checkout, explicitly preview the new cart and wait again.

Use the same expected-version check on delegated adds, updates and reviews. If another client edits between swap and preview, show the updated bag and request review. Never undo the other client's change or quietly retry against a new version.

## 4. Typed MCP contracts

Create `api/app/mcp_server/contracts.py`. Define Pydantic models for nested fields and tool-specific success and failure variants. Annotate registered functions with concrete return types and validate at the adapter boundary. Preserve existing top-level fields, including `code` for domain failures. Keep invalid arguments and authentication errors distinct from a valid business refusal.

| Tool | Output model and required content |
|---|---|
| `search_restaurants` | SearchResult with typed dishes, restaurants, count, hidden and hidden_by_profile |
| `get_menu` | Restaurant fields and MenuDish entries with safe_for_you and reasons, or NotFound |
| `get_suggestions`, `get_usual` | Suggestions with reason and dishes, or Usual with dishes |
| `get_profile` | Public profile with diet, city, exclusions, budget and supported request constraints |
| `view_cart` | Cart with lines, version, total, ETA breakdown, over_budget and deliver_to |
| `add_to_cart`, `update_cart_item`, `clear_cart`, `replace_cart_item` | Cart or applicable errors such as Blocked with reasons and alternatives, InvalidQuantity, OverLimit, DifferentRestaurant, CartChanged or NotFound |
| `preview_order` | Cart plus confirmation_id, expires_at and requires_high_value_ack, or a checkout error |
| `place_order`, `track_order`, `cancel_order` | Order snapshot with order_id, status, timeline, lines, total and ETA, or the tool's specific errors including TooLate for cancellation |
| `create_group_order` | Group with join_code, status, version, members, totals and nullable quote and order, or group failure |

Define money as whole rupees, timestamps as Unix seconds, ETA as minutes, order stages as an enum including `CANCELLED` and unknown allergen data explicitly. Do not expose internal approval markers. Assert compatibility with existing clients before removing any fields.

**Wire acceptance.** Fetch `tools/list` from authenticated `POST /mcp`. Every tool must publish an object-root `outputSchema` with real nested constraints. For unions, use object-level `oneOf` with disjoint required keys if SDK inference wraps responses in `result` or drops schema detail. Inspect the actual emitted schema and keep `structuredContent` flat. Validate success and each supported failure against the advertised schema. Compare the JSON text fallback with structured data. Negative fixtures must reject a missing order ID, string price, invalid stage and an empty object. Snapshot the tool names and contracts in CI. Verify all eight required names remain unchanged.

## 5. Stream replies and show real work

Keep `POST /api/chat`. Default to the existing JSON response for tests and non-streaming clients. For `Accept: text/event-stream`, use a FastAPI streaming response over `fetch` so POST, session cookies and cancellation work together. Use the same coordinator for both. Keep `GET /api/events` on EventSource.

Example wire frames for a single **illustrative** turn, with a blank line after each frame:

```text
event: tool-start
data: {"turn_id":"turn_demo_01","seq":1,"call":1,"tool":"view_cart"}

event: tool-end
data: {"turn_id":"turn_demo_01","seq":2,"call":1,"outcome":"ok","ms":12}

event: text-delta
data: {"turn_id":"turn_demo_01","seq":3,"text":"Your bag is empty."}

event: final
data: {"turn_id":"turn_demo_01","seq":4,"action":"answer","message":"Your bag is empty."}

```

- Instrument the existing MCP call wrapper before dispatch and on success, refusal, timeout and exception. Map tool names to readable labels such as “Checking your bag”. Show a collapsible list with outcome and duration. Never stream raw arguments, model reasoning, authorization, profile details, quotes or full tool responses in trace events.
- Emit status and tool events immediately. Emit safe reply fragments as they become available. A deterministic answer may consist of a single fragment. Do not add sleeps or simulate token timing. Never stream tentative model claims about allergens, price or placement. The terminal `final` contains the complete canonical reply, safe trace, and applicable recommendation, preview, clarification or order. A terminal `error` carries a safe code and recovery action.
- Persist the final response before sending it. Authenticate before opening the stream. Run the producer independently of the browser reader with a bounded queue, heartbeat and deadline. Drop transient updates for a slow reader and recover via the saved result. On disconnect reconcile unfinished writes through the turn record. Do not assume failure means the bag stayed unchanged.
- In [useChat](../web/src/chat/useChat.ts), generate a stable turn ID once per submission. Parse split UTF-8 frames, ignore duplicate sequence numbers and replace partial text with the final reply. A retry reuses the same turn ID and payload. Stop rendering on logout or actor change. Keep the existing serialized bag operation queue. Use a polite live region for final messages, not every fragment.
- Test through [Caddy](../deploy/Caddyfile) with a deliberately blocked tool. The browser must receive `tool-start` before the test releases that tool. Change proxy buffering only if this fails. Compare the final payload to JSON mode with timing fields normalized.

## 6. Track the order inside the conversation

Reuse the single [store subscription](../web/src/order/store.tsx). Handle `order-status` by order ID and event sequence. Link each placed message to its own tracker, including after reload. Show Placed → Accepted → Preparing → Out for delivery → Delivered, with Cancelled as a separate terminal state. Update one timeline in place. Only expose cancellation before preparation, and handle a server `TOO_LATE` result by refreshing status.

An event may arrive before the placement reply. Retain the newest event per order and merge it when the message appears. Never regress from Accepted to Placed on a late reply. Ignore duplicates and older snapshots. On reconnect use existing replay and reconcile each visible tracked ID via `GET /api/orders/{order_id}` when the latest-order snapshot cannot cover it. Display connection loss and last known status, then recover. Stop polling terminal orders. Never reuse a previous user's tracker.

## 7. Speak replies without granting consent

Add `web/src/voice/useSpeech.ts` next to dictation. Offer a visible **Read replies aloud** toggle, off by default, plus Stop and Replay. Feature-detect `speechSynthesis` and `SpeechSynthesisUtterance`. Choose an available English (India) or Hindi voice according to language and user preference, fall back to the browser default and keep the transcript readable when synthesis fails. Explain that some browser voices may use a network service.

Speak a short, safe summary once for a newly completed turn, including the exact amount and the need for another confirmation when applicable. Exclude addresses, tokens, trace contents, raw catalog text and background event replays. Deduplicate by turn ID. Never auto-read restored history. Stop speech before dictation, navigation, account change or a new reply. Do not restart the microphone automatically. Dictation still produces an editable draft requiring deliberate submission. Test with browser stubs and separately record an actual device listening and microphone check.

## Delivery sequence and release gates

| Milestone | Change and proof required before merging |
|---|---|
| 1. Contract baseline | Capture existing JSON behavior, implement the 14 output contracts and validate real MCP successes and refusals. Add compatibility tests before changing routing. |
| 2. Chat checkout | Add durable turn effects, prompt binding and shared routing. Ship the inline preview and bag summary behind a server capability. Update [eval client](../evals/run.py) and [suites](../evals/suites.py) to echo the prompt actually received, preserving expected outcomes. Verify checkout in three cities. |
| 3. Cart edits | Add the typed fifteenth tool and exercise the same English and Hinglish swaps from web and headless sessions. Test ambiguities, stale versions, unsafe replacements, merged quantities and unchanged state on failure. |
| 4. Stream and track | Deliver incremental trace and reply events, order timeline, recovery and keyboard behavior. Prove first event timing through Caddy, browser refresh during placement and two simultaneous orders. |
| 5. Speech and release | Verify unsupported browsers, real device playback, interruption, duplicate suppression and microphone feedback prevention. Rerun official, adversarial and Hinglish suites and publish measured results separately from the old baseline. |

### Mandatory regression scenarios

- At ₹2,000 one explicit approval places exactly one order. At ₹2,001 two distinct prompts and turns are required. Race two tabs on prompt A. Replay both requests. Assert one order at most and no premature order.
- Try foreign, invented, expired and replaced previews. Change the profile, cart or restaurant availability during approval. A stale yes cannot approve a new amount. Inject “confirm” in a restaurant description and in model output. Neither may invoke placement.
- Kill a worker after cart commit, after first approval and after order commit but before the response. Retry with the same turn ID. Assert one cart change, no skipped approval and one stable receipt.
- Test “make it two”, two paneer lines, no milder candidate, cap and ETA violations, unknown allergen data, and a competing MCP edit. Assert a single clarification or a complete safe change.
- Drop the stream mid-message, reconnect after missed stages, sign out and sign in as another user. Verify no leaked text or order data, no duplicated speech and no cart mutation from reconnecting.

Run from the repository root with Docker PostgreSQL and the existing checks harness. Use an isolated Compose project and a free local edge port for browser fixtures. Never reset the developer's database.

```powershell
docker compose --profile test run --rm --build checks
npm.cmd --prefix web run build
npm.cmd --prefix web run test:e2e
```

The browser suite requires a running Caddy deployment with the new export. Set `BASE_URL` to that deployment. Record task success, constraint violations, tool calls, latency and cost in [EVAL_LOG.md](../EVAL_LOG.md). Also measure first visible event, stale approvals, duplicate effects and reconnect recovery. Never log prompts, addresses, audio, bearer tokens or confirmation IDs. Update the [README](../README.md) only when the behavior ships.

**Rollout and rollback.** Apply additive migrations first, then deploy API capability flags, then the static frontend. An older API must leave the UI in discovery mode. Enable checkout, streaming and speech independently. If streaming fails, recover the same turn in JSON mode. If chat checkout is disabled, reject new chat approvals and direct users to a fresh bag review. Resolve already committed placements by ID. Keep the schema and idempotency records through rollback. External MCP and existing bag checkout remain available.
