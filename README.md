# Feature Flag Manager

A small internal tool to **view, create and toggle feature flags per environment**, plus a
cached **evaluation API** for services and an **MCP server** so AI agents can manage flags
through the same API (and guardrails) humans use.

![Feature flags UI](docs/images/flags-ui.png)

It is meant as the *first iteration* of something a team keeps building: the scope is small,
but the seams (ports and adapters, the outbox, the evaluation API) are where the next features
plug in. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for diagrams and failure modes.

| Part | Stack |
|---|---|
| API | Python 3.13, FastAPI, SQLModel (async SQLAlchemy + asyncpg), Alembic, Redis |
| Web | React 19, TypeScript, Vite, Material UI, served by nginx |
| MCP server | TypeScript, `@modelcontextprotocol/sdk`, zod (stdio) |
| Data | PostgreSQL 17 (source of truth), Redis 7 (evaluation cache) |
| Quality | pytest, mypy `--strict`, Ruff (incl. bandit rules), Vitest, React Testing Library, MSW, GitHub Actions |

---

## Quick start

Requirements: Docker with Compose.

```bash
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:3000 | Web UI |
| http://localhost:3000/api/v1/docs | Interactive API docs (OpenAPI) |
| http://localhost:3000/api/v1/evaluate/dev | Evaluation snapshot for `dev` |
| http://localhost:8000/readyz | API readiness (Postgres + Redis) |

On start the API runs migrations (which create the `dev` and `prod` environments) and seeds
four sample flags. Everything is reset with `docker compose down -v`.

Ports, database credentials and API settings have defaults; to change them, copy
[.env.example](.env.example) to `.env` (compose reads it automatically).

### Try it from the command line

```bash
# Toggle a flag (send the version you last read; a stale version returns 409)
curl -X PATCH localhost:3000/api/v1/flags/dark-mode/environments/dev \
  -H 'Content-Type: application/json' -H 'X-Actor: alice' \
  -d '{"enabled": true, "version": 1}'

# What a service/SDK would call (supports ETag / If-None-Match → 304)
curl -i localhost:3000/api/v1/evaluate/dev
```

Every response carries an `X-Request-ID` (send your own to correlate), and the API logs one JSON
line per request: `docker compose logs -f api`. A couple of seconds after each write you'll also
see the outbox relay's `would_publish` line for the audit event.

## Local development (without Docker for app code)

```bash
docker compose up -d db cache           # only the infrastructure
docker compose stop api web             # if the full stack was running (frees :8000)

# API (needs uv: https://docs.astral.sh/uv/)
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed                # optional sample data
uv run uvicorn app.main:app --reload     # http://localhost:8000/api/v1/docs

# Web (in another terminal)
cd frontend
npm ci
npm run dev                              # http://localhost:5173, proxies /api to :8000
```

Configuration is read from environment variables; see [.env.example](.env.example).

## Running the tests

```bash
docker compose up -d db                  # backend tests run against a real Postgres

cd backend && uv run pytest              # + uv run ruff check . && uv run mypy app tests
cd frontend && npm test                  # + npm run typecheck && npm run lint
cd mcp && npm test                       # + npm run typecheck
```

Backend tests create and migrate a separate `flags_test` database automatically. They use
Postgres rather than SQLite on purpose: JSONB, partial indexes and `FOR UPDATE SKIP LOCKED` are
part of the design. Redis is replaced by `fakeredis` (and by a "Redis is down" fake).

CI (`.github/workflows/ci.yml`) runs the same checks in three jobs: `backend`, `frontend` and
`mcp`. To make them **block merges**, add a branch ruleset on `main` in GitHub
(*Settings → Rules*) requiring those three status checks; that is a repository setting, not YAML.

## Using the MCP server (AI agents)

The `mcp/` package exposes three tools to any MCP client:

| Tool | What it does |
|---|---|
| `list_flags` | All flags with per-environment state |
| `get_flag` | One flag by key |
| `toggle_flag` | Turn a flag on/off in one environment. **`prod` requires `confirm: true`**, so the agent has to ask the human first |

It is a plain client of the Admin API (it never touches the database), so validation, optimistic
locking and the audit trail apply to agents exactly as they do to people; its changes are
audited with actor `mcp-agent`.

```bash
docker compose up -d                     # the API must be reachable on :3000
cd mcp && npm ci && npm run build
```

The repository ships a [`.mcp.json`](.mcp.json), so **Claude Code picks the server up
automatically** when opened in this folder (approve it when prompted, or check `/mcp`). Then
try: *"Which flags are on in prod?"*, *"Turn on dark-mode in dev"* or *"Enable new-checkout in
prod"* (the agent will have to confirm). Other clients can run
`FLAGS_API_URL=http://localhost:3000/api/v1 node mcp/dist/index.js` over stdio.

## API overview

All endpoints are under `/api/v1`. Errors always use the same envelope:

```json
{"error": {"code": "version_conflict", "message": "...", "details": {}, "request_id": "..."}}
```

| Method | Path | Success | Errors |
|---|---|---|---|
| GET | `/environments` | 200 list | |
| GET | `/flags` | 200 list (each with `states` per environment) | |
| POST | `/flags` `{key, name, description?}` | 201 + `Location` | 422 (`details.fields`), 409 `flag_already_exists` |
| GET | `/flags/{key}` | 200 | 404 |
| PATCH | `/flags/{key}/environments/{env}` `{enabled, version}` | 200 | 404, 409 `version_conflict` (with `details.current`), 422 |
| GET | `/evaluate/{env}` | 200 `{environment, flags: {key: bool}}`, `ETag`, `Cache-Control: max-age=5`; 304 on `If-None-Match` | 404 |
| GET | `/evaluate/{env}/{key}` | 200 `{key, enabled}` | 404 |
| GET | `/healthz`, `/readyz` | liveness / readiness (503 if Postgres is down; 200 `degraded` if only Redis is) | |

## Assumptions

- **It is an internal tool, without authentication for now.** I take the actor from the
  `X-Actor` header (default `anonymous`); in production I would take it from the verified token.
- **Environments are fixed** (`dev` and `prod`, created by a migration). I keep them in a table
  so that adding environment management later doesn't change the model.
- **Flags are boolean, and keys are immutable** (`^[a-z0-9]+(-[a-z0-9]+)*$`, 3–64 characters)
  because application code references them; the name and description are only labels.
- **Reads vastly outnumber writes.** I treat evaluation as the hot path, while flag changes are
  rare.
- **A few seconds of staleness is acceptable** for evaluation clients (`max-age=5`), while the
  admin API is always strongly consistent.
- **The number of flags is small** (tens to hundreds), so I don't paginate the list yet.

## If I had another day

These are the next steps I would take, in priority order:

1. **Authentication and RBAC.** I would integrate the API with the company's identity
   provider and add role-based permissions, so that only authorized roles can change `prod`,
   with an optional four-eyes approval for production changes. The actor recorded in the
   audit events would then come from the verified token instead of the `X-Actor` header.
2. **OpenTelemetry → Jaeger, plus metrics.** I would build on the existing request IDs and
   JSON logs by adding distributed tracing across UI → API → Postgres/Redis, exported to
   Jaeger, together with metrics for cache hit ratio, evaluation p99 latency and outbox lag.
3. **Publish the outbox for real.** I would replace the relay's `would_publish` log with a
   Kafka producer (or Debezium CDC on the outbox table), add an audit consumer, and show each
   flag's change history in the UI.
4. **Segments and evaluation rules.** I would evolve flags from a single on/off value per
   environment into reusable **segments** (for example `beta-customers`, `internal-staff` or
   `country = AR`) built from user attributes, and per-environment **rules** evaluated in
   order, such as "on for `internal-staff`", then "on for `beta-customers`", otherwise the
   default. Evaluation would receive a context (`user_id` and attributes) and return the value
   together with the reason (the matched rule or the default), to make debugging and auditing
   straightforward.
5. **Flag lifecycle and environments.** I would add editing and archiving of flags,
   environment management (the table is already in place), and search and pagination in the
   list.
6. **Delivery.** I would add end-to-end tests to CI, build and publish container images, and
   set up a deployment pipeline.
7. **MCP over HTTP for remote agents.** I would expose the MCP server over HTTP, with
   authentication and per-agent permissions on top of the existing production confirmation
   guardrail.

## How this was built

1. **Idea and requirements (before the timed hour).** I chose the Feature Flag Manager option
   and wrote a general requirements and design document: scope, data model, API, the
   transactional outbox, etc.
2. **The one-hour build.** I used that hour with Claude Code and the
   [Superpowers](https://github.com/obra/superpowers) skills workflow, which turns an idea into
   working code in three steps:
   - **Spec:** a brainstorming session to challenge and refine my design, ending in a written spec I approved.
   - **Plan:** an implementation plan that breaks the spec into small tasks, each with its
     files, interfaces and the tests that prove it.
   - **Execution:** the tasks implemented one by one, tests first, one commit per task,
     followed by an independent code review of the whole branch and a round of fixes.

I made the product and design decisions and reviewed each step; the git history shows the
sequence.

## Project layout

```
backend/    FastAPI service: app/{domain,application,adapters}, alembic/, tests/
frontend/   React SPA, nginx config, component tests
mcp/        MCP server for AI agents
docs/       Architecture notes and diagrams
```
