"""
routers/urls.py
---------------
Endpoints for creating short URLs, resolving/redirecting them, fetching
metadata, and deactivating them.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app import crud, schemas
from app.database import get_db

router = APIRouter(tags=["urls"])


@router.post(
    "/api/v1/shorten",
    response_model=schemas.ShortenResponse,
    status_code=201,
    responses={409: {"model": schemas.ErrorResponse}, 500: {"model": schemas.ErrorResponse}},
)
def shorten_url(
    payload: schemas.ShortenRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    try:
        url = crud.create_short_url(
            db,
            long_url=str(payload.long_url),
            custom_alias=payload.custom_alias,
            ttl_days=payload.ttl_days,
        )
    except crud.AliasTakenError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except crud.CodeGenerationError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    return schemas.ShortenResponse(
        short_code=url.short_code,
        short_url=str(request.url_for("redirect_to_long_url", short_code=url.short_code)),
        long_url=url.long_url,
        created_at=url.created_at,
        expires_at=url.expires_at,
    )


@router.get(
    "/{short_code}",
    responses={404: {"model": schemas.ErrorResponse}},
)
def redirect_to_long_url(
    short_code: str, request: Request, db: Session = Depends(get_db)
):
    try:
        url = crud.get_active_url(db, short_code)
    except crud.URLNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    crud.record_click(
        db,
        url,
        referrer=request.headers.get("referer"),
        user_agent=request.headers.get("user-agent"),
    )
    return RedirectResponse(url=url.long_url, status_code=302)


@router.get(
    "/api/v1/urls/{short_code}",
    response_model=schemas.URLInfoResponse,
    responses={404: {"model": schemas.ErrorResponse}},
)
def get_url_info(short_code: str, db: Session = Depends(get_db)):
    url = crud.get_url_or_none(db, short_code)
    if url is None:
        raise HTTPException(status_code=404, detail=f"No URL found for code '{short_code}'")

    return schemas.URLInfoResponse(
        short_code=url.short_code,
        long_url=url.long_url,
        created_at=url.created_at,
        expires_at=url.expires_at,
        is_active=url.is_active,
        total_clicks=crud.count_clicks(db, url.id),
    )


@router.delete(
    "/api/v1/urls/{short_code}",
    response_model=schemas.URLInfoResponse,
    responses={404: {"model": schemas.ErrorResponse}},
)
def deactivate_url(short_code: str, db: Session = Depends(get_db)):
    try:
        url = crud.deactivate_url(db, short_code)
    except crud.URLNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    return schemas.URLInfoResponse(
        short_code=url.short_code,
        long_url=url.long_url,
        created_at=url.created_at,
        expires_at=url.expires_at,
        is_active=url.is_active,
        total_clicks=crud.count_clicks(db, url.id),
    )
