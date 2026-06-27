# Architecture Overview

## 1. System design

```
                 ┌──────────────┐
   client  ───▶  │   FastAPI    │
                 │  (app/main)  │
                 └──────┬───────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
  routers/urls.py  routers/analytics.py  (future: routers/auth.py, rate_limit.py)
        │               │
        └───────┬───────┘
                ▼
            crud.py   (business logic, DB-independent of HTTP)
                │
                ▼
            models.py (SQLAlchemy ORM)
                │
                ▼
         SQLite (dev) / Postgres (prod, via DATABASE_URL)
```

    ### Visual architecture diagram

    ```mermaid
    flowchart TD
      Client[Client / Browser / API Consumer]
      FastAPI[FastAPI App\napp/main.py]
      Urls[URL Router\napp/routers/urls.py]
      Analytics[Analytics Router\napp/routers/analytics.py]
      Crud[Business Logic\napp/crud.py]
      Models[ORM Models\napp/models.py]
      SQLite[(SQLite\nlocal default)]
      Postgres[(PostgreSQL\ncompose / production path)]

      Client --> FastAPI
      FastAPI --> Urls
      FastAPI --> Analytics
      Urls --> Crud
      Analytics --> Crud
      Crud --> Models
      Models --> SQLite
      Models --> Postgres
    ```

    This diagram mirrors the code structure intentionally: the HTTP layer is thin,
    business rules live in `crud.py`, and persistence is abstracted behind the ORM
    and environment-selected database backend.

    A polished image version is also included at `docs/architecture-diagram.svg`
    for reviewer-friendly sharing or export to JPG if needed.

**Layering rationale:** routers only translate HTTP ⇄ schema; `crud.py` holds
all business rules and is the unit-testable core; `models.py` is persistence
only. This keeps the HTTP framework swappable and the logic testable without
spinning up a server.

## 2. Key design decisions & trade-offs

| Decision | Rationale | Trade-off accepted |
|---|---|---|
| Random base62 code (7 chars) + collision retry, not a global counter | Avoids a single auto-increment counter becoming a write bottleneck or coordination point across multiple app instances | Tiny, near-zero collision probability (62⁷ ≈ 3.5T) instead of a guaranteed-unique sequence; mitigated by retry-on-collision in `crud._generate_unique_code` and retry-on-persist-conflict in `crud.create_short_url` |
| Separate `ClickEvent` table from `URL` | Click writes (high volume, append-only) never lock/contend with URL reads (low volume, latency-sensitive redirects) | Analytics aggregation is computed on read via `COUNT` queries rather than maintained incrementally |
| SQLite by default, Postgres via `DATABASE_URL` | Zero-setup runnable prototype; same SQLAlchemy models work against Postgres unchanged | SQLite single-writer limitation is fine for a prototype, not for production concurrency — documented as a known limitation |
| Soft delete (`is_active` flag) instead of hard delete | Preserves click history / audit trail for analytics; allows "deactivated" vs "never existed" distinction (both currently return 404, intentionally — see Risk Awareness in `ENGINEERING_SUMMARY.md`) | Slight extra query complexity vs a hard `DELETE` |
| Pydantic schemas (`schemas.py`) separate from ORM models | API contract can evolve independently of storage schema | One extra mapping layer per endpoint |
| DB tables created during FastAPI lifespan startup | Fast to run for a prototype/assignment and avoids deprecated event hooks | Not a substitute for Alembic migrations in real deployments — explicitly called out as a limitation |

## 3. How "scalable" is addressed at prototype scope

The assignment's mandatory use case asks for a "scalable" URL shortener. At
prototype scope, "scalable" is addressed through **design choices that don't
block scaling later**, rather than by standing up actual infrastructure:

- Stateless API layer → horizontally scalable behind a load balancer as-is.
- Code generation has no shared mutable state (no global counter) → safe to
  run many instances concurrently.
- If two instances still race on the same generated code at the database
  uniqueness boundary, the create path retries with a fresh code instead of
  surfacing a transient `500`.
- Swappable persistence (`DATABASE_URL`) → drop-in path to a managed,
  horizontally-scaled relational DB (e.g., Postgres with read replicas).
- Click logging is structurally decoupled from URL lookup, so it can move to
  an async queue (e.g., write to a Kafka/SQS topic, consumed into the
  analytics store) without changing the redirect path's latency profile —
  noted as a future iteration, not built here, to keep the prototype
  runnable and reviewable in the assignment's scope.
- Hot-path read (redirect lookup) is a single indexed lookup by
  `short_code`, which is the query a cache (e.g., Redis in front of the DB)
  would target first if introduced.

In other words, the implementation is intentionally small, but it is not a
dead-end prototype: the chosen abstractions and storage boundaries support a
credible evolution path toward higher traffic without forcing a redesign of
the public API or core domain model.

## 4. Implementation Review Approach

Each implementation task (see `ENGINEERING_SUMMARY.md` for the full
breakdown) followed the same review loop:

1. **Define the task** — scope, contract, and constraints (e.g.,
   "implement `create_short_url`: handle custom alias collisions and random
   generation retry, return the ORM object, no HTTP concerns").
2. **Draft an implementation** against that spec.
3. **Review it** for correctness, edge cases, and fit with the rest of
   the codebase (e.g., catching that a naive draft didn't handle the
   alias-already-taken case as a distinct error from generation failure).
4. **Iterate on specific gaps** identified in review, rather than
   regenerating the whole file.
5. **Validate** via tests and a manual trace-through before
  accepting (concretely caught and fixed in this project: a FastAPI route
   ordering bug where the catch-all `/{short_code}` redirect route would
   have shadowed the `/health` endpoint if registered first — caught by
  manually tracing route registration order, not by the AI, and now locked
  down with a regression test in `tests/test_urls.py`).

This kept the draft-generation tooling in a supporting role, with final
correctness, integration, and design decisions staying under manual review.

## 5. Known limitations

- SQLite is fine for a prototype; production would need Postgres + a
  connection pool, plus Alembic migrations instead of `create_all`.
- No authentication/authorization — anyone can shorten, view info on, or
  deactivate any link. Out of scope for this assignment but called out
  explicitly as a gap, not an oversight.
- No rate limiting on `/api/v1/shorten` (abuse / spam-link risk).
- Analytics is computed on read; at very high click volume per link this
  would need precomputed rollups (e.g., hourly aggregate table) instead of
  `COUNT` over raw events.
- No caching layer in front of the redirect lookup.
