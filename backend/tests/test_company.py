import asyncio
from types import SimpleNamespace

import pytest

from openui import company


def fake_request(headers=None, host="10.0.0.5"):
    return SimpleNamespace(
        headers={k.lower(): v for k, v in (headers or {}).items()},
        client=SimpleNamespace(host=host),
    )


@pytest.mark.parametrize(
    "model,expected",
    [
        ("gpt-4o", "openai"),
        ("groq/llama3", "groq"),
        ("litellm/cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit", "litellm"),
        ("ollama/llava", "ollama"),
        ("dummy", "dummy"),
    ],
)
def test_provider_of(model, expected):
    assert company.provider_of(model) == expected


def test_provider_allowed_only_whitelist():
    allowed = ("litellm",)
    assert company.provider_allowed("litellm/x", allowed)
    assert not company.provider_allowed("gpt-4o", allowed)
    assert not company.provider_allowed("groq/llama3", allowed)
    assert not company.provider_allowed("dummy", allowed)


def test_parse_providers_defaults_to_all():
    assert company._parse_providers("") == company.ALL_PROVIDERS
    assert company._parse_providers(" litellm , ollama ") == ("litellm", "ollama")


def test_parse_limits():
    assert company._parse_limits("3/60, 40/86400") == [(3, 60), (40, 86400)]
    assert company._parse_limits(None) == []


def test_parse_labels_rejects_non_object():
    assert company._parse_labels('{"a": "b"}') == {"a": "b"}
    with pytest.raises(ValueError):
        company._parse_labels('["a"]')


def test_output_token_budget_caps():
    assert (
        company.output_token_budget(1000, context_tokens=65536, max_output=8192) == 8192
    )
    assert (
        company.output_token_budget(60000, context_tokens=65536, max_output=8192)
        == 5516
    )
    assert company.output_token_budget(100, context_tokens=4096, max_output=0) == 3976


def test_route_disabled():
    disabled = ("/v1/login", "/v1/share")
    assert company.route_disabled("/v1/login", disabled)
    assert company.route_disabled("/v1/share/abc", disabled)
    assert not company.route_disabled("/v1/loginx", disabled)
    assert not company.route_disabled("/v1/session", disabled)


SECRET = "s3cret-from-gateway"


def test_forwarded_headers_ignored_without_secret_config(monkeypatch):
    monkeypatch.setattr(company, "GATEWAY_SECRET", "")
    req = fake_request(
        {"X-Forwarded-User": "alice", "X-Real-IP": "10.1.1.9", "X-Gateway-Secret": ""}
    )
    assert company.forwarded_user(req) is None
    assert company.client_key(req) == "ip:10.0.0.5"


def test_forged_forwarded_user_without_secret_header(monkeypatch):
    monkeypatch.setattr(company, "GATEWAY_SECRET", SECRET)
    req = fake_request({"X-Forwarded-User": "alice", "X-Real-IP": "10.1.1.9"})
    assert company.forwarded_user(req) is None
    assert company.forwarded_email(req) is None
    assert company.client_key(req) == "ip:10.0.0.5"


def test_forged_forwarded_user_with_wrong_secret(monkeypatch):
    monkeypatch.setattr(company, "GATEWAY_SECRET", SECRET)
    req = fake_request(
        {"X-Forwarded-User": "alice", "X-Gateway-Secret": "guess", "X-Real-IP": "1.2.3.4"}
    )
    assert company.forwarded_user(req) is None
    assert company.client_key(req) == "ip:10.0.0.5"


def test_forwarded_user_trusted_with_gateway_secret(monkeypatch):
    monkeypatch.setattr(company, "GATEWAY_SECRET", SECRET)
    req = fake_request(
        {
            "X-Forwarded-User": "alice",
            "X-Forwarded-Email": "alice@example.com",
            "X-Gateway-Secret": SECRET,
        }
    )
    assert company.forwarded_user(req) == "alice"
    assert company.forwarded_email(req) == "alice@example.com"
    assert company.client_key(req) == "user:alice"


def test_client_key_falls_back_to_real_ip(monkeypatch):
    monkeypatch.setattr(company, "GATEWAY_SECRET", SECRET)
    req = fake_request({"X-Real-IP": "10.1.1.9", "X-Gateway-Secret": SECRET})
    assert company.client_key(req) == "ip:10.1.1.9"


def test_rate_limiter_sliding_window():
    now = [0.0]
    limiter = company.RateLimiter([(2, 60), (3, 3600)], clock=lambda: now[0])
    assert limiter.check("u") is None
    assert limiter.check("u") is None
    assert limiter.check("u") == 61
    assert limiter.check("other") is None
    now[0] = 61
    assert limiter.check("u") is None
    now[0] = 130
    wait = limiter.check("u")
    assert wait is not None and wait > 60


def test_rate_limiter_disabled():
    limiter = company.RateLimiter([])
    assert all(limiter.check("u") is None for _ in range(100))


def _run_gated(gate, fail_on=None):
    from starlette.requests import ClientDisconnect
    from starlette.responses import StreamingResponse

    async def stream():
        yield "chunk"

    inner = StreamingResponse(stream())
    response = company.release_after(inner, gate.release)

    async def send(message):
        if message["type"] == fail_on:
            raise OSError("client disconnected")

    async def receive():
        return {"type": "http.disconnect"}

    async def run():
        try:
            await response(
                {"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send
            )
        except (OSError, ClientDisconnect):
            pass

    asyncio.run(run())


@pytest.mark.parametrize("fail_on", [None, "http.response.start", "http.response.body"])
def test_release_after_frees_slot_however_response_ends(fail_on):
    gate = company.ConcurrencyGate(1)
    assert gate.try_acquire()
    assert not gate.try_acquire()
    _run_gated(gate, fail_on)
    assert gate.active == 0
    assert gate.try_acquire()


def test_release_after_releases_once():
    from starlette.responses import Response

    gate = company.ConcurrencyGate(2)
    assert gate.try_acquire()
    assert gate.try_acquire()
    released = []
    response = company.release_after(
        Response("x"),
        lambda: released.append(1),
    )

    async def send(message):
        pass

    async def receive():
        return {"type": "http.disconnect"}

    scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
    asyncio.run(response(scope, receive, send))
    asyncio.run(response(scope, receive, send))
    assert released == [1]


def test_concurrency_gate_unlimited():
    gate = company.ConcurrencyGate(0)
    assert all(gate.try_acquire() for _ in range(10))
