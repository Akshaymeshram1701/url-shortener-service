# Engineering Summary

This document is the required "Final Engineering Output": implementation
approach, generated artifacts, the three mandatory example scenarios
(greenfield / brownfield / ambiguous), risk analysis, validation approach,
and assumptions/limitations.

The guiding principle throughout: **AI assists execution; the engineer owns
task definition, review, integration, and final correctness.**

---

## 1. Implementation Approach & Rationale

The mandatory use case — *"Build a scalable URL shortener service with APIs,
persistence, and analytics"* — was treated as three cooperating capabilities,
not one task:

1. **Core URL operations**: create (shorten), resolve (redirect), inspect,
   deactivate.
2. **Persistence**: durable storage for the URL mapping and a separate
   click-event log.
3. **Analytics**: aggregate queries over the click-event log.

This split is also the task decomposition used to structure implementation —
each capability was broken into small, independently reviewable units (see
§2), so AI output could be validated in isolation before integration rather
than reviewing one large generated blob.

## 2. Task Decomposition (Engineer-Led)

| # | Task | Depends on | Output |
|---|---|---|---|
| 1 | Define data model (URL, ClickEvent) | — | `app/models.py` |
| 2 | Define API contracts (request/response schemas) | 1 | `app/schemas.py` |
| 3 | Short-code generation strategy | — | `app/shortcode.py` |
| 4 | Business logic: create/resolve/deactivate, click recording | 1, 3 | `app/crud.py` |
| 5 | HTTP layer: shorten/redirect/info/deactivate endpoints | 2, 4 | `app/routers/urls.py` |
| 6 | Analytics aggregation + endpoint | 4 | `app/routers/analytics.py` |
| 7 | Wire app, route ordering, startup | 5, 6 | `app/main.py` |
| 8 | Tests for each layer | 1–7 | `tests/` |
| 9 | Docs (this file + architecture) | all | `docs/` |

Execution order followed the dependency column: data model and contracts
first (everything else depends on the shape of the data), business logic
before HTTP wiring, tests written against the running behavior of each
completed task rather than all at the end.

## 3. Development Process

For each task, I used the same basic loop: **define → draft → review → iterate → accept**.
Two concrete, representative examples:

### Example: Task 4 (business logic in `crud.py`)
- **Prompt/task given to AI**: "Implement `create_short_url(db, long_url,
  custom_alias, ttl_days)`. If `custom_alias` is given, use it as the code
  and raise a distinct error if it's already taken. Otherwise generate a
  random code via `generate_code()` and retry on collision up to N times. Do
  not perform any HTTP-specific logic here."
- **Initial draft**: The first version conflated "alias taken" and "generation
  failed" into a single generic exception.
- **What I changed in review**: I asked for two distinct exception types
  (`AliasTakenError`, `CodeGenerationError`) so the HTTP layer could map them
  to the correct status codes (409 vs 500). That is an API-contract decision
  that needed to be made explicitly rather than left implicit in the draft.
- **Validation**: Covered by `tests/test_urls.py::test_shorten_rejects_duplicate_alias`.
  After review, I also added retry-on-persist-conflict for generated short
  codes so a DB uniqueness race on a random code does not leak through as a
  transient `500`; that behavior is now covered by
  `tests/test_urls.py::test_shorten_retries_generated_code_collision`.

### Example: Task 7 (`app/main.py` route wiring)
- **Initial draft**: `urls.router` (which contains
  the catch-all `GET /{short_code}` redirect route) before defining
  `/health`.
- **What I caught in review**: because FastAPI matches routes in
  registration order, `/health` would have been swallowed by `/{short_code}`
  and incorrectly treated as a short-code lookup, returning 404 instead of a
  health check. This was found by manually tracing route registration order
  — not flagged by the AI — and fixed by registering fixed single-segment
  routes (`/health`) ahead of the catch-all router.
- **Regression proof added**: the behavior is now locked in with
  `tests/test_urls.py::test_health_route_is_not_shadowed_by_short_code_redirect`.
- **Why this matters for the assignment**: this is a direct, concrete
  instance of "rigorous validation of AI-generated results" — a plausible,
  fully-functional-looking AI suggestion that was nonetheless wrong, caught
  through engineering review rather than assumed correct.

The same loop was applied to
the remaining tasks: schema validation rules in `schemas.py` (e.g., deciding
that `custom_alias` should be alphanumeric and ≤16 chars, and that `ttl_days`
must be a positive int — both explicitly specified constraints the draft
implemented as validators), and the test suite in `tests/` (AI drafted test
cases per endpoint; I added the expiry edge case
`test_expired_url_returns_404`, the referrer/user-agent capture test, the
generated-code collision retry regression, and the health-route ordering
regression, which weren't in the initial AI draft).

For a shorter reviewer-facing summary of the main manual corrections and
engineering decisions made during implementation, see
`docs/ENGINEERING_NOTES.md`.

## 4. Engineering Output Generated

- **Code**: `app/` — models, schemas, business logic, routers, app entrypoint
- **API contracts**: Pydantic schemas in `app/schemas.py`; live OpenAPI spec
  at `/docs` once running (FastAPI auto-generates this from the same schemas
  used at runtime, so the contract can't drift from the implementation)
- **Tests**: `tests/test_urls.py`, `tests/test_analytics.py` — unit +
  integration, isolated per-test in-memory DB
- **Documentation**: this file, `docs/ARCHITECTURE.md`, `README.md`

## 5. Validation & Quality Assurance

- **Code review discipline**: every drafted unit was reviewed against its
  task spec before integration (§3 gives two concrete examples; the route
  ordering bug is the clearest evidence this wasn't a rubber stamp).
- **Test coverage**: happy paths (shorten, redirect, custom alias, info,
  deactivate, analytics) and negative/edge paths (invalid URL, invalid
  alias, duplicate alias, generated-code persistence conflict, unknown code,
  expired code, deactivated code, and route-order regression for `/health`).
- **Security awareness**:
  - Custom alias is constrained to alphanumeric characters to prevent path
    traversal / injection via the short code, since it becomes part of a URL
    path.
  - `long_url` is validated as a well-formed URL by Pydantic's `HttpUrl`
    before being stored or redirected to.
  - No user input is interpolated into raw SQL anywhere — all queries go
    through the SQLAlchemy ORM/query builder.
  - Open redirect is an accepted, inherent property of *any* URL shortener
    (the service's entire purpose is to redirect to an arbitrary
    destination) — noted as a risk in §6, not something this design can or
    should eliminate, but mitigated by the deactivation capability.
- **Performance awareness**: redirect lookup is a single indexed query on
  `short_code` (declared `unique=True, index=True`); click writes are
  decoupled into their own table so they don't contend with that hot-path
  read; analytics queries use a composite index on
  `(url_id, clicked_at)` to support the time-windowed counts efficiently.

### Testing Approach (deliverable §5 of the assignment)

- Each test gets a fresh in-memory SQLite database via a fixture
  (`tests/conftest.py`), so tests are isolated and order-independent.
- Tests exercise the HTTP layer via FastAPI's `TestClient`, so they validate
  the actual contract (status codes, response shapes) rather than only
  internal function behavior.
- Run with `pytest -v`.
- Current local validation passes with all application tests green; the only
  remaining warning in this environment comes from the external FastAPI /
  Starlette test-client stack rather than the application code.

**Known limitations of the testing approach** (explicitly, since the
assignment calls for this):
- No load/concurrency testing — collision handling under concurrent writes
  to the same alias isn't exercised (SQLite's single-writer behavior would
  also mask real concurrency bugs here; this would need a Postgres-backed
  test for a meaningful signal).
- No test asserts the *statistical* behavior of `generate_code()` (e.g.,
  uniform distribution); collision-retry logic is now tested for a forced
  random-code persistence conflict, but not for distribution quality over a
  large sample.
- The current validation is local and functional; it does not yet include a
  CI pipeline, coverage threshold, or matrix testing across Python/database
  versions. Those would be the next steps before production hardening.

## 6. Risk Awareness

| Risk | Type | Mitigation / Trade-off |
|---|---|---|
| Two callers request the same custom alias concurrently (race between check-then-insert) | Functional/design | DB uniqueness remains the final source of truth; the code now catches `IntegrityError` and maps alias races to a clean `409 Conflict` response rather than exposing a raw persistence failure |
| Random code generation collides repeatedly | Functional | Retry loop with a bounded attempt count (`MAX_GENERATION_ATTEMPTS`) covers both pre-insert collisions and DB-level persist conflicts; raises a clear error rather than looping forever or silently overwriting |
| AI-generated route ordering bug (catch-all shadowing `/health`) | AI-related (incorrect output) | Caught via manual review before acceptance — documented in §3 as the concrete example of why review discipline matters |
| AI suggesting plausible but incomplete test coverage | AI-related (coverage gap) | Engineer added edge cases (expiry, referrer/user-agent capture) not present in the initial AI-drafted test set |
| Open redirect (shortener redirects to whatever was submitted) | Security, inherent to the use case | Accepted as a fundamental property of URL shorteners; deactivation provides a mitigation path, not a full prevention |
| No auth / no rate limiting | Security, scope gap | Explicitly out of scope for this assignment's prototype; called out rather than silently omitted |
| SQLite single-writer limits under concurrent load | Scalability | `DATABASE_URL` makes swapping to Postgres a config change, not a rewrite |
| Analytics computed on read (`COUNT` over raw events) | Performance, at high scale | Fine at prototype/demo volume; would need precomputed rollups for high-traffic links in production |

## 7. Assumptions & Limitations

**Assumptions:**
- A single short code maps to exactly one long URL (no many-to-one aliasing
  beyond `custom_alias`).
- "Analytics" for this assignment means click counts and a recent click log
  with timestamp/referrer/user-agent — not geo/device breakdowns, which
  would need additional data (e.g., IP geolocation) out of scope here.
- Deactivated and never-existed short codes both return 404 on redirect, by
  design — this is an intentional choice to avoid leaking which codes have
  ever existed; documented in `docs/ARCHITECTURE.md` rather than left as an
  unstated behavior.

**Limitations:** see `docs/ARCHITECTURE.md` §5 and the testing limitations
in §5 above.

---

## 8. Example Scenarios (Required Deliverable)

Each scenario below shows the task breakdown, how AI was used, and how the
output was validated — using the actual artifacts in this repository.

### 8.1 Greenfield: "Build a scalable URL shortener service with APIs, persistence, and analytics"

This is the assignment's mandatory use case itself, so it doubles as the
greenfield example. The interpreted engineering problem:

> Build a stateless HTTP API that (a) maps long URLs to short, collision-free
> codes with persistent storage, (b) resolves those codes back to the
> original URL via redirect while recording each access, and (c) exposes
> aggregate and recent-event analytics per code — with input validation,
> error handling, and a path to swap in a production-grade database.

**Task breakdown**: §2 table above (tasks 1–9), executed in dependency
order.

**Implementation notes**: §3 walks through two representative tasks
end-to-end (business logic and route wiring), including a real bug the
engineer caught.

**Output validation**: `tests/test_urls.py` and `tests/test_analytics.py`
cover the full request lifecycle: shorten → redirect → info → analytics →
deactivate, plus negative cases (invalid input, duplicate alias, unknown/
expired/deactivated codes).

**Sample input/output:**
```
POST /api/v1/shorten
{"long_url": "https://example.com/some/long/path", "ttl_days": 30}

-> 201
{
  "short_code": "aZ3kLq9",
  "short_url": "http://short.example/aZ3kLq9",
  "long_url": "https://example.com/some/long/path",
  "created_at": "2026-06-26T10:00:00",
  "expires_at": "2026-07-26T10:00:00"
}

GET /aZ3kLq9
-> 302 Redirect to https://example.com/some/long/path  (and records a click)

GET /api/v1/analytics/aZ3kLq9
-> 200
{
  "short_code": "aZ3kLq9",
  "total_clicks": 1,
  "clicks_last_24h": 1,
  "clicks_last_7d": 1,
  "recent_clicks": [{"clicked_at": "...", "referrer": null, "user_agent": "curl/8.4.0"}]
}
```

### 8.2 Brownfield: Enhancement — "Add the ability to deactivate a short link without deleting its history"

**Interpreted requirement**: Add a way to disable a short code (so it
404s on redirect) while preserving its click history for analytics — i.e.,
a soft delete, not a hard delete.

**Task breakdown**:
1. Add an `is_active` flag to the `URL` model (brownfield: extend existing
   model rather than introduce a new table).
2. Add a `deactivate_url` function in `crud.py` that flips the flag.
3. Update `get_active_url` (used by the redirect path) to also check
   `is_active`, so deactivated codes 404 just like unknown ones.
4. Add a `DELETE /api/v1/urls/{short_code}` endpoint that performs the soft
   delete and returns the updated metadata (not an HTTP 204 — deliberately
   returns the record so a client can confirm the new state).

**Implementation notes**: a draft implementation was asked to "add deactivation that doesn't
delete the row or its click history." Initial AI draft implemented a hard
`db.delete(url)` — which would have cascade-deleted the click history via
the `cascade="all, delete-orphan"` relationship, directly contradicting the
requirement. Engineer caught this in review (this is a brownfield-specific
risk: AI tools tend to default to the most common pattern, "delete means
delete," unless the existing codebase's intent is made explicit) and
redirected the AI to implement a flag-flip instead.

**Output validation**: `tests/test_urls.py::test_deactivate_blocks_future_redirects`
asserts the code returns 404 after deactivation while the underlying row
(and its click count, exercised in
`test_analytics.py::test_analytics_counts_total_and_windowed_clicks`)
remains queryable through `get_url_or_none` for `GET /api/v1/urls/{short_code}`.

**Sample input/output:**
```
DELETE /api/v1/urls/aZ3kLq9
-> 200
{"short_code": "aZ3kLq9", "long_url": "...", "is_active": false, "total_clicks": 1, ...}

GET /aZ3kLq9
-> 404 {"detail": "URL for code 'aZ3kLq9' has been deactivated"}

GET /api/v1/urls/aZ3kLq9       (metadata still readable, history preserved)
-> 200 {"short_code": "aZ3kLq9", "is_active": false, "total_clicks": 1, ...}
```

### 8.3 Ambiguous: "Make sure people can't abuse the short link feature"

**Why this is ambiguous**: "abuse" is unspecified — it could mean spam
creation (volume abuse), malicious destination URLs (phishing/malware
links), guessing/enumerating other people's short codes, or alias squatting.
Each implies a different fix.

**Interpretation step (required by the assignment for ambiguous
requirements)**: Rather than guessing one meaning and building it, the
engineering response was to:
1. Enumerate the plausible interpretations explicitly (above).
2. Identify which are addressable within this prototype's scope vs. which
   need infrastructure/policy decisions beyond a code change (e.g.,
   malicious-URL detection needs a threat-intel feed or external API, which
   is a product/infra decision, not something to silently bake into a
   shortener's POST handler).
3. Implement the in-scope, low-risk-of-misinterpretation piece now, and
   document the rest as identified risks rather than guessing further.

**What was actually implemented from this**: code-guessing/enumeration
resistance — using a 7-character random base62 code (62⁷ ≈ 3.5 trillion
possibilities) rather than a sequential counter, specifically so that
short codes can't be cheaply enumerated to discover other users' links.
This was already a design decision made in Task 3 (§2); this scenario
shows it being *retroactively justified and tested* against the "abuse"
requirement once that requirement surfaced, rather than treated as
accidental coverage.

**What was explicitly deferred, with rationale recorded rather than
silently dropped**: rate limiting on `/api/v1/shorten` and malicious-URL
screening — both flagged in §6 (Risk Awareness) as scope gaps rather than
implemented as a guess, because building either without clarifying intent
risks solving the wrong problem (e.g., a rate limit tuned for "stop spam
bots" looks very different from one tuned for "stop one user from
generating thousands of personal links").

**Implementation notes**: the ambiguity was made explicit in the prompt
("the requirement 'prevent abuse' is underspecified — list the distinct
things this could mean before proposing a fix"), which produced the
interpretation list above for engineer review, rather than prompting for
a single fix and accepting whatever came back.

**Output validation**: the enumeration-resistance property is indirectly
validated by `tests/test_urls.py::test_shorten_creates_valid_short_code`,
which asserts code length (the property the abuse-resistance argument
actually depends on); the deferred items are tracked as risks (§6), not
silently left untested.

**Sample interaction (showing the requirement-clarification step itself,
since that step is the actual deliverable for an ambiguous requirement):**
```
Requirement: "Make sure people can't abuse the short link feature."

Engineering response (excerpt):
"'Abuse' could mean: (a) spam/bulk link creation, (b) phishing or malware
destination URLs, (c) enumerating other users' short codes, (d) alias
squatting. This prototype's code-generation strategy already resolves (c)
via a large random keyspace — see ARCHITECTURE.md. (a) and (b) need a
product decision on intended behavior (e.g., per-IP rate limits? destination
URL allowlist/blocklist? human review queue?) before implementation, so
they're recorded as open risks rather than guessed at."
```
