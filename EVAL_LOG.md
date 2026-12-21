# Twiggy Genie evaluation log

## Docker PostgreSQL verification pending

The historical measurements below predate the switch. Run `docker compose --profile test run --rm --build checks` for new results.

## 21 December 2026 · Dataset v1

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
