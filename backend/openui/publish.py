"""把生成的頁面發佈到 wez-html 站台代管。

身分只取 gateway 帶來的 X-Forwarded-User（company.forwarded_user），
再以 X-Publish-Secret 代送到 wez-html 的 /api/publish；擁有者檢查由 wez-html 執行。
"""

import base64
import re
from typing import Any, Dict, Optional
from urllib.parse import unquote

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import company
from .logs import logger
from .placeholder import placeholder_svg

router = APIRouter()

SITE_RE = re.compile(r"^[a-z0-9-]{1,40}$")
IDENTITY_RE = re.compile(r"^[a-zA-Z0-9_-]{1,20}$")
# wez-html archive.MaxFileSize
MAX_HTML_BYTES = 50 * 1024 * 1024
MAX_PROJECT_NAME = 100
UPSTREAM_TIMEOUT = 30.0

_PLACEHOLDER_REF = re.compile(
    r"""(?:https?://[^\s"'()<>]+?)?/openui/([A-Za-z0-9_.-]+)\.svg(?:\?text=([^\s"'()<>&]*))?"""
)


class PublishRequest(BaseModel):
    site: str
    project_name: str = ""
    html: str


def inline_placeholders(html: str) -> str:
    """把指向 /openui/<name>.svg 的佔位圖示換成 data: URI，發佈後不依賴 openui。"""

    def to_data_uri(match: "re.Match[str]") -> str:
        text = unquote(match.group(2)) if match.group(2) else None
        svg = placeholder_svg(match.group(1), text)
        encoded = base64.b64encode(svg.encode()).decode()
        return f"data:image/svg+xml;base64,{encoded}"

    return _PLACEHOLDER_REF.sub(to_data_uri, html)


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=company.WEZHTML_URL, timeout=UPSTREAM_TIMEOUT)


def _error(status: int, code: str, message: str, **extra: Any) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message}, **extra},
    )


def _require_enabled() -> None:
    if not (company.WEZHTML_URL and company.WEZHTML_PUBLISH_SECRET):
        raise HTTPException(status_code=503, detail="發佈功能未設定")


def _require_identity(request: Request) -> str:
    user = company.forwarded_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="請先登入公司帳號")
    if not IDENTITY_RE.match(user):
        raise HTTPException(
            status_code=400, detail=f"帳號 {user} 不符合站台代管的帳號格式"
        )
    return user


def _require_site(site: str) -> str:
    site = site.strip()
    if not SITE_RE.match(site):
        raise HTTPException(
            status_code=400,
            detail="站名只能用小寫英文、數字、連字號，最多 40 字",
        )
    return site


async def _upstream(
    method: str,
    path: str,
    params: Optional[Dict[str, str]] = None,
    json: Optional[Dict[str, str]] = None,
) -> httpx.Response:
    headers = {"X-Publish-Secret": company.WEZHTML_PUBLISH_SECRET}
    try:
        async with make_client() as client:
            return await client.request(
                method, path, params=params, json=json, headers=headers
            )
    except httpx.HTTPError as exc:
        logger.error("wez-html %s %s failed: %s", method, path, exc)
        raise HTTPException(status_code=502, detail="站台代管暫時連不上") from exc


def _upstream_json(resp: httpx.Response) -> Dict[str, Any]:
    try:
        body = resp.json()
    except ValueError:
        body = None
    return body if isinstance(body, dict) else {}


def _unexpected(resp: httpx.Response, body: Dict[str, Any]) -> JSONResponse:
    logger.error("wez-html returned %s: %s", resp.status_code, body.get("error"))
    return _error(502, "upstream", "站台代管回應異常，請稍後再試")


@router.get("/v1/publish/check", tags=["openui/publish"])
async def publish_check(request: Request, site: str) -> JSONResponse:
    """站名是否可用：free（沒人用）、mine（自己的，會更新）、taken（別人的）。"""
    _require_enabled()
    identity = _require_identity(request)
    site = _require_site(site)
    resp = await _upstream(
        "GET", "/api/publish/check", params={"site": site, "identity": identity}
    )
    body = _upstream_json(resp)
    if resp.status_code != 200:
        return _unexpected(resp, body)
    return JSONResponse(body)


@router.post("/v1/publish", tags=["openui/publish"])
async def publish(request: Request, payload: PublishRequest) -> JSONResponse:
    _require_enabled()
    identity = _require_identity(request)
    site = _require_site(payload.site)
    project_name = payload.project_name.strip()
    if len(project_name) > MAX_PROJECT_NAME:
        raise HTTPException(
            status_code=400, detail=f"專案名稱最多 {MAX_PROJECT_NAME} 字"
        )
    if not payload.html.strip():
        raise HTTPException(status_code=400, detail="沒有可發佈的內容")
    retry_after = company.publish_rate_limiter.check(f"user:{identity}")
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail=f"發佈太頻繁了，請 {retry_after} 秒後再試。",
            headers={"Retry-After": str(retry_after)},
        )
    html = inline_placeholders(payload.html)
    if len(html.encode()) > MAX_HTML_BYTES:
        raise HTTPException(status_code=413, detail="頁面太大，無法發佈")

    resp = await _upstream(
        "POST",
        "/api/publish",
        json={
            "site": site,
            "identity": identity,
            "project_name": project_name,
            "html": html,
        },
    )
    body = _upstream_json(resp)
    if resp.status_code == 200:
        logger.info(
            "published site=%s uploader=%s updated=%s",
            site,
            identity,
            body.get("updated"),
        )
        return JSONResponse(body)
    if resp.status_code == 403:
        owner = str(body.get("owner", ""))
        return _error(
            403,
            "taken",
            f"站名 {site} 已被 {owner} 使用，請換一個",
            site=site,
            owner=owner,
        )
    if resp.status_code in (400, 413):
        return _error(resp.status_code, "invalid", str(body.get("error", "")))
    return _unexpected(resp, body)
