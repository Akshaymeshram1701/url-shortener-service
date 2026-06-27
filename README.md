# URL Shortener Service

A production-minded URL shortener prototype built with FastAPI, SQLAlchemy,
and containerized runtime options. The submission covers the full assignment
scope: URL shortening, redirects, persistence, analytics, scalability-aware
design choices, automated tests, and explicit documentation of how AI support
was used under engineer review.

## Highlights

- REST API for shorten, redirect, metadata lookup, deactivation, and analytics
- persistence with SQLite by default and PostgreSQL via `DATABASE_URL`
- Docker and Docker Compose support for reproducible runtime validation
- isolated automated test suite covering happy paths and edge cases
- retry-on-conflict short-code persistence for concurrent generated-code collisions
- architecture and engineering documentation describing trade-offs, risks,
  scalability decisions, and implementation review decisions

This README covers setup/run. See `docs/ARCHITECTURE.md` for system design
and `docs/ENGINEERING_SUMMARY.md` for the full engineering summary
(task breakdown, prompts used, validation, risks, trade-offs, and the
required greenfield / brownfield / ambiguous example scenarios). For a
shorter reviewer-facing summary of key manual engineering decisions, see
`docs/ENGINEERING_NOTES.md`.

## What's included

- `app/` — FastAPI service: shorten, redirect, URL metadata, deactivate, analytics
- `tests/` — pytest suite (unit + integration, isolated in-memory DB per test)
- `docs/ARCHITECTURE.md` — design, trade-offs, how AI was integrated per task
- `docs/ENGINEERING_SUMMARY.md` — required final engineering output (process, risks, scenarios)

## Assignment Coverage

This submission covers the core points of the assignment:

- scalable URL shortener API with persistence and analytics
- explicit development-process documentation with engineer-led validation
- examples covering greenfield, brownfield, and ambiguous requirements
- risk analysis, assumptions, limitations, and testing approach
- runnable delivery in local, Docker, and Docker Compose + Postgres modes

## Setup

Requires Python 3.10+.

```bash
git clone <this-repo-url>
cd url-shortener
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run the service

```bash
uvicorn app.main:app --reload
```

The API is then available at `http://localhost:8000`, with interactive docs
(Swagger UI) at `http://localhost:8000/docs`.

## Run with Docker

```bash
docker build -t url-shortener .
docker run --rm -p 8000:8000 url-shortener
```

The container serves the same application on `http://localhost:8000`.

## Run with Docker Compose and Postgres

The application already works with SQLite by default, so a separate database is
not required for local execution. For a more production-like setup, the repo
also includes a `docker-compose.yml` that starts both the API and PostgreSQL.

```bash
docker compose up --build
```

This starts:
- the API on `http://localhost:8000`
- PostgreSQL as an internal compose service named `db`

The compose setup waits for PostgreSQL to report healthy before starting the
API container, which makes first-run reviewer validation more reliable.

The app container receives `DATABASE_URL=postgresql+psycopg://postgres:postgres@db:5432/url_shortener`.

If you need direct access to PostgreSQL from your host machine, add a port
mapping back to the `db` service in `docker-compose.yml`. It is intentionally
omitted by default to avoid conflicts with any existing local database.

### Quick walkthrough

```bash
# 1. Shorten a URL
curl -X POST http://localhost:8000/api/v1/shorten \
  -H "Content-Type: application/json" \
  -d '{"long_url": "https://www.example.com/some/very/long/path"}'
# -> {"short_code": "aZ3kLq9", "short_url": "http://localhost:8000/aZ3kLq9", ...}

# 2. Visit/redirect (records a click)
curl -i http://localhost:8000/aZ3kLq9

# 3. Get metadata + total click count
curl http://localhost:8000/api/v1/urls/aZ3kLq9

# 4. Get analytics (24h / 7d windows + recent click log)
curl http://localhost:8000/api/v1/analytics/aZ3kLq9

# 5. Deactivate (soft-delete) a short URL
curl -X DELETE http://localhost:8000/api/v1/urls/aZ3kLq9
```

Optional request fields on `POST /api/v1/shorten`:
- `custom_alias` (string, alphanumeric, ≤16 chars) — request a specific short code
- `ttl_days` (positive int) — auto-expire the link after N days

## Run the tests

```bash
pytest -v
```

Verified locally: the included pytest suite passes against the current codebase.

The suite covers: happy-path shorten/redirect, custom alias collisions,
generated-code collision retry, health-route regression coverage, input
validation (invalid URL / invalid alias), 404 on unknown or expired codes,
deactivation behavior, click counting, and analytics windowing.
See `docs/ENGINEERING_SUMMARY.md` → "Testing Approach" for validation
rationale and known limitations.

Note: the current test run may still show a deprecation warning from the
installed FastAPI/Starlette test client dependency stack. That warning is
external to the application code; the app-level deprecations have been removed.

For reviewer confidence, the checked-in compose setup now also includes a DB
healthcheck so the application does not race the database during startup.

## Configuration

| Env var        | Default                     | Purpose                              |
|----------------|------------------------------|---------------------------------------|
| `DATABASE_URL` | `sqlite:///./shortener.db`  | SQLAlchemy connection string. Point this at Postgres/MySQL in a real deployment. |

## Project layout

```
app/
  main.py          FastAPI app, route wiring, startup
  database.py      Engine/session setup
  models.py        SQLAlchemy ORM models (URL, ClickEvent)
  schemas.py       Pydantic request/response contracts
  shortcode.py      Short-code generation strategy
  crud.py          Business logic / data access (DB-independent of HTTP layer)
  routers/
    urls.py        shorten, redirect, get/deactivate URL
    analytics.py    click analytics endpoint
tests/             pytest suite + fixtures
docs/              architecture + engineering summary
```
