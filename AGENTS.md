# Working on Twiggy Genie

These instructions apply across the repository.

## Follow the project documents

1. Read [README.md](README.md) and the relevant milestone in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) before editing. Identify the acceptance check for the work.
2. Follow [ARCHITECTURE.md](ARCHITECTURE.md) for service boundaries, tools, data ownership and checkout. Consult [docs/OPERATIONS.md](docs/OPERATIONS.md) for Docker, CI, secrets and releases. Record measured evaluation results and fixes in [EVAL_LOG.md](EVAL_LOG.md).
3. Inspect the current code and `git status --short`. Preserve existing user edits. Distinguish planned components from working features.
4. Follow the user's latest explicit direction when it changes the plan. Update affected documents, configuration and tests in the same change. Flag unresolved conflicts that affect correctness or scope.

## Commit completed work regularly

- Break larger tasks into small, independently reviewable milestones. **Make a local Git commit after each meaningful, verified milestone** without waiting for a reminder. A tested endpoint, a working screen or a complete documentation update each qualifies.
- Keep the change, its tests and the relevant documentation together. Avoid committing every minor edit or saving the entire project for one final commit.
- Run the checks appropriate to the change. Fix regressions first. If a check is unavailable, run the remaining checks and report the gap explicitly.
- Review `git diff` and `git status --short`. Stage only the intended files or hunks. Inspect `git diff --cached` and run `git diff --cached --check` before committing. Keep unrelated staged work out of the commit.
- Use concise, descriptive messages such as `feat(cart): reject mixed restaurants` or `test(checkout): cover concurrent retries`. Verify each commit with `git log -1 --oneline` and check the remaining worktree changes.
- Keep commits local unless the user requests a push. Preserve existing history. If commits are blocked, keep the work intact and report the blocker. Include completed commit hashes, checks and outstanding issues in the handoff.

## Respect the architecture

- Use Docker Compose PostgreSQL for development and checks. The Render deployment is the one exception: it uses Render's managed PostgreSQL through `TWIGGY_MANAGED_DB=1` (see `render.yaml`). Keep the application on `db` and run tests and evaluations on `test-db` via `docker compose --profile test run --rm --build checks`. Keep both databases private and use Alembic for schema changes.

- Use **Next.js App Router and TypeScript** in `web/`. Keep pages in `web/src/app/` and interactive features in Client Components. Use the documented static export and same-origin FastAPI endpoints.
- Keep REST, MCP, authentication, SSE and agent orchestration in **FastAPI**. Both adapters call the same commerce services. Genie uses the HTTP MCP client. PostgreSQL owns durable state and Alembic manages schema changes.
- Keep policy checks deterministic and server-side. Preserve owner isolation, quote expiry, cart revision checks, idempotency and the extra confirmation above ₹2,000. The model must never receive the placement tool.
- Keep credentials, private datasets, traces, customer information and generated build outputs out of commits. Use example environment files for configuration names.

## Verify before handoff

- For documentation, check links, paths, commands and consistency with the scaffold.
- For infrastructure, run `docker compose config --quiet` and `docker compose --env-file deploy/.env.example -f deploy/compose.production.yaml config --quiet`. Test affected services when Docker Engine is available.
- For application changes, use the scripts and lockfiles present in the relevant package. Run focused tests first, then broader checks for shared behaviour. Add a regression test for each bug fix.
- For checkout, test cross-user access, stale previews, duplicate submissions and ₹2,000 versus ₹2,001. For UI changes, verify the production build, direct page loads and live updates through Caddy.
- Report only checks actually run. Keep planned evaluations and observed results clearly separated.
