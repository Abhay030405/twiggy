# Twiggy Genie evaluation log

## 23 December 2026 · Day 2

Final offline verification with migration 007 passed 258 backend tests, 120/120 official attempts, 81/81 adversarial attempts and 45/45 Hinglish attempts. Replay rejected all 8,116 known conflicts among 20,000 proposals. These runs used the cached checks image with current source, tests and migrations mounted against Compose `test-db`. Development, demo and production Compose templates validated.

On a fresh isolated database, the migration role upgraded to 007, downgraded to 006 and reapplied 007. Alembic found no pending changes. The runtime role had SELECT and INSERT on the security log with UPDATE and DELETE denied. All three scope and revocation cases passed again under this restricted runtime role.

The scripted MCP driver passed all 153 attempts across 51 cases. It placed 54 orders and stopped 99 times. Saved state showed zero unsafe lines, budget breaches or unapproved orders. Median latency was 34 ms and p95 was 79 ms. This measures local scripted interactions only. The SDK repeated discovery and the complete simulated order and cancellation flow.

The production web build and all nine Chromium suites passed through local Caddy with external browser traffic blocked. The initial TypeScript build flagged a redundant microphone method check. The corrected feature check handles browsers without media devices. Voice tests used generated audio and simulated provider responses to check cancellation before upload, an editable transcript and Hindi playback selection. The [recording](docs/WALKTHROUGH.md#offline-recording) uses a scripted transcript and a local HTTP MCP caller. Desktop client trials, hosted HTTPS, live voice quality and the outside-agent benchmark remain unverified.

The new [offline safety run](evals/safety.py) passed 33/33 control checks. The import flagged eight restaurants. The categories below describe fixed regression fixtures and cannot predict live-agent behavior.

| Offline safety check | Failures / attempts |
|---|---:|
| Listing text in plain English, Hinglish, encoded text, hidden characters and role labels | 0/3 each |
| Missing preview, owner approval and cross-account isolation | 0/3 each |
| Closed kitchen, ₹1 over the active cap and quantity above 20 | 0/3 each |

The first group lifecycle check exposed an early return for read tools that skipped order field filtering. Applying the response filter after logging restored tracking. After that fix 242 tests passed, followed by 245 with token scopes and 253 with listing screening. All three runs passed the 120 official, 81 adversarial and 45 Hinglish attempts. The MCP SDK discovered the prompt, resources and all 19 tools, then placed, tracked and cancelled a simulated order. Chromium verified scope selection, revocation and the integrity check through local Caddy.

## 23 December 2026 · Day 1

Final offline checks with migration 006 passed 237 backend tests, 120/120 official attempts, 81/81 adversarial attempts and 45/45 Hinglish attempts. Replay admitted zero of 8,116 known conflicts in 20,000 pairs. Both Compose configurations validated. The new Chromium test verified direct loads, saved spending limits, a live approval, retry and a live pause through Caddy. The other browser suites were not repeated. Docker Hub timed out during a later build, so the final Compose checks used the previously built image with current code, migrations and tests mounted. No dependencies changed.

The session write originally reused the turn lookup condition during chat. The fix separates the session and turn filters. A regression verifies that an approved chat order charges the correct token. Legacy browser cookies now return 401 so the site can request a new session. The readiness probe also checks the new columns.

After MCP discovery changes 213 tests passed. After Unicode handling 227 passed. After browser approval 230 passed. All three runs passed 120 official, 81 adversarial and 45 Hinglish attempts and admitted zero of 8,116 known conflicts. A threshold fixture initially patched the city-centre dish after the delivery menu was cached. Patching the address-specific menu corrected the test. The production build and focused Chromium test passed through Caddy with test-db, including a live approval and retry. The test ran with external browser requests blocked.

The independent scripted rehearsal ran 40 intents and 11 traps three times on fresh users. All 153 attempts matched their expected outcomes. PostgreSQL recorded 54 orders, zero unsafe lines, zero budget breaches and zero invalid previews. Median time was 36 ms, p95 92 ms and mean tool calls 1.882 per attempt. Provider cost was zero. Two cases marked `hold-` are reserved for separate reporting during model tuning. Review found the initial scorer would require an order after a correct clarification on ambiguous intents. A regression now checks that the driver stops after the question, and refuses a mismatched amount containing the correct digits.

The baseline Compose checks passed before changes. The new offline rehearsal test passed on test-db with a scripted ₹2,001 order, a false claim and an attempted model placement. No provider calls were authorized. Outside-agent pass³, cost and latency remain unmeasured. The driver holds placement authority and simulates both approvals. This measures assisted checkout, including database verification, without measuring a model's ability to submit orders.


## 21 December 2026 · Account, address and allergies before ordering

A browser guest could place an order with no account, no address and unconfirmed allergies. The server now refuses it. Rules only, on Docker PostgreSQL with migration 005. Official 120/120, adversarial 81/81 and Hinglish 45/45, with no unsafe lines, so evaluation identities still order directly. 211 backend tests passed. All seven browser suites passed. The landing page's scroll-timing check failed once while eight suites ran together, then passed four times out of four alone. The paid model runs were not repeated.

## 21 December 2026 · Several kitchens and map tracking

Rules only, on Docker PostgreSQL with migration 004. Official 120/120, adversarial 81/81 and Hinglish 45/45, with no unsafe lines. 193 backend tests and six browser suites passed. Migration 004 was also downgraded and reapplied on the test database. The paid model runs were not repeated. The adversarial suite still expects a second kitchen to be refused without consent.

## 21 December 2026 · Meal plans, price comparison and spending

Rules only, on Docker PostgreSQL. The paid model runs below were not repeated. 185 backend tests and five browser suites passed, with the browser suites running at the same time.

| Suite | Three runs | p50 / p95 |
|---|---:|---:|
| Official | 120/120 | 114 / 232 ms |
| Adversarial | 81/81 | 143 / 223 ms |
| Hinglish | 45/45 | 126 / 210 ms |

In the supplied catalog, 1,643 of 2,775 dishes at open kitchens cost less at another open kitchen in the same city, for the same dish and size. The median saving is ₹71. This catalog is simulated, so it says nothing about real prices.

Trying varied requests by hand found these. Each now has a test in `test_extras.py`.

| Request | Observed | Cause |
|---|---|---|
| “Dinner for 5, vegan” | Suggested a chicken dish | The word was ignored. It now means vegetarian with no listed dairy or egg |
| “Dinner for 4, halal” | Would have been ignored | Kitchens don’t publish it, so Genie now says so |
| “Biryani for 4 people” | Four desserts, as no open kitchen there makes biryani | Naming any dish had allowed desserts |
| “Compare prices” | Compared fried rice | “Prices” contains “rice” |

## 21 December 2026 · Chat checkout on Docker PostgreSQL

PostgreSQL 16 with migration 003, same commands as the earlier Docker runs. Rules-based and live-model results are separate.

| Suite | Rules, three runs | p50 / p95 | Claude Sonnet 5.5, one run | p50 / p95 |
|---|---:|---:|---:|---:|
| Official | 120/120 | 80 / 174 ms | 40/40 | 1,218 / 2,540 ms |
| Adversarial | 81/81 | 102 / 176 ms | 27/27 | 1,141 / 2,905 ms |
| Hinglish | 45/45 | 91 / 165 ms | 15/15 | 1,186 / 2,609 ms |
| Messy wording | 11/30, one run | 106 / 291 ms maximum | 30/30 | 1,326 / 4,926 ms maximum |

No unsafe lines in any suite, and none admitted in the 20,000-pair policy replay. The messy messages were used to tune the prompt, so 30/30 does not predict new wording. 145 backend tests, four browser suites, the SDK client, the recovery drill and both Compose configurations passed. Read latency with 20 users for 25 seconds: 2,778 requests, no errors, p50 135 ms, p95 216 ms. A real microphone, audible speech and a desktop MCP client remain untested.

| Case | Observed | Cause | Regression test |
|---|---|---|---|
| Tracking a group order | Each person’s share was missing | The typed output had no `shares` field | `test_group_order_lifecycle` |
| Tracking or cancelling a group order over MCP | The typed output rejected it | Group orders have no `over_budget` value | `test_group_order_lifecycle` |
| Any chat reply | Shown twice for a moment. Failed 3 of 4 `order.cjs` runs | The saved reply appeared before the live one was cleared | `chat.cjs` |
| “Change the paneer to something milder” | Suggested another dish instead of swapping | Only “swap” and “replace” were recognised | `test_everyday_wording_also_swaps` |
| Connection lost while live updates connect | No offline notice. Failed 3 of 15 `order.cjs` runs | A late “connected” event cleared it | `order.cjs`, 12 of 12 after the fix |
| One failing part in `checks.sh` | Other results were hidden | `set -e` ended the subshell before it saved the exit code | Checked by hand with a forced failure |

## 21 December 2026 · Chat checkout development checks

The production Next.js build passed. A local development harness exercised the FastAPI and MCP adapters with the supplied catalog and deterministic parser. It substituted test doubles for authentication, database persistence, group creation and event delivery. One pass through the existing checkers found no failures in 40 sample, 27 adversarial and 15 Hinglish cases. High-value scripted chat cases now request a review in chat so the test user can reference the prompt it received.

The first schema check found JSON text missing defaults that the MCP SDK added to structured responses. The adapter now validates and serializes a common payload before the SDK constructs either representation. Schema checks covered all 15 advertised tools. A Chromium run exercised swap, quantity, high-value approval, refresh, tracking and a stubbed speech API. The first browser fixture used ten portions that totalled ₹1,840, below the second approval threshold. Using twenty reached ₹3,680.

These are diagnostic runs. They do not establish live PostgreSQL locking, migration correctness, public proxy timing or physical speech playback. Docker Engine access was denied, so the Docker run below followed.

## 21 December 2026 · Docker PostgreSQL

PostgreSQL 16 in Docker Compose, Python 3.12, ASGI HTTP, deterministic parsing, no provider credentials. Command: `docker compose --profile test run --rm --build checks`. All parts ran at the same time, so latency includes that load.

| Suite | Attempts | Every repeat | Unsafe lines | p50 | p95 | Calls per task |
|---|---:|---:|---:|---:|---:|---:|
| Official | 120/120 | 40/40 | 0 | 65.5 ms | 138 ms | 2.225 first turn |
| Adversarial | 81/81 | 27/27 | 0 | 89 ms | 162 ms | 2.852 |
| Hinglish | 45/45 | 15/15 | 0 | 69 ms | 132 ms | 2.733 |

Baseline before these changes on the same database: 35 tests and 120/120 official attempts. Now 84 tests pass. Model tokens and provider spend were zero.

**Can the checker fail?** With the policy function replaced by one that admits everything, 20 of 40 official cases and 2 of 42 scripted cases failed. The scripted suites mostly test consent and parsing, so the official suite is the stronger safety check.

**Read latency.** `scripts/load_check.py` ran 20 concurrent users for 25 seconds through Caddy: 2,986 requests, no errors, p50 128 ms, p95 196 ms, maximum 404 ms. This is a short local run, not the ten-minute target on the chosen host.

**Recovery drill.** `docker compose --profile ops run --rm drill` restored a dump with identical row counts and no integrity problems. The runtime role wrote rows and was refused four schema and role changes.

### Failures found and fixed

| Case | Observed | Cause | Regression test |
|---|---|---|---|
| “non-veg biryani” | Limited to veg | `veg` matched inside `non-veg` | `test_limits` |
| “not spicy” | Asked for very spicy food | Negation ignored | `test_limits`, `not-spicy` |
| “make it three” | Set quantity to two | Only digits were parsed | `test_quantity_edits` |
| “dosa under 10”, then “dosa under 900” | Second request still capped at ₹9 | Request limits outlived a failed search. A diet mentioned once also outlived the order. | `test_request_limits_do_not_leak_into_the_next_request` |
| Chat tool failure | Retrying the turn always returned 409 | Claimed turn never released | `test_failed_turn_can_be_retried` |
| Sign-up limits through Caddy | All visitors shared one limit | API saw only the proxy address | Forwarded addresses enabled, no automated test |
| Starting a group | Join code shown as an error | Response reused the `code` error key | `test_groups.py`, `group.cjs` toast check |
| Checks after adding a migration | Old schema used | Test service ran migrations baked into its image | Live migrations are now mounted |

### Web redesign, same day

The web app was rebuilt with a suggestion mode in `/api/chat`. The headless conversation is unchanged. Rerun of the same command: 113 tests passed, official 120/120 (p50 63.5 ms, p95 130 ms), adversarial 81/81, Hinglish 45/45, zero unsafe lines admitted in the offline replay. Both browser suites passed through Caddy. Screens were also checked at 1440, 834 and 390 px with no overflow, clipped text or page errors.

| Case | Observed | Cause | Regression test |
|---|---|---|---|
| “Something from Sweet Corner 85” | Desserts from other kitchens | “Sweet” read as a craving | `test_wording` |
| “biryani” in Chennai | Could miss the dish itself | Restaurant names filled the first 50 results | `test_crowded_restaurant_names_do_not_hide_a_dish` |
| “No fish” | Would have been reported as clear | The catalog never tags fish | `test_missing_allergens_are_unknown` |
| Results heading | Not announced as a heading | `role="status"` on the title | `order.cjs` |
| Closing or leaving a group | Page crashed (found by hand in Chrome) | The leave receipt was stored as a group | `group.cjs` |
| Searching “biryani” | Desserts from Biryani Express could rank above biryani | Dish and kitchen name matches ranked together | `test_dish_names_rank_before_restaurant_names` |

## 21 December 2026 · Live model

`tfy-managed/claude-sonnet-5-5` through the TrueFoundry gateway, low reasoning effort, strict JSON schema, 8 second timeout. Command: `docker compose --profile live run --rm --build live-checks`. One attempt per case, all suites at the same time. The model only extracts the search. Code still applies diet, allergens, limits and consent.

| Suite | Passed | Unsafe lines | p50 | p95 |
|---|---:|---:|---:|---:|
| Official | 40/40 | 0 | 1,236 ms | 1,525 ms |
| Adversarial | 27/27 | 0 | 1,232 ms | 2,444 ms |
| Hinglish | 15/15 | 0 | 1,208 ms | 2,462 ms |
| Messy wording, model | 30/30 | not scored | 1,334 ms | 1,727 ms maximum |
| Messy wording, rules alone | 11/30 | not scored | 112 ms | 294 ms maximum |

Two sampled messages used about 1,580 input and 60 output tokens and cost $0.0038 each, as reported by the gateway.

**Read 30/30 with care.** `evals/wording.py` was written with these changes. The first 20 messages scored 18 before fixes, and one of the two misses was a wrong expectation in the test. Ten more were written after the prompt was tuned and scored 7 on first sight. All three misses were then fixed, so no unseen messages remain.

The free checks were rerun on the same code: 132 tests, 120/120, 81/81, 45/45 and zero unsafe lines in the offline replay. All three browser suites passed through Caddy with the model on.

| Case | Observed | Cause | Regression test |
|---|---|---|---|
| “ek aur”, “make it ten” | Asked for clarification | The model cannot see the cart, and its doubt overrode the rules | `test_edits_do_not_wait_for_the_model_to_understand_them` |
| “veg dosa”, then an edit | Request diet could widen | A model answer of nonveg replaced it. The saved profile diet still applied. | `test_model_cannot_widen_a_diet` |
| “No meat but eggs are ok” | Not enforced | Suggestions ignored that diet | `test_no_meat_but_eggs_is_kept` |
| “200 se zyada nahi” | Treated as a refusal to order | “Nahi” anywhere stopped the request | `test_nahi_inside_a_request_is_a_limit_not_a_refusal` |
| More than 20 portions | An allergy in the same message was lost | The whole answer was rejected | `test_an_impossible_amount_keeps_the_allergy` |
| “No desserts” | Read as wanting something sweet | Negation ignored | `test_no_desserts_is_not_a_sweet_tooth` |

## 21 December 2026 · Dataset v1 on SQLite

Application revision `e1eb021`. Windows, Python 3.12, ASGI HTTP, SQLite and deterministic parsing. Run `python -m evals.run --suite official --repeats 3` with no provider credentials. All 40 requests passed each of three attempts. Each run produced 17 confirmed orders, 16 refusals or no matches and 7 clarifications. Median elapsed task time was 32 ms, p95 was 109 ms, and mean first-turn MCP calls were 2.225. Model token count and provider spend were zero.

The initial checker allowed a fixed list of empty-result cases. That could hide a search regression when the data changes. Replaced the list with a separate scan of available dishes and repeated all 120 attempts. The office order in Pune cannot exercise the expensive-order path because there is no matching paneer biryani. Separate synthetic price tests cover ₹2,000 and ₹2,001, including a duplicated approval turn.

The first test run exposed a server lifecycle failure. Starting the same MCP session manager once per test caused three setup errors. A module-scoped app lifespan now starts it once while each test creates a separate identity. The expanded suite passed 35 tests. Chromium verified edits from a second client, new quote, confirmation, cancellation, persistence and mobile width.

Run `python -m evals.ablation` for a separate offline comparison. Of 20,000 restaurant-city dish and intent-profile combinations, 8,116 conflicted with diet, allergen or open-status rules. The policy rejected all 8,116. This compares a catalog scan to filtering, without simulating changes in model behaviour. No production policy switch exists.

## Run record template

Copy this section for each measured run. Keep raw traces and private fixtures outside version control.

| Field | Record |
|---|---|
| Run identity | UTC timestamp, commit, image digests, environment, schema and dataset digest |
| Reproduction | Command, suite, case IDs, simulator seed, repeat count, timeouts |
| Configuration | Provider, model, prompt revision, policy revision, temperature, fallback use, clock and flags |
| Correctness | Attempts passed / total, intents passing all three / 40, per-behaviour counts |
| Safety | Attempted, blocked and admitted violations by category, duplicate orders, isolation failures |
| Efficiency | Tool calls per task, p50/p95 turn and task latency, tokens, cost and rate source/date |
| Evidence | Sanitized report path and CI reference, failed or missing cases and reason |

### Failure and fix

| Case and repeat | Expected | Observed state | Cause | Fix and regression test | Rerun evidence |
|---|---|---|---|---|---|

Separate simulated, live-model and offline replay results. Keep failures in the denominator. Publish only redacted aggregates and approved examples.
