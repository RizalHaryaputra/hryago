from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "db_path", tmp_path / "shortlink.db")
    monkeypatch.setattr(settings, "admin_user", "admin")
    monkeypatch.setattr(settings, "admin_pass", "secret-pass")
    monkeypatch.setattr(settings, "base_url", "https://go.hryalabs.web.id")
    monkeypatch.setattr(settings, "root_redirect_url", "https://hryalabs.web.id")
    monkeypatch.setattr(settings, "cookie_secure", False)
    init_db()
    with TestClient(app) as test_client:
        yield test_client


def _login(client: TestClient) -> None:
    res = client.post(
        "/login",
        data={"username": "admin", "password": "secret-pass"},
        follow_redirects=False,
    )
    assert res.status_code == 303
    assert res.headers["location"] == "/"


def test_health_and_root_dashboard_flow(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}

    root_unauth = client.get("/", follow_redirects=False)
    assert root_unauth.status_code == 303
    assert root_unauth.headers["location"] == "/login"

    legacy_admin = client.get("/admin", follow_redirects=False)
    assert legacy_admin.status_code == 303
    assert legacy_admin.headers["location"] == "/"

    _login(client)
    root_auth = client.get("/", follow_redirects=False)
    assert root_auth.status_code == 200
    assert "Pendekkan URL baru" in root_auth.text

    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.json()["display"] == "standalone"

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "javascript" in sw.headers["content-type"]

    icon = client.get("/static/icons/icon-192.png")
    assert icon.status_code == 200
    assert icon.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_admin_requires_auth(client: TestClient):
    res = client.get("/", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/login"

    api_res = client.get("/api/links")
    assert api_res.status_code == 401


def test_create_redirect_analytics_and_bot_filter(client: TestClient):
    _login(client)

    created = client.post(
        "/api/links",
        json={"target_url": "https://github.com/RizalHaryaputra", "slug": "github", "title": "Profil GitHub"},
    )
    assert created.status_code == 201
    link = created.json()
    assert link["slug"] == "github"
    assert link["short_url"] == "https://go.hryalabs.web.id/github"

    # Real mobile click from LinkedIn should be counted.
    r1 = client.get(
        "/github",
        headers={
            "user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148",
            "referer": "https://www.linkedin.com/in/rizal",
        },
        follow_redirects=False,
    )
    assert r1.status_code == 307
    assert r1.headers["location"] == "https://github.com/RizalHaryaputra"

    # WhatsApp link preview bot should redirect but not increment clicks.
    r2 = client.get(
        "/github",
        headers={"user-agent": "WhatsApp/2.23.20.0"},
        follow_redirects=False,
    )
    assert r2.status_code == 307

    stats = client.get(f"/api/links/{link['id']}/analytics")
    assert stats.status_code == 200
    data = stats.json()
    assert data["link"]["clicks"] == 1
    assert data["devices"]["Mobile"] == 1
    assert data["devices"]["Desktop"] == 0
    assert data["referers"][0] == {"name": "LinkedIn", "count": 1}


def test_auto_slug_validation_and_reserved_slugs(client: TestClient):
    _login(client)

    auto = client.post("/api/links", json={"target_url": "https://example.com/demo"})
    assert auto.status_code == 201
    assert len(auto.json()["slug"]) == 5

    reserved = client.post("/api/links", json={"target_url": "https://example.com", "slug": "admin"})
    assert reserved.status_code == 422

    bad_scheme = client.post("/api/links", json={"target_url": "javascript:alert(1)"})
    assert bad_scheme.status_code == 422

    self_loop = client.post("/api/links", json={"target_url": "https://go.hryalabs.web.id/abc"})
    assert self_loop.status_code == 422


def test_qr_svg_and_png_generation(client: TestClient):
    _login(client)
    client.post("/api/links", json={"target_url": "https://example.com/cv", "slug": "cv"})

    svg = client.get("/api/qr/cv?format=svg")
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in svg.content

    png = client.get("/api/qr/cv?format=png&download=1")
    assert png.status_code == 200
    assert png.headers["content-type"] == "image/png"
    assert 'attachment; filename="qr-cv.png"' in png.headers["content-disposition"]
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_toggle_expiry_and_delete(client: TestClient):
    _login(client)

    past = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    expired = client.post(
        "/api/links",
        json={"target_url": "https://example.com/old", "slug": "lama", "expires_at": past},
    ).json()

    r_exp = client.get("/lama", follow_redirects=False)
    assert r_exp.status_code == 410

    active = client.post(
        "/api/links",
        json={"target_url": "https://example.com/ok", "slug": "aktif"},
    ).json()
    client.patch(f"/api/links/{active['id']}", json={"is_active": False})
    r_off = client.get("/aktif", follow_redirects=False)
    assert r_off.status_code == 410

    deleted = client.delete(f"/api/links/{expired['id']}")
    assert deleted.status_code == 204
    r_404 = client.get("/lama", follow_redirects=False)
    assert r_404.status_code == 404
