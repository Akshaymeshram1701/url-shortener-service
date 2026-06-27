"""
main.py
-------
FastAPI application entrypoint. Wires up routers and creates DB tables on
startup (acceptable for a prototype; a real deployment would use Alembic
migrations instead -- see docs/ARCHITECTURE.md "Known limitations").
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import Base, engine
from app.routers import urls, analytics


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title="URL Shortener Service",
    description="Scalable URL shortener with APIs, persistence, and analytics.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["meta"])
def health_check():
    return {"status": "ok"}


# NOTE: route registration order matters here. urls.router defines a
# catch-all GET "/{short_code}" for redirects. If it were registered before
# "/health" (or any other single-segment path), FastAPI would match that
# path as a short_code lookup instead, since routes are matched in
# registration order. Keep fixed, single-segment routes registered first.
app.include_router(analytics.router)
app.include_router(urls.router)
