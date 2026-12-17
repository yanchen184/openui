import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from openui import company, publish
from openui.server import app

client = TestClient(app)
GATEWAY_SECRET = "test-gateway-secret"
PUBLISH_SECRET = "test-publish-secret"


@pytest.fixture
def upstream(monkeypatch):
    """以 httpx.MockTransport 取代 wez-html，記下每個收到的請求。"""
    monkeypatch.setattr(company, "GATEWAY_SECRET", GATEWAY_SECRET)
    monkeypatch.setattr(company, "WEZHTML_URL", "http://wez-html.test")
    monkeypatch.setattr(company, "WEZHTML_PUBLISH_SECRET", PUBLISH_SECRET)
    monkeypatch.setattr(
        company, "publish_rate_limiter", company.RateLimiter([(100, 60)])
    )
    state = {"requests": [], "response": httpx.Response(200, json={})}

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        return state["response"]

    monkeypatch.setattr(
        publish,
        "make_client",
        lambda: httpx.AsyncClient(
            base_url=company.WEZHTML_URL, transport=httpx.MockTransport(handler)
        ),
    )
    return state


def gw(user):
    return {"X-Forwarded-User": user, "X-Gateway-Secret": GATEWAY_SECRET}


BODY = {"site": "demo-page", "project_name": "示範", "html": "<html>hi</html>"}


def test_publish_without_gateway_identity_is_401(upstream):
    for headers in (
        {},
        {"X-Forwarded-User": "alice"},
        {"X-Forwarded-User": "alice", "X-Gateway-Secret": "wrong"},
    ):
        response = client.post("/v1/publish", json=BODY, headers=headers)
        assert response.status_code == 401, headers
        check = client.get("/v1/publish/check?site=demo-page", headers=headers)
        assert check.status_code == 401, headers
    assert upstream["requests"] == []


def test_publish_forwards_gateway_identity_and_secret(upstream):
    upstream["response"] = httpx.Response(
        200,
        json={
            "status": "ok",
            "site": "demo-page",
            "url": "http://html.test/demo-page/",
            "uploader": "alice",
            "updated": False,
        },
    )
    body = {**BODY, "identity": "mallory"}
    response = client.post("/v1/publish", json=body, headers=gw("alice"))
    assert response.status_code == 200
    assert response.json()["url"] == "http://html.test/demo-page/"

    [sent] = upstream["requests"]
    assert sent.method == "POST"
    assert sent.url.path == "/api/publish"
    assert sent.headers["X-Publish-Secret"] == PUBLISH_SECRET
    sent_body = json.loads(sent.content)
    assert sent_body == {
        "site": "demo-page",
        "identity": "alice",
        "project_name": "示範",
        "html": "<html>hi</html>",
    }


def test_publish_passes_through_other_owner_403(upstream):
    upstream["response"] = httpx.Response(
        403, json={"status": "taken", "site": "demo-page", "owner": "bob"}
    )
    response = client.post("/v1/publish", json=BODY, headers=gw("alice"))
    assert response.status_code == 403
    assert response.json()["owner"] == "bob"
    assert response.json()["error"]["code"] == "taken"


def test_publish_upstream_secret_rejected_is_502(upstream):
    upstream["response"] = httpx.Response(401, json={"error": "bad publish secret"})
    response = client.post("/v1/publish", json=BODY, headers=gw("alice"))
    assert response.status_code == 502


def test_publish_check_forwards_identity(upstream):
    upstream["response"] = httpx.Response(
        200, json={"status": "mine", "site": "demo-page", "owner": "alice"}
    )
    response = client.get(
        "/v1/publish/check?site=demo-page&identity=mallory", headers=gw("alice")
    )
    assert response.status_code == 200
    assert response.json()["status"] == "mine"
    [sent] = upstream["requests"]
    assert sent.url.params["identity"] == "alice"
    assert sent.url.params["site"] == "demo-page"
    assert sent.headers["X-Publish-Secret"] == PUBLISH_SECRET


def test_publish_rejects_bad_site_name(upstream):
    for site in ("Bad Name", "", "a" * 41, "../x"):
        response = client.post(
            "/v1/publish", json={**BODY, "site": site}, headers=gw("alice")
        )
        assert response.status_code == 400, site
    assert upstream["requests"] == []


def test_publish_disabled_without_settings(upstream, monkeypatch):
    monkeypatch.setattr(company, "WEZHTML_PUBLISH_SECRET", "")
    response = client.post("/v1/publish", json=BODY, headers=gw("alice"))
    assert response.status_code == 503


def test_publish_rate_limited(upstream, monkeypatch):
    monkeypatch.setattr(company, "publish_rate_limiter", company.RateLimiter([(1, 60)]))
    assert client.post("/v1/publish", json=BODY, headers=gw("alice")).status_code == 200
    response = client.post("/v1/publish", json=BODY, headers=gw("alice"))
    assert response.status_code == 429


def test_publish_inlines_placeholder_svgs(upstream):
    html = (
        '<img src="http://10.1.1.7:8769/openui/48x48.svg?text=%F0%9F%93%85">'
        '<img src="/openui/24.svg">'
        '<img src="https://placehold.co/600x400">'
    )
    response = client.post(
        "/v1/publish", json={**BODY, "html": html}, headers=gw("alice")
    )
    assert response.status_code == 200
    sent_html = json.loads(upstream["requests"][0].content)["html"]
    assert "/openui/" not in sent_html
    assert "https://placehold.co/600x400" in sent_html
    uris = [part.split('"')[0] for part in sent_html.split("base64,")[1:]]
    assert len(uris) == 2
    first = base64.b64decode(uris[0]).decode()
    assert "📅" in first and 'width="48"' in first
    assert "<path" in base64.b64decode(uris[1]).decode()


def test_render_svg_still_serves_placeholders():
    response = client.get("/openui/32.svg?text=%E2%AD%90")
    assert response.status_code == 200
    assert "⭐" in response.text
    assert response.headers["access-control-allow-origin"] == "*"
    fallback = client.get("/openui/abc.svg")
    assert fallback.status_code == 200 and "<path" in fallback.text
