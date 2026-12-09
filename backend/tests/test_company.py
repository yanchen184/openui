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


def test_forwarded_user_requires_trust(monkeypatch):
    req = fake_request({"X-Forwarded-User": "alice", "X-Real-IP": "10.1.1.9"})
    monkeypatch.setattr(company, "TRUST_FORWARDED_USER", False)
    assert company.forwarded_user(req) is None
    assert company.client_key(req) == "ip:10.0.0.5"
    monkeypatch.setattr(company, "TRUST_FORWARDED_USER", True)
    assert company.forwarded_user(req) == "alice"
    assert company.client_key(req) == "user:alice"


def test_client_key_falls_back_to_real_ip(monkeypatch):
    monkeypatch.setattr(company, "TRUST_FORWARDED_USER", True)
    req = fake_request({"X-Real-IP": "10.1.1.9"})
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


def test_concurrency_gate_releases_after_stream():
    gate = company.ConcurrencyGate(1)
    assert gate.try_acquire()
    assert not gate.try_acquire()

    async def stream():
        yield "a"
        raise RuntimeError("boom")

    async def consume():
        out = []
        with pytest.raises(RuntimeError):
            async for chunk in gate.guard(stream()):
                out.append(chunk)
        return out

    assert asyncio.run(consume()) == ["a"]
    assert gate.active == 0
    assert gate.try_acquire()


def test_concurrency_gate_unlimited():
    gate = company.ConcurrencyGate(0)
    assert all(gate.try_acquire() for _ in range(10))
