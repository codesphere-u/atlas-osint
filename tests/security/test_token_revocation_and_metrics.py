"""Security tests for JWT token versioning/revocation and Prometheus /metrics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from shared.config import reset_settings_cache


def _login(client: TestClient, email: str, password: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    client.cookies.clear()
    return str(r.json()["access_token"])


def test_logout_immediately_revokes_bearer_jwt(client: TestClient, admin_headers: dict[str, str]) -> None:
    # Create a dedicated analyst so we don't invalidate the shared admin fixture
    r = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={"email": "revoke1@example.org", "password": "Strong-Password-2026!", "role": "analyst"},
    )
    assert r.status_code == 201
    token = _login(client, "revoke1@example.org", "Strong-Password-2026!")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    # Logout with the Bearer token revokes it immediately
    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 204
    after = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401
    assert "revoked" in after.json()["detail"].lower()

    # Re-login issues a fresh valid token at the incremented version
    token2 = _login(client, "revoke1@example.org", "Strong-Password-2026!")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code == 200


def test_revoke_all_and_admin_revoke_invalidate_tokens(client: TestClient, admin_headers: dict[str, str]) -> None:
    r = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={"email": "revoke2@example.org", "password": "Strong-Password-2026!", "role": "analyst"},
    )
    assert r.status_code == 201
    uid = r.json()["id"]

    t1 = _login(client, "revoke2@example.org", "Strong-Password-2026!")
    t2 = _login(client, "revoke2@example.org", "Strong-Password-2026!")
    assert client.post("/api/v1/auth/revoke-all", headers={"Authorization": f"Bearer {t1}"}).status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t1}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t2}"}).status_code == 401

    t3 = _login(client, "revoke2@example.org", "Strong-Password-2026!")
    rev = client.post(
        f"/api/v1/admin/users/{uid}/revoke-tokens",
        headers=admin_headers,
    )
    assert rev.status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t3}"}).status_code == 401


def test_password_change_revokes_existing_tokens(client: TestClient, admin_headers: dict[str, str]) -> None:
    r = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={"email": "revoke3@example.org", "password": "Strong-Password-2026!", "role": "viewer"},
    )
    assert r.status_code == 201
    uid = r.json()["id"]
    tok = _login(client, "revoke3@example.org", "Strong-Password-2026!")

    upd = client.patch(
        f"/api/v1/admin/users/{uid}",
        headers=admin_headers,
        json={"password": "New-Strong-Password-2026!"},
    )
    assert upd.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_prometheus_metrics_endpoint(client: TestClient, monkeypatch) -> None:
    # Touch /healthz so HTTP metrics have at least one observation
    assert client.get("/healthz").status_code == 200
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    body = res.text
    assert "atlas_build_info{" in body
    assert "atlas_adapters_registered_total" in body
    assert "atlas_http_requests_total" in body

    # Token-gated mode
    monkeypatch.setenv("ATLAS_METRICS_TOKEN", "scrape-secret-123")
    reset_settings_cache()
    try:
        assert client.get("/metrics").status_code == 401
        ok = client.get("/metrics", headers={"Authorization": "Bearer scrape-secret-123"})
        assert ok.status_code == 200
    finally:
        monkeypatch.delenv("ATLAS_METRICS_TOKEN", raising=False)
        reset_settings_cache()
