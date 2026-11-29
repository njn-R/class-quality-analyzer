"""The password gate.

The gate is the only thing standing between a public URL and a paid API call, so
it is tested as a contract: what is reachable without a cookie, what is not, and
what a forged or stale cookie does.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from server import auth, main
from src.config import Settings

PASSWORD = "correct horse battery staple"


@pytest.fixture
def gated(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    auth._failures.clear()
    monkeypatch.setattr(main, "settings", lambda: Settings(app_password=PASSWORD))
    return TestClient(main.app)


@pytest.fixture
def open_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    auth._failures.clear()
    monkeypatch.setattr(main, "settings", lambda: Settings())
    return TestClient(main.app)


def test_health_is_reachable_without_a_password(gated: TestClient) -> None:
    """Render's health check carries no cookies; gating it would fail every deploy."""
    response = gated.get("/api/health")
    assert response.status_code == 200
    assert response.json()["gate"] is True


def test_the_api_is_closed_without_a_password(gated: TestClient) -> None:
    assert gated.get("/api/config").status_code == 401
    assert gated.get("/api/analyses/anything").status_code == 401
    assert gated.post("/api/analyses").status_code == 401


def test_a_visitor_gets_a_login_page_not_the_app(gated: TestClient) -> None:
    response = gated.get("/")
    assert response.status_code == 200
    assert 'type="password"' in response.text
    assert "Class Quality Analyser" in response.text


def test_a_wrong_password_is_rejected(gated: TestClient) -> None:
    response = gated.post("/login", data={"password": "guess"}, follow_redirects=False)
    assert response.status_code == 401
    assert "not correct" in response.text
    assert gated.get("/api/config").status_code == 401


def test_the_right_password_sets_an_http_only_cookie(gated: TestClient) -> None:
    response = gated.post("/login", data={"password": PASSWORD}, follow_redirects=False)
    assert response.status_code == 303
    cookie = response.headers["set-cookie"]
    assert auth.COOKIE_NAME in cookie
    assert "HttpOnly" in cookie
    assert "Path=/" in cookie

    assert gated.get("/api/config").status_code == 200


def test_a_link_token_authorises_and_then_strips_itself(gated: TestClient) -> None:
    response = gated.get(f"/?k={PASSWORD}", follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.endswith("/") and "k=" not in location
    assert auth.COOKIE_NAME in response.headers["set-cookie"]

    assert gated.get("/api/config").status_code == 200


def test_a_bad_token_is_not_authorised(gated: TestClient) -> None:
    response = gated.get("/?k=wrong", follow_redirects=False)
    assert response.status_code == 200
    assert 'type="password"' in response.text


def test_a_forged_cookie_is_rejected(gated: TestClient) -> None:
    gated.cookies.set(auth.COOKIE_NAME, "9999999999.deadbeef")
    assert gated.get("/api/config").status_code == 401


def test_an_expired_cookie_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "settings", lambda: Settings(app_password=PASSWORD))
    client = TestClient(main.app)
    stale = auth.issue_token(PASSWORD, issued_at=time.time() - auth.MAX_AGE_S - 120)
    client.cookies.set(auth.COOKIE_NAME, stale)
    assert client.get("/api/config").status_code == 401


def test_rotating_the_password_invalidates_old_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "settings", lambda: Settings(app_password="a new password"))
    client = TestClient(main.app)
    client.cookies.set(auth.COOKIE_NAME, auth.issue_token(PASSWORD))
    assert client.get("/api/config").status_code == 401


def test_guessing_is_throttled(gated: TestClient) -> None:
    for _ in range(auth.MAX_FAILURES):
        gated.post("/login", data={"password": "guess"})
    response = gated.post("/login", data={"password": PASSWORD}, follow_redirects=False)
    assert response.status_code == 429
    assert "Too many attempts" in response.text


def test_logout_clears_the_cookie(gated: TestClient) -> None:
    gated.post("/login", data={"password": PASSWORD})
    assert gated.get("/api/config").status_code == 200
    gated.post("/logout", follow_redirects=False)
    assert gated.get("/api/config").status_code == 401


def test_an_unset_password_leaves_the_app_open(open_client: TestClient) -> None:
    """Localhost needs no ceremony, and an empty value must never match."""
    assert open_client.get("/api/config").status_code == 200
    assert open_client.get("/api/health").json()["gate"] is False
    assert auth.check_password("", "") is False
