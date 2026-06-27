"""
routers/analytics.py
--------------------
Analytics endpoint: click counts over time windows + recent click events.

Aggregation is computed on read (COUNT queries with an index on
(url_id, clicked_at)) rather than maintained as a running counter. At
prototype scale this is simpler and always correct; docs/ARCHITECTURE.md
discusses the trade-off vs. precomputed rollups for high-traffic links.
"""
import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import crud, schemas
from app.database import get_db

router = APIRouter(tags=["analytics"])


@router.get(
    "/api/v1/analytics/{short_code}",
    response_model=schemas.AnalyticsResponse,
    responses={404: {"model": schemas.ErrorResponse}},
)
def get_analytics(short_code: str, db: Session = Depends(get_db)):
    url = crud.get_url_or_none(db, short_code)
    if url is None:
        raise HTTPException(status_code=404, detail=f"No URL found for code '{short_code}'")

    now = crud.models.utc_now_naive()
    recent = crud.get_recent_clicks(db, url.id, limit=20)

    return schemas.AnalyticsResponse(
        short_code=url.short_code,
        total_clicks=crud.count_clicks(db, url.id),
        clicks_last_24h=crud.count_clicks_since(db, url.id, now - dt.timedelta(hours=24)),
        clicks_last_7d=crud.count_clicks_since(db, url.id, now - dt.timedelta(days=7)),
        recent_clicks=[
            schemas.ClickEventResponse(
                clicked_at=c.clicked_at, referrer=c.referrer, user_agent=c.user_agent
            )
            for c in recent
        ],
    )
