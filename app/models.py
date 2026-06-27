"""
models.py
---------
ORM models for the URL shortener.

Design notes (see docs/ARCHITECTURE.md for full rationale):
- URL: stores the mapping from short_code -> long_url plus metadata.
- ClickEvent: one row per redirect/click, the raw event log that analytics
  aggregates are computed from. Kept separate from URL so write-heavy click
  logging never contends with read-heavy URL lookups, and so we can later
  move click logging to an async queue/stream without touching URL schema.
"""
import datetime as dt

from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, Boolean, Index
)
from sqlalchemy.orm import relationship

from app.database import Base


def utc_now_naive() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(tzinfo=None)


class URL(Base):
    __tablename__ = "urls"

    id = Column(Integer, primary_key=True, index=True)
    short_code = Column(String(16), unique=True, nullable=False, index=True)
    long_url = Column(String(2048), nullable=False)
    created_at = Column(DateTime, default=utc_now_naive, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    clicks = relationship(
        "ClickEvent", back_populates="url", cascade="all, delete-orphan"
    )


class ClickEvent(Base):
    __tablename__ = "click_events"

    id = Column(Integer, primary_key=True, index=True)
    url_id = Column(Integer, ForeignKey("urls.id"), nullable=False)
    clicked_at = Column(DateTime, default=utc_now_naive, nullable=False)
    referrer = Column(String(512), nullable=True)
    user_agent = Column(String(512), nullable=True)

    url = relationship("URL", back_populates="clicks")


# Composite index used by analytics time-window queries
Index("ix_click_events_url_id_clicked_at", ClickEvent.url_id, ClickEvent.clicked_at)
