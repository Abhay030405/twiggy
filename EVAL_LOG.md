# Twiggy Genie evaluation log

No evaluation runs have been recorded. Use the [evaluation plan](IMPLEMENTATION_PLAN.md#6-prove-the-behaviour) for scoring.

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
