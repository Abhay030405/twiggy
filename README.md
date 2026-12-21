# Twiggy Genie

Start with the **[implementation plan](IMPLEMENTATION_PLAN.md)** for the seven-day build, repository layout, evaluation cases and release checklist.

| Document | Use it for |
|---|---|
| [Agent instructions](AGENTS.md) | Documentation, verification and local commit workflow |
| [Architecture](ARCHITECTURE.md) | Service boundaries, tool contracts, data model and checkout sequence |
| [Operations](docs/OPERATIONS.md) | Docker setup, release requirements, monitoring, backup and rollback |
| [Evaluation log](EVAL_LOG.md) | Recording reproducible results and fixes |

The planned stack is **Next.js App Router with TypeScript** for the web UI and **FastAPI** for REST, MCP, chat and live events. Caddy serves the exported UI and proxies requests to FastAPI on the same origin.

This is a planning scaffold. The local Compose stack defines PostgreSQL 16 with trigram search. The production template describes future API, migration and Caddy containers. The applications, release images and evaluation runner remain to be implemented.

## Local database

From the workspace root with Docker Engine running, use these commands in PowerShell or a POSIX shell.

```sh
docker compose config --quiet
docker compose up -d --wait db
docker compose exec -T db psql -U twiggy -d twiggy -c "SELECT similarity('biryani', 'biriyani');"
docker compose down
```

The database listens on `127.0.0.1:5432`. Copy [.env.example](.env.example) to `.env` to override the local port or initial password. Credentials in the example are for local development only. A normal shutdown preserves the named database volume.

[Infrastructure checks](.github/workflows/scaffold.yml) validate both Compose definitions, Caddy and a real PostgreSQL trigram query on a Docker-enabled GitHub runner. Passing those checks covers the scaffold only.
