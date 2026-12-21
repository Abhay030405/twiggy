# Twiggy Genie evaluation log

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
