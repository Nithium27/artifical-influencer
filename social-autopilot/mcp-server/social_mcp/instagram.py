"""Instagram Graph API (content publishing, insights, comments).

Defaults to the "Instagram API with Instagram Login" (graph.instagram.com),
which needs a Business or Creator account but no Facebook Page.
Set INSTAGRAM_GRAPH_HOST=graph.facebook.com for the Facebook Login variant.

Instagram fetches media itself, so images/videos must be at a public HTTPS URL.
"""
from __future__ import annotations

import asyncio
import time

from . import config
from .http import client, parse

MEDIA_FIELDS = "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count,thumbnail_url,media_url"


def _settings() -> dict:
    s = config.instagram_settings()
    if not (s["access_token"] and s["user_id"]):
        raise RuntimeError(
            "Instagram is not configured. Run `social-autopilot-auth instagram` or set "
            "INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_USER_ID."
        )
    return s


async def _maybe_refresh(s: dict) -> None:
    """Long-lived Instagram Login tokens last 60 days; refresh when <10 days remain."""
    if s["host"] != "graph.instagram.com":
        return
    exp = config.get_tokens("instagram").get("expires_at")
    if not exp or exp - time.time() > 10 * 86400:
        return
    async with client() as c:
        r = await c.get("https://graph.instagram.com/refresh_access_token",
                        params={"grant_type": "ig_refresh_token", "access_token": s["access_token"]})
    body = parse("instagram", r)
    config.save_tokens("instagram", access_token=body["access_token"],
                       expires_at=time.time() + body.get("expires_in", 5184000))
    s["access_token"] = body["access_token"]


async def _call(method: str, path: str, **kw):
    s = _settings()
    await _maybe_refresh(s)
    params = kw.pop("params", {})
    params["access_token"] = s["access_token"]
    async with client() as c:
        r = await c.request(method, f"{s['base']}/{path.lstrip('/')}", params=params, **kw)
    return parse("instagram", r)


def _uid() -> str:
    return _settings()["user_id"]


# --- read ------------------------------------------------------------------

async def account_info() -> dict:
    return await _call("GET", _uid(), params={
        "fields": "id,username,name,biography,followers_count,follows_count,media_count,profile_picture_url"})


async def list_media(limit: int = 25, after: str | None = None) -> dict:
    params = {"fields": MEDIA_FIELDS, "limit": min(limit, 100)}
    if after:
        params["after"] = after
    body = await _call("GET", f"{_uid()}/media", params=params)
    return {"media": body.get("data", []),
            "next_cursor": body.get("paging", {}).get("cursors", {}).get("after")}


async def media_insights(media_id: str, metrics: str) -> dict:
    body = await _call("GET", f"{media_id}/insights", params={"metric": metrics})
    return {m["name"]: (m.get("values") or [{}])[0].get("value", m.get("total_value", {}).get("value"))
            for m in body.get("data", [])}


async def account_insights(metrics: str, period: str, since: str | None, until: str | None,
                           metric_type: str | None) -> dict:
    params = {"metric": metrics, "period": period}
    for k, v in (("since", since), ("until", until), ("metric_type", metric_type)):
        if v:
            params[k] = v
    return await _call("GET", f"{_uid()}/insights", params=params)


async def publishing_limit() -> dict:
    return await _call("GET", f"{_uid()}/content_publishing_limit", params={"fields": "quota_usage,config"})


async def list_comments(media_id: str, limit: int = 50) -> list[dict]:
    body = await _call("GET", f"{media_id}/comments", params={
        "fields": "id,text,username,timestamp,like_count,replies{id,text,username,timestamp}",
        "limit": min(limit, 100)})
    return body.get("data", [])


# --- write -----------------------------------------------------------------

async def create_container(params: dict) -> str:
    body = await _call("POST", f"{_uid()}/media", data=params)
    return body["id"]


async def wait_ready(container_id: str, timeout: int = 300) -> str:
    deadline = time.time() + timeout
    while True:
        body = await _call("GET", container_id, params={"fields": "status_code,status"})
        code = body.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            return code
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the media: {body}")
        if time.time() > deadline:
            raise TimeoutError(f"Container {container_id} still {code} after {timeout}s; "
                               "call instagram_publish_container later.")
        await asyncio.sleep(5)


async def publish_container(container_id: str) -> dict:
    body = await _call("POST", f"{_uid()}/media_publish", data={"creation_id": container_id})
    media_id = body["id"]
    try:
        info = await _call("GET", media_id, params={"fields": "permalink"})
        return {"media_id": media_id, "permalink": info.get("permalink")}
    except Exception:
        return {"media_id": media_id}


async def publish(params: dict, wait_timeout: int = 300) -> dict:
    cid = await create_container(params)
    await wait_ready(cid, wait_timeout)
    return await publish_container(cid)


async def publish_carousel(items: list[dict], caption: str, wait_timeout: int = 300) -> dict:
    children = []
    for it in items:
        p = {"is_carousel_item": "true"}
        if it.get("video_url"):
            p.update(media_type="VIDEO", video_url=it["video_url"])
        else:
            p["image_url"] = it["image_url"]
        children.append(await create_container(p))
    for cid in children:
        await wait_ready(cid, wait_timeout)
    return await publish({"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption},
                         wait_timeout)


async def reply_comment(comment_id: str, message: str) -> dict:
    return await _call("POST", f"{comment_id}/replies", data={"message": message})


async def hide_comment(comment_id: str, hide: bool) -> dict:
    return await _call("POST", comment_id, data={"hide": "true" if hide else "false"})
