# Architecture

## Components

```mermaid
flowchart LR
    user([Person]) -->|browser| web
    agent([AI agent]) -->|stdio| mcp[MCP server<br/>TypeScript]
    svc([Services / SDKs]) -->|GET /evaluate| web

    subgraph compose [docker compose]
        web[web<br/>nginx: SPA + /api proxy] -->|/api/*| api[api<br/>FastAPI]
        api --> db[(Postgres<br/>source of truth)]
        api --> cache[(Redis<br/>snapshot cache)]
        api -. relay task .-> db
    end

    mcp -->|Admin API over HTTP| web
    api -. would_publish .-> kafka[[Kafka topic<br/>feature-flags.audit<br/>future]]
```

- **web**: nginx serves the static React bundle and reverse-proxies `/api/` to the API, so the
  browser sees one origin.
- **api**: stateless FastAPI app. All state lives in Postgres and Redis, so it can run as N
  replicas behind a load balancer.
- **MCP server**: runs next to the AI client (stdio) and calls the Admin API like any other
  client.

## Code layout: ports and adapters

```
backend/app/
  domain/        Flag, FlagState, Environment, AuditEvent, errors, validation rules
  application/   ports.py (Protocols) + FlagService, EvaluationService (use cases)
  adapters/
    http/        FastAPI routers, request/response schemas, error envelope
    db/          SQLModel tables, repositories, unit of work
    cache/       RedisSnapshotCache (fails open)
    audit/       OutboxAuditSink, OutboxRelay
  container.py   composition root: wires adapters into services
  main.py        app factory, middleware, lifespan (starts/stops the relay)
```

The dependency rule: `adapters → application → domain`, never the other way. Services depend
on ports (`FlagRepository`, `UnitOfWork`, `AuditSink`, `SnapshotCache`), which makes them
testable with fakes and lets an adapter be swapped (Kafka for the outbox log line, an
in-process L1 cache in front of Redis) without touching use cases.

## Write path: toggling a flag

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (UI / MCP)
    participant A as API (FlagService)
    participant P as Postgres
    participant R as Redis
    participant W as Outbox relay

    C->>A: PATCH /flags/new-checkout/environments/prod {enabled, version}
    A->>P: BEGIN
    A->>P: UPDATE flag_state SET enabled, version = version + 1 WHERE ... AND version = :expected
    alt 0 rows updated
        A->>P: ROLLBACK
        A-->>C: 409 version_conflict (details.current)
    else updated
        A->>P: INSERT outbox_event (flag.toggled, actor, before, after, request_id)
        A->>P: COMMIT (state + event are atomic)
        A->>R: INCR flags:generation:prod + DEL flags:snapshot:prod (after commit)
        A-->>C: 200 updated flag
    end
    loop every 2 s
        W->>P: SELECT pending ... FOR UPDATE SKIP LOCKED LIMIT 100
        W->>W: publish (today: log would_publish)
        W->>P: UPDATE published_at = now()
    end
```

## Read path: evaluation

```mermaid
sequenceDiagram
    autonumber
    participant S as Service / SDK
    participant A as API (EvaluationService)
    participant R as Redis
    participant P as Postgres

    S->>A: GET /evaluate/prod (If-None-Match: "etag")
    A->>R: GET flags:snapshot:prod
    alt hit
        R-->>A: {"new-checkout": true, ...}
    else miss or Redis down (fail open)
        A->>R: GET flags:generation:prod
        A->>P: SELECT flags + prod states
        A->>R: WATCH generation → SET flags:snapshot:prod EX 60 only if unchanged
    end
    alt ETag matches
        A-->>S: 304 Not Modified
    else
        A-->>S: 200 snapshot + ETag + Cache-Control: max-age=5
    end
```

## How it scales

The workload is extremely read-heavy: every request in every service may evaluate flags, while
people change flags a few times a day. The design splits those two paths.

1. **Stateless replicas.** Run N `api` replicas behind a load balancer (ALB/Ingress; nginx is
   the local stand-in), autoscaled on CPU or RPS (HPA in Kubernetes).
2. **Split read and write deployments.** Same image, two deployments: *admin* (low traffic,
   strong consistency) and *evaluate* (very high traffic, tolerates seconds of staleness),
   scaled and rate-limited independently.
3. **Caching in layers.**
   - L0: the client/SDK keeps the snapshot and revalidates with `ETag` → 304.
   - L1: an in-process cache in each API replica with a short TTL, invalidated across replicas
     via Redis Pub/Sub. This also protects the per-environment *hot key* in Redis.
   - L2: shared Redis (today).
   - Postgres remains the source of truth.
4. **Redis.** One instance is enough at first; then replicas or Sentinel/Cluster (e.g.
   ElastiCache) for HA. It isn't a single point of failure for correctness, because evaluation
   already falls back to Postgres.
5. **Postgres.** Writes are rare. Add read replicas for the miss path and PgBouncer for
   connection pooling once there are many API replicas (the pool size is configurable).
6. **The real step change: evaluate in the client.** SDKs hold the snapshot in memory and
   receive changes by streaming (SSE, or consuming the outbox topic) instead of polling, so a
   flag check is a local lookup with no network hop. This is how mature feature-flag products
   work, and the outbox events are the feed that enables it.
7. **Protections.** Per-client rate limits on evaluation, timeouts and circuit breakers to Redis
   and Postgres, and SDKs that fall back to the last known snapshot or to coded defaults if the
   service is unreachable.

## Failure modes

| Failure | Behavior |
|---|---|
| Redis down | Evaluation served from Postgres, `cache_unavailable` warnings, `/readyz` = 200 `degraded` (replicas stay in rotation) |
| Postgres down | Admin API fails (5xx); evaluation keeps serving cached snapshots until their TTL expires; `/readyz` = 503 |
| Concurrent toggles | One wins; the other gets 409 with the current state and the UI shows it |
| Crash between commit and relay | Events stay pending and are published on the next relay run (at-least-once; consumers dedupe by event `id`) |
| Write commits while a reader is loading a snapshot | The invalidation bumps the environment's generation, so the reader's (now stale) snapshot is not cached; the next read reloads |
| Crash between commit and cache invalidation | The stale snapshot lives at most `CACHE_TTL_SECONDS` (60 s) |
