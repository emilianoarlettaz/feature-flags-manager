# Architecture

How the system works today, as it runs with `docker compose up`.

## Components

```mermaid
flowchart LR
    user([Person]) -->|browser| web
    agent([AI agent]) -->|stdio| mcp[MCP server<br/>TypeScript]
    svc([Services / SDKs]) -->|GET /evaluate| web

    subgraph compose [docker compose]
        web[web<br/>nginx: SPA + /api proxy] -->|/api/*| api[api<br/>FastAPI + outbox relay]
        api --> db[(Postgres<br/>source of truth)]
        api --> cache[(Redis<br/>snapshot cache)]
    end

    mcp -->|Admin API over HTTP| web
```

- **web**: nginx serves the static React bundle and proxies `/api/` to the API, so the browser
  sees a single origin.
- **api**: a stateless FastAPI app. All state lives in Postgres and Redis. A background task in
  the same process (the outbox relay) publishes audit events; in this iteration "publishing"
  means writing a `would_publish` log line, where a Kafka producer would go.
- **MCP server**: runs next to the AI client (stdio) and calls the Admin API like any other
  client, so agents get the same validation, locking and audit trail as people.

## Code layout: ports and adapters

```
backend/app/
  domain/        Flag, FlagState, Environment, AuditEvent, errors, validation rules
  application/   ports.py (interfaces) + FlagService, EvaluationService (use cases)
  adapters/
    http/        FastAPI routers, request/response schemas, error envelope
    db/          SQLModel tables, repositories, unit of work
    cache/       Redis snapshot cache (fails open)
    audit/       outbox audit sink, outbox relay
  container.py   wires the adapters into the services
  main.py        app factory, middleware, lifespan (starts/stops the relay)
```

Dependencies point inwards: `adapters → application → domain`. The services depend only on
interfaces (`FlagRepository`, `UnitOfWork`, `AuditSink`, `SnapshotCache`), so they are tested
with fakes, and an adapter can be replaced without touching the business rules.

## Write path: toggling a flag

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (UI / MCP)
    participant A as API
    participant P as Postgres
    participant R as Redis
    participant W as Outbox relay

    C->>A: PATCH /flags/{key}/environments/{env} {enabled, version}
    A->>P: UPDATE the state only if version still matches
    alt someone changed it first
        A-->>C: 409 version_conflict + current flag
    else updated
        A->>P: INSERT audit event into outbox (same transaction)
        A->>P: COMMIT (change and event together)
        A->>R: invalidate the environment snapshot
        A-->>C: 200 updated flag
    end
    loop every 2 s
        W->>P: take pending events
        W->>W: publish (today: log line)
        W->>P: mark as published
    end
```

## Read path: evaluation

```mermaid
sequenceDiagram
    autonumber
    participant S as Service / SDK
    participant A as API
    participant R as Redis
    participant P as Postgres

    S->>A: GET /evaluate/{env} (optional If-None-Match)
    A->>R: get the environment snapshot
    alt cached
        R-->>A: {"new-checkout": true, ...}
    else not cached, or Redis down
        A->>P: load flags for the environment
        A->>R: store the snapshot (skipped if a write happened meanwhile)
    end
    alt snapshot unchanged (ETag matches)
        A-->>S: 304 Not Modified
    else
        A-->>S: 200 snapshot + ETag
    end
```

## Failure modes

| Situation | What happens today |
|---|---|
| Redis down | Evaluation is served from Postgres; `/readyz` reports `degraded` but stays 200 |
| Postgres down | Admin API returns 500 (with the error envelope and request ID); evaluation keeps serving cached snapshots until they expire; `/readyz` returns 503 |
| Two people toggle the same flag | One wins; the other gets 409 with the current state, and the UI shows it |
| A write happens while a reader is loading a snapshot | The reader's (now stale) snapshot is not cached; the next read reloads it |
| The API crashes after a commit, before the relay runs | Events stay pending and are published on the next run (at-least-once; consumers deduplicate by event id) |
| The API crashes after a commit, before cache invalidation | The stale snapshot lives at most `CACHE_TTL_SECONDS` (60 s) |
