"""公司版設定：供應商白名單、輸出 token 上限、依使用者限頻、同時生成數上限。

全部由環境變數控制；沒設時維持上游行為。
"""

import hmac
import json
import os
import time
from collections import defaultdict, deque
from typing import Callable, Deque, Dict, List, Optional, Tuple

from fastapi import Request
from starlette.responses import Response

ALL_PROVIDERS = ("openai", "groq", "ollama", "litellm", "dummy")


def _parse_providers(raw: Optional[str]) -> Tuple[str, ...]:
    if not raw:
        return ALL_PROVIDERS
    return tuple(p.strip() for p in raw.split(",") if p.strip())


def _parse_limits(raw: Optional[str]) -> List[Tuple[int, int]]:
    """'3/60,40/86400' -> [(3, 60), (40, 86400)]：每 60 秒 3 次、每天 40 次。"""
    limits = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        count, window = part.split("/")
        limits.append((int(count), int(window)))
    return limits


def _parse_labels(raw: Optional[str]) -> Dict[str, str]:
    if not raw:
        return {}
    labels = json.loads(raw)
    if not isinstance(labels, dict):
        raise ValueError("OPENUI_MODEL_LABELS must be a JSON object")
    return {str(k): str(v) for k, v in labels.items()}


ALLOWED_PROVIDERS = _parse_providers(os.getenv("OPENUI_ALLOWED_PROVIDERS"))
MODEL_LABELS = _parse_labels(os.getenv("OPENUI_MODEL_LABELS"))
MAX_OUTPUT_TOKENS = int(os.getenv("OPENUI_MAX_OUTPUT_TOKENS", "0"))
CONTEXT_TOKENS = int(os.getenv("OPENUI_CONTEXT_TOKENS", "4096"))
RATE_LIMITS = _parse_limits(os.getenv("OPENUI_RATE_LIMITS"))
MAX_CONCURRENT = int(os.getenv("OPENUI_MAX_CONCURRENT", "0"))
# gateway 每個請求都帶 X-Gateway-Secret；比對相符才信任它帶的身分與 IP header。
GATEWAY_SECRET = os.getenv("OPENUI_GATEWAY_SECRET", "")
# 發佈到 wez-html 站台代管：兩個都設才開放 /v1/publish。
WEZHTML_URL = os.getenv("OPENUI_WEZHTML_URL", "").rstrip("/")
WEZHTML_PUBLISH_SECRET = os.getenv("OPENUI_WEZHTML_PUBLISH_SECRET", "")
PUBLISH_RATE_LIMITS = _parse_limits(os.getenv("OPENUI_PUBLISH_RATE_LIMITS", "10/60"))
DISABLED_ROUTES = tuple(
    p.strip() for p in os.getenv("OPENUI_DISABLED_ROUTES", "").split(",") if p.strip()
)

# 預覽 iframe 沙箱沒有 allow-same-origin（origin 為 null），佔位圖示要允許跨來源載入。
PUBLIC_ASSET_HEADERS = {"Access-Control-Allow-Origin": "*"}


def provider_of(model: str) -> str:
    if model.startswith("gpt"):
        return "openai"
    if "/" in model:
        return model.split("/", 1)[0]
    return model


def provider_allowed(model: str, allowed: Optional[Tuple[str, ...]] = None) -> bool:
    return provider_of(model) in (allowed or ALLOWED_PROVIDERS)


def output_token_budget(
    input_tokens: int,
    context_tokens: Optional[int] = None,
    max_output: Optional[int] = None,
) -> int:
    """上游寫死 4096 - input - 20；公司版改用模型 context 長度並封頂。"""
    context = context_tokens if context_tokens is not None else CONTEXT_TOKENS
    cap = max_output if max_output is not None else MAX_OUTPUT_TOKENS
    budget = context - input_tokens - 20
    if cap > 0:
        budget = min(budget, cap)
    return budget


def route_disabled(path: str, disabled: Optional[Tuple[str, ...]] = None) -> bool:
    """路徑等於或位於 OPENUI_DISABLED_ROUTES 任一前綴之下就關閉。"""
    prefixes = DISABLED_ROUTES if disabled is None else disabled
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in prefixes)


def from_gateway(request: Request) -> bool:
    if not GATEWAY_SECRET:
        return False
    given = request.headers.get("x-gateway-secret", "")
    return hmac.compare_digest(given.encode(), GATEWAY_SECRET.encode())


def _gateway_header(request: Request, name: str) -> Optional[str]:
    if not from_gateway(request):
        return None
    value = request.headers.get(name, "").strip()
    return value or None


def forwarded_user(request: Request) -> Optional[str]:
    return _gateway_header(request, "x-forwarded-user")


def forwarded_email(request: Request) -> Optional[str]:
    return _gateway_header(request, "x-forwarded-email")


def client_key(request: Request) -> str:
    """限頻用的身分：gateway 帶的 X-Forwarded-User，沒有就用來源 IP。"""
    user = forwarded_user(request)
    if user:
        return f"user:{user}"
    ip = _gateway_header(request, "x-real-ip")
    if not ip and request.client:
        ip = request.client.host
    return f"ip:{ip or 'unknown'}"


class RateLimiter:
    """記憶體內的滑動視窗限頻；單一 process 部署夠用。"""

    def __init__(self, limits: List[Tuple[int, int]], clock=time.monotonic):
        self.limits = limits
        self.clock = clock
        self.hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> Optional[int]:
        """放行就記一次並回 None；超過就回需要等待的秒數。"""
        if not self.limits:
            return None
        now = self.clock()
        hits = self.hits[key]
        longest = max(window for _, window in self.limits)
        while hits and now - hits[0] >= longest:
            hits.popleft()
        for count, window in self.limits:
            recent = [t for t in hits if now - t < window]
            if len(recent) >= count:
                if not recent:
                    return window
                return max(1, int(window - (now - recent[0])) + 1)
        hits.append(now)
        return None


class ConcurrencyGate:
    """限制同時送到模型的生成數，保護共用 vLLM。"""

    def __init__(self, limit: int):
        self.limit = limit
        self.active = 0

    def try_acquire(self) -> bool:
        if self.limit <= 0:
            return True
        if self.active >= self.limit:
            return False
        self.active += 1
        return True

    def release(self) -> None:
        if self.limit > 0 and self.active > 0:
            self.active -= 1


class _ReleaseAfter(Response):
    """包住 ASGI response：不論送出成功、送到一半斷線或還沒開始就失敗，都只釋放一次。

    繼承 Response，FastAPI 才會原樣交給 ASGI 而不是當成資料序列化；
    不呼叫 super().__init__，其餘屬性都轉給被包住的 response。
    """

    def __init__(self, response: Response, release: Callable[[], None]):
        self._response = response
        self._release = release
        self._released = False

    def __getattr__(self, name: str):
        return getattr(self._response, name)

    async def __call__(self, scope, receive, send) -> None:
        try:
            await self._response(scope, receive, send)
        finally:
            body = getattr(self._response, "body_iterator", None)
            aclose = getattr(body, "aclose", None)
            try:
                if aclose is not None:
                    await aclose()
            finally:
                if not self._released:
                    self._released = True
                    self._release()


def release_after(response: Response, release: Callable[[], None]) -> Response:
    return _ReleaseAfter(response, release)


rate_limiter = RateLimiter(RATE_LIMITS)
publish_rate_limiter = RateLimiter(PUBLISH_RATE_LIMITS)
concurrency_gate = ConcurrencyGate(MAX_CONCURRENT)
