"""
crud.py
-------
Data-access / business-logic layer. Kept separate from the route handlers
(routers/) so logic is unit-testable without spinning up HTTP, and from the
ORM models so persistence details don't leak into business rules.
"""
import datetime as dt
from typing import Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.shortcode import generate_code

MAX_GENERATION_ATTEMPTS = 5


class AliasTakenError(Exception):
    """Raised when a requested custom alias already exists."""


class CodeGenerationError(Exception):
    """Raised when we fail to find a free random code after retries."""


class URLNotFoundError(Exception):
    """Raised when a short_code does not resolve to an active URL record."""


def create_short_url(
    db: Session,
    long_url: str,
    custom_alias: Optional[str] = None,
    ttl_days: Optional[int] = None,
) -> models.URL:
    expires_at = None
    if ttl_days is not None:
        expires_at = models.utc_now_naive() + dt.timedelta(days=ttl_days)

    if custom_alias:
        existing = (
            db.query(models.URL)
            .filter(models.URL.short_code == custom_alias)
            .first()
        )
        if existing:
            raise AliasTakenError(f"Alias '{custom_alias}' is already in use")
        return _persist_short_url(
            db,
            short_code=custom_alias,
            long_url=long_url,
            expires_at=expires_at,
            alias_on_conflict=custom_alias,
        )
    else:
        for _ in range(MAX_GENERATION_ATTEMPTS):
            code = _generate_unique_code(db)
            try:
                return _persist_short_url(
                    db,
                    short_code=code,
                    long_url=long_url,
                    expires_at=expires_at,
                )
            except CodeGenerationError:
                continue

    raise CodeGenerationError(
        "Could not persist a unique short code after several attempts"
    )


def _persist_short_url(
    db: Session,
    short_code: str,
    long_url: str,
    expires_at: Optional[dt.datetime],
    alias_on_conflict: Optional[str] = None,
) -> models.URL:
    url = models.URL(
        short_code=short_code,
        long_url=long_url,
        expires_at=expires_at,
    )
    db.add(url)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if alias_on_conflict:
            raise AliasTakenError(f"Alias '{alias_on_conflict}' is already in use") from exc
        raise CodeGenerationError(
            "Could not persist the generated short code because of a uniqueness conflict"
        ) from exc
    db.refresh(url)
    return url


def _generate_unique_code(db: Session) -> str:
    for _ in range(MAX_GENERATION_ATTEMPTS):
        code = generate_code()
        clash = db.query(models.URL).filter(models.URL.short_code == code).first()
        if not clash:
            return code
    # Statistically this should never trigger with a 62^7 keyspace; it exists
    # purely as a defensive guard against an exhausted/misbehaving generator.
    raise CodeGenerationError(
        "Could not generate a unique short code after several attempts"
    )


def get_active_url(db: Session, short_code: str) -> models.URL:
    url = db.query(models.URL).filter(models.URL.short_code == short_code).first()
    if url is None:
        raise URLNotFoundError(f"No URL found for code '{short_code}'")
    if not url.is_active:
        raise URLNotFoundError(f"URL for code '{short_code}' has been deactivated")
    if url.expires_at and url.expires_at < models.utc_now_naive():
        raise URLNotFoundError(f"URL for code '{short_code}' has expired")
    return url


def get_url_or_none(db: Session, short_code: str) -> Optional[models.URL]:
    return db.query(models.URL).filter(models.URL.short_code == short_code).first()


def record_click(
    db: Session,
    url: models.URL,
    referrer: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> models.ClickEvent:
    event = models.ClickEvent(
        url_id=url.id,
        referrer=referrer,
        user_agent=user_agent,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def count_clicks(db: Session, url_id: int) -> int:
    return (
        db.query(func.count(models.ClickEvent.id))
        .filter(models.ClickEvent.url_id == url_id)
        .scalar()
        or 0
    )


def count_clicks_since(db: Session, url_id: int, since: dt.datetime) -> int:
    return (
        db.query(func.count(models.ClickEvent.id))
        .filter(models.ClickEvent.url_id == url_id, models.ClickEvent.clicked_at >= since)
        .scalar()
        or 0
    )


def get_recent_clicks(db: Session, url_id: int, limit: int = 20):
    return (
        db.query(models.ClickEvent)
        .filter(models.ClickEvent.url_id == url_id)
        .order_by(models.ClickEvent.clicked_at.desc())
        .limit(limit)
        .all()
    )


def deactivate_url(db: Session, short_code: str) -> models.URL:
    url = db.query(models.URL).filter(models.URL.short_code == short_code).first()
    if url is None:
        raise URLNotFoundError(f"No URL found for code '{short_code}'")
    url.is_active = False
    db.commit()
    db.refresh(url)
    return url
