"""
schemas.py
----------
Pydantic models defining the API contract (request/response bodies).
Kept separate from ORM models (models.py) so the public API shape can evolve
independently of the persistence schema.
"""
import datetime as dt
from typing import Optional, List

from pydantic import BaseModel, HttpUrl, field_validator


class ShortenRequest(BaseModel):
    long_url: HttpUrl
    custom_alias: Optional[str] = None
    ttl_days: Optional[int] = None  # optional expiry, in days from creation

    @field_validator("custom_alias")
    @classmethod
    def alias_must_be_url_safe(cls, v):
        if v is None:
            return v
        if not v.isalnum() or len(v) > 16:
            raise ValueError(
                "custom_alias must be alphanumeric and at most 16 characters"
            )
        return v

    @field_validator("ttl_days")
    @classmethod
    def ttl_must_be_positive(cls, v):
        if v is not None and v <= 0:
            raise ValueError("ttl_days must be a positive integer")
        return v


class ShortenResponse(BaseModel):
    short_code: str
    short_url: str
    long_url: str
    created_at: dt.datetime
    expires_at: Optional[dt.datetime] = None


class URLInfoResponse(BaseModel):
    short_code: str
    long_url: str
    created_at: dt.datetime
    expires_at: Optional[dt.datetime] = None
    is_active: bool
    total_clicks: int


class ClickEventResponse(BaseModel):
    clicked_at: dt.datetime
    referrer: Optional[str] = None
    user_agent: Optional[str] = None


class AnalyticsResponse(BaseModel):
    short_code: str
    total_clicks: int
    clicks_last_24h: int
    clicks_last_7d: int
    recent_clicks: List[ClickEventResponse]


class ErrorResponse(BaseModel):
    detail: str
