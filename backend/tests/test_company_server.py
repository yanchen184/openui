import pytest
from fastapi.testclient import TestClient

from openai.types import Model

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


def test_chat_streams_and_releases_slot(monkeypatch):
    from starlette.responses import StreamingResponse

    from openui import server

    async def chunks():
        yield b"data: hello\n\n"

    async def fake_upstream(request):
        return StreamingResponse(chunks(), media_type="text/event-stream")

    gate = company.ConcurrencyGate(1)
    monkeypatch.setattr(company, "concurrency_gate", gate)
    monkeypatch.setattr(company, "rate_limiter", company.RateLimiter([]))
    monkeypatch.setattr(server, "upstream_chat_completions", fake_upstream)
    c = TestClient(app)
    c.get("/v1/session", headers=gw("erin"))
    response = c.post(
        "/v1/chat/completions",
        headers=gw("erin"),
        json={"model": "litellm/x", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 200
    assert response.text == "data: hello\n\n"
    assert gate.active == 0


def test_placeholder_icons_load_in_sandboxed_preview():
    # 預覽 iframe 沒有 allow-same-origin，origin 是 null，圖示要允許跨來源。
    for path in ("/openui/24x24.svg?text=%E2%AD%90", "/openui/24x24.svg"):
        response = client.get(path, headers={"Origin": "null"})
        assert response.status_code == 200, path
        assert response.headers.get("access-control-allow-origin") == "*", path


def test_health_ok_when_allowed_provider_lists_models(monkeypatch):
    from openui import server

    async def litellm_models():
        return [Model(id="cyankiwi/gemma", object="model", created=0, owned_by="vllm")]

    monkeypatch.setattr(server, "get_litellm_models", litellm_models)
    response = client.get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "models": 1}


def test_health_503_when_no_model_reachable(monkeypatch):
    from openui import server

    async def none():
        return []

    monkeypatch.setattr(server, "get_litellm_models", none)
    response = client.get("/v1/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "models": 0}


def test_health_ignores_disallowed_providers(monkeypatch):
    from openui import server

    async def boom():
        raise AssertionError("disallowed provider must not be queried")

    async def none():
        return []

    monkeypatch.setattr(server, "get_openai_models", boom)
    monkeypatch.setattr(server, "get_litellm_models", none)
    assert client.get("/v1/health").status_code == 503
