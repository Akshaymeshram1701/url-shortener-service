# Engineering Review Notes

This note captures the main engineering judgments that shaped my final
submission. It exists as a concise reviewer-facing companion to the fuller
summary in `ENGINEERING_SUMMARY.md`.

## Where draft implementation needed manual correction

Several parts of the implementation changed after I reviewed the draft output
against the actual requirements and expected runtime behavior.

| Area | Initial draft tendency | What I changed |
|---|---|---|
| URL creation flow | Basic random-code generation and alias support | I separated alias conflicts from code-generation failures, added DB-level uniqueness handling so concurrent alias conflicts return a clean `409 Conflict`, and added retry-on-conflict handling for generated short-code persistence races |
| Route registration | Generic router wiring | I fixed route order so the redirect catch-all does not shadow `/health` |
| Link deactivation | Delete-oriented endpoint behavior | I implemented soft deactivation with `is_active` so click history is preserved for analytics |
| Input validation | Base request/response models | I tightened contract rules for alias format and positive TTL values |
| Runtime lifecycle | Deprecated framework hooks and time helpers | I replaced deprecated FastAPI startup events with lifespan and centralized UTC timestamp creation to remove app-level deprecation warnings |
| Test coverage | Core endpoint happy paths | I expanded validation to cover expiry, referrer/user-agent capture, isolated DB behavior, DB-level alias conflict handling, generated-code collision retry, and health-route ordering regression |
| Containerized runtime | Baseline Docker wiring | I corrected the Postgres driver configuration for `psycopg` v3, removed unnecessary DB host-port binding to avoid local conflicts, and added a Postgres healthcheck so the API does not race DB readiness during compose startup |

## Scalability positioning

I describe this submission as **scalability-aware**, not as a
fully production-hardened distributed system.

The main scalability-oriented choices are:

- stateless API behavior, which supports horizontal scaling
- random short-code generation, which avoids a shared global counter
- bounded retry when a generated code loses a DB uniqueness race under concurrent writes
- indexed redirect lookup on `short_code`
- separate click-event storage, which keeps redirect lookup and analytics
  concerns decoupled
- environment-driven database configuration, allowing SQLite locally and
  PostgreSQL in a more production-like deployment path

## Reviewer takeaway

The important signal is not that a draft implementation existed, but that I
reviewed it critically, corrected requirement mismatches, and validated the
final result through tests and runtime checks.