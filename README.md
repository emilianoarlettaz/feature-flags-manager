# Feature Flag Manager

A small internal tool to **view, create and toggle feature flags per environment**, plus a
cached **evaluation API** for services and an **MCP server** so AI agents can manage flags
through the same API (and guardrails) humans use.

![Feature flags UI](docs/images/flags-ui.png)

It is meant as the *first iteration* of something a team keeps building: the scope is small,
but the seams (ports and adapters, the outbox, the evaluation API) are where the next features
plug in. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for diagrams and the scaling path.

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

- **Internal tool, no authentication yet.** The actor is self-declared through the `X-Actor`
  header (default `anonymous`). In production it would come from the verified token.
- **Environments are fixed** (`dev`, `prod`, created by a migration). They live in a table, so
  adding CRUD later doesn't change the model.
- **Flags are boolean** and keys are immutable (`^[a-z0-9]+(-[a-z0-9]+)*$`, 3–64 chars) because
  code references them; name and description are labels.
- **Reads vastly outnumber writes.** Evaluation is the hot path; flag changes are rare.
- A few seconds of staleness is acceptable for evaluation clients (`max-age=5`); the admin API
  is always strongly consistent.
- Flag counts are small (tens to hundreds), so the list isn't paginated yet.

## Trade-offs I chose deliberately

- **Hexagonal layout (ports and adapters).** The core (`domain/`, `application/`) knows nothing
  about FastAPI, SQL or Redis. It costs a few mapping functions; in exchange the audit sink,
  the cache or the transport can change without touching business rules, and every port has a
  test double.
- **SQLModel** for tables and API schemas: one library on top of SQLAlchemy and Pydantic. The
  tricky SQL (conditional `UPDATE ... WHERE version = :expected`, `INSERT ... SELECT`, JSONB,
  partial index, `SKIP LOCKED`) drops to SQLAlchemy Core where needed. Tables stay in the
  adapter; the core works with plain dataclasses.
- **Optimistic locking** (a `version` per flag and environment) instead of last-write-wins: two
  people toggling the same flag can't silently overwrite each other. The UI resolves the 409 by
  showing the latest value. Setting a flag to the value it already has is an idempotent no-op
  (no version bump, no audit event), which makes retries from the UI and agents safe.
- **Transactional outbox** instead of publishing to a broker directly. The state change and its
  audit event commit in the same Postgres transaction, so there is never a change without an
  event or an event for a change that rolled back (the dual-write problem). A background relay
  drains it with `FOR UPDATE SKIP LOCKED` (safe with several replicas), at-least-once, keyed by
  flag for ordering. It logs `would_publish` instead of producing to Kafka: the pattern is real,
  the broker is a next step.
- **Cache invalidation, not write-through.** After the commit the API deletes the affected
  snapshot keys, and the next read repopulates them. It's simpler, and a rolled-back transaction
  can never leave its state in the cache. A per-environment generation counter (checked with
  `WATCH`) stops a slow reader from re-caching a snapshot loaded just before a write. The 60 s
  TTL is only a safety net.
- **Fail open on the cache, never on the data.** If Redis is down, evaluation reads Postgres and
  logs `cache_unavailable`; `/readyz` reports `degraded` but stays 200, so a Redis outage
  doesn't take every replica out of the load balancer.
- **Whole-environment snapshot for evaluation** (plus `ETag`/304), because that's how an SDK
  works: download once, evaluate in memory.
- **Vite SPA, not Next.js.** An internal tool behind a login needs no SSR or SEO; a static bundle
  served by nginx, which also proxies `/api`, means one origin and no CORS.
- **Vitest instead of Jest.** Same API and matchers (`expect`, `vi.fn` ≈ `jest.fn`), but native
  to Vite/ESM with no Babel setup. React Testing Library and MSW work the same way.
- **MCP server as an API client in TypeScript.** Agents get the same contract, validation and
  audit as humans, and the prod guardrail lives in one small, tested function.
- **Postgres in tests** instead of SQLite or mocks, so the SQL that matters is really exercised.

### Security notes

- **SQL injection:** every query goes through SQLAlchemy with bound parameters; there is no
  string-built SQL. Ruff's bandit rules (`S`, including `S608`) fail CI if someone adds some.
- **Validation in layers:** Pydantic schemas (`extra="forbid"`, length limits, key regex), path
  parameter patterns, and a database `CHECK` constraint on the key format as a last line of
  defense. Free text is stored verbatim, not "sanitized"; a test stores
  `'; DROP TABLE feature_flag; --` and reads it back intact.
- **Output:** React escapes all text (no `dangerouslySetInnerHTML`), descriptions render as plain
  text, and logs are JSON, so user input can't forge log lines.
- Redis keys are built only from environment keys that were validated *and* found in the
  database.

## What I deliberately left out (and why)

- **Auth/RBAC:** it matters most for prod toggles, but done right it's a project of its own
  (identity provider, roles, approvals). The actor header and the audit events are the seams.
- **Targeting rules and percentage rollouts:** the biggest product feature, but it changes the
  evaluation model. Boolean per-environment flags come first.
- **Flag edit/archive, environment CRUD, pagination:** not needed to view, create and toggle.
- **A real Kafka producer, OpenTelemetry tracing, Kubernetes, CD:** the outbox, request IDs and
  structured logs are the foundations those plug into.
- **Hot-reload Docker setup / Makefile:** cut to make room for the MCP server; local development
  without Docker is documented above.

## How this was built

The design (scope, data model, API, outbox, caching and scaling story) was prepared before
writing code and then refined with the role in mind. Implementation was AI-assisted (Claude
Code), task by task with tests first, one commit per task. The design decisions, reviews and
trade-offs are mine; the git history shows the sequence.

## Project layout

```
backend/    FastAPI service: app/{domain,application,adapters}, alembic/, tests/
frontend/   React SPA, nginx config, component tests
mcp/        MCP server for AI agents
docs/       Architecture notes and diagrams
```
