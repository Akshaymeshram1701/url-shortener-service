"""
test_urls.py
------------
Unit/integration tests for the shorten/redirect/info/deactivate endpoints.
"""

from unittest.mock import patch
import datetime as dt

from sqlalchemy.exc import IntegrityError

from app import crud, models


def test_shorten_creates_valid_short_code(client):
    resp = client.post("/api/v1/shorten", json={"long_url": "https://example.com/page"})
    assert resp.status_code == 201
    body = resp.json()
    assert len(body["short_code"]) == 7
    assert body["long_url"] == "https://example.com/page"
    assert body["short_url"].endswith(body["short_code"])


def test_shorten_uses_request_host_for_short_url(client):
    resp = client.post(
        "/api/v1/shorten",
        json={"long_url": "https://example.com/host-aware"},
        headers={"host": "short.test:9000"},
    )

    assert resp.status_code == 201
    assert resp.json()["short_url"].startswith("http://short.test:9000/")


def test_shorten_with_custom_alias(client):
    resp = client.post(
        "/api/v1/shorten",
        json={"long_url": "https://example.com/x", "custom_alias": "myalias"},
    )
    assert resp.status_code == 201
    assert resp.json()["short_code"] == "myalias"


def test_shorten_rejects_duplicate_alias(client):
    client.post(
        "/api/v1/shorten",
        json={"long_url": "https://example.com/a", "custom_alias": "dup1"},
    )
    resp = client.post(
        "/api/v1/shorten",
        json={"long_url": "https://example.com/b", "custom_alias": "dup1"},
    )
    assert resp.status_code == 409


def test_shorten_maps_alias_uniqueness_conflict_to_409(client):
    with patch("app.crud.Session.commit", side_effect=IntegrityError("stmt", {}, Exception())):
        resp = client.post(
            "/api/v1/shorten",
            json={"long_url": "https://example.com/c", "custom_alias": "race1"},
        )

    assert resp.status_code == 409
    assert "already in use" in resp.json()["detail"]


def test_shorten_retries_generated_code_collision(client):
    original_commit = client.app.dependency_overrides[next(iter(client.app.dependency_overrides))].__closure__[0].cell_contents.commit

    def flaky_commit():
        if not hasattr(flaky_commit, "calls"):
            flaky_commit.calls = 0
        flaky_commit.calls += 1
        if flaky_commit.calls == 1:
            raise IntegrityError("stmt", {}, Exception())
        return original_commit()

    with patch("app.crud.generate_code", side_effect=["abcdef1", "abcdef2"]), patch(
        "app.crud.Session.commit", side_effect=flaky_commit
    ):
        resp = client.post(
            "/api/v1/shorten",
            json={"long_url": "https://example.com/collision-retry"},
        )

    assert resp.status_code == 201
    assert resp.json()["short_code"] == "abcdef2"


def test_shorten_rejects_invalid_alias(client):
    resp = client.post(
        "/api/v1/shorten",
        json={"long_url": "https://example.com/a", "custom_alias": "bad alias!"},
    )
    assert resp.status_code == 422


def test_shorten_rejects_invalid_url(client):
    resp = client.post("/api/v1/shorten", json={"long_url": "not-a-url"})
    assert resp.status_code == 422


def test_health_route_is_not_shadowed_by_short_code_redirect(client):
    resp = client.get("/health", follow_redirects=False)
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_redirect_follows_to_long_url(client):
    create = client.post(
        "/api/v1/shorten", json={"long_url": "https://example.com/redirect-me"}
    )
    code = create.json()["short_code"]
    resp = client.get(f"/{code}", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["location"] == "https://example.com/redirect-me"


def test_redirect_unknown_code_returns_404(client):
    resp = client.get("/doesnotexist")
    assert resp.status_code == 404


def test_url_info_reports_click_count(client):
    create = client.post(
        "/api/v1/shorten", json={"long_url": "https://example.com/info"}
    )
    code = create.json()["short_code"]
    client.get(f"/{code}", follow_redirects=False)
    client.get(f"/{code}", follow_redirects=False)

    info = client.get(f"/api/v1/urls/{code}")
    assert info.status_code == 200
    assert info.json()["total_clicks"] == 2


def test_deactivate_blocks_future_redirects(client):
    create = client.post(
        "/api/v1/shorten", json={"long_url": "https://example.com/deactivate"}
    )
    code = create.json()["short_code"]

    deact = client.delete(f"/api/v1/urls/{code}")
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    resp = client.get(f"/{code}", follow_redirects=False)
    assert resp.status_code == 404


def test_expired_url_returns_404(client, db_session):
    url = crud.create_short_url(db_session, "https://example.com/expired", ttl_days=1)
    url.expires_at = models.utc_now_naive() - dt.timedelta(days=1)
    db_session.commit()

    resp = client.get(f"/{url.short_code}", follow_redirects=False)
    assert resp.status_code == 404
