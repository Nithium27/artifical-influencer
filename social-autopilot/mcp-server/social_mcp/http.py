"""Small shared HTTP layer with uniform error reporting."""
from __future__ import annotations

import logging

import httpx

# httpx logs every request URL at INFO, and Instagram puts the access token in the URL.
logging.getLogger("httpx").setLevel(logging.WARNING)

TIMEOUT = httpx.Timeout(60.0, connect=15.0)


class APIError(Exception):
    def __init__(self, platform: str, status: int, body):
        self.platform, self.status, self.body = platform, status, body
        super().__init__(f"{platform} API error {status}: {body}")


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True)


def parse(platform: str, r: httpx.Response):
    try:
        body = r.json()
    except ValueError:
        body = r.text
    if r.status_code >= 400:
        raise APIError(platform, r.status_code, body)
    # TikTok returns 200 with {"error": {"code": "..."}} on some failures
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        code = body["error"].get("code")
        if code not in (None, "ok"):
            raise APIError(platform, r.status_code, body["error"])
    return body
