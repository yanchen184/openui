import pytest
from fastapi.testclient import TestClient

from openui import company
from openui.server import app

client = TestClient(app)
SECRET = "test-gateway-secret"


@pytest.fixture(autouse=True)
def company_settings(monkeypatch):
    monkeypatch.setattr(company, "ALLOWED_PROVIDERS", ("litellm",))
    monkeypatch.setattr(
        company, "DISABLED_ROUTES", ("/v1/login", "/v1/callback", "/v1/share")
    )
    monkeypatch.setattr(company, "GATEWAY_SECRET", SECRET)


def gw(user):
    return {"X-Forwarded-User": user, "X-Gateway-Secret": SECRET}


def test_disabled_routes_return_404():
    for path in ("/v1/login", "/v1/callback", "/v1/share/abc"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 404, path


def test_session_uses_forwarded_user():
    c = TestClient(app)
    alice = c.get("/v1/session", headers=gw("alice"))
    assert alice.status_code == 200
    assert alice.json()["username"] == "alice"
    bob = c.get("/v1/session", headers=gw("bob"))
    assert bob.json()["username"] == "bob"


def test_chat_rejects_external_provider():
    c = TestClient(app)
    c.get("/v1/session", headers=gw("carol"))
    response = c.post(
        "/v1/chat/completions",
        headers=gw("carol"),
        json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 403


def test_chat_rate_limited(monkeypatch):
    monkeypatch.setattr(company, "rate_limiter", company.RateLimiter([(0, 60)]))
    c = TestClient(app)
    c.get("/v1/session", headers=gw("dave"))
    response = c.post(
        "/v1/chat/completions",
        headers=gw("dave"),
        json={"model": "litellm/x", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 429
    assert "Retry-After" in response.headers


def test_models_hide_external_providers():
    response = client.get("/v1/models")
    assert response.status_code == 200
    models = response.json()["models"]
    assert models["openai"] == []
    assert models["groq"] == []
    assert models["ollama"] == []


def test_session_ignores_forged_forwarded_user():
    c = TestClient(app)
    forged = c.get(
        "/v1/session",
        headers={"X-Forwarded-User": "mallory-target", "X-Gateway-Secret": "wrong"},
    )
    assert forged.status_code == 200
    assert forged.json()["username"] != "mallory-target"
