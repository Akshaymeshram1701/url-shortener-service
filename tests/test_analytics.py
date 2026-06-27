"""
test_analytics.py
------------------
Tests for the analytics endpoint and crud-layer aggregation helpers.
"""
import datetime as dt

from app import crud, models


def test_analytics_counts_total_and_windowed_clicks(client, db_session):
    create = client.post(
        "/api/v1/shorten", json={"long_url": "https://example.com/analytics"}
    )
    code = create.json()["short_code"]

    client.get(f"/{code}", follow_redirects=False)
    client.get(f"/{code}", follow_redirects=False)

    url = db_session.query(models.URL).filter_by(short_code=code).first()
    old_click = models.ClickEvent(
        url_id=url.id, clicked_at=models.utc_now_naive() - dt.timedelta(days=10)
    )
    db_session.add(old_click)
    db_session.commit()

    resp = client.get(f"/api/v1/analytics/{code}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_clicks"] == 3
    assert body["clicks_last_24h"] == 2
    assert body["clicks_last_7d"] == 2
    assert len(body["recent_clicks"]) == 3


def test_analytics_for_unknown_code_returns_404(client):
    resp = client.get("/api/v1/analytics/nope")
    assert resp.status_code == 404


def test_record_click_captures_referrer_and_user_agent(client, db_session):
    create = client.post(
        "/api/v1/shorten", json={"long_url": "https://example.com/ua"}
    )
    code = create.json()["short_code"]

    client.get(
        f"/{code}",
        headers={"referer": "https://google.com", "user-agent": "pytest-agent"},
        follow_redirects=False,
    )

    url = db_session.query(models.URL).filter_by(short_code=code).first()
    recent = crud.get_recent_clicks(db_session, url.id)
    assert recent[0].referrer == "https://google.com"
    assert recent[0].user_agent == "pytest-agent"
