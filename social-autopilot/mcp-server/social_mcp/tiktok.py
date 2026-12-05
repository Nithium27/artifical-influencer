"""TikTok Content Posting API + Display API client.

Notes:
- Until your TikTok app passes TikTok's audit, every direct post is forced to
  SELF_ONLY (private). Drafts sent to the inbox work without audit.
- TikTok's guidelines require reading creator_info before each post and only
  using a privacy level the creator is offered; publish_video does this.
"""
from __future__ import annotations

import os
import time

from . import config
from .http import client, parse

API = "https://open.tiktokapis.com/v2"
# Only request scopes your TikTok app has. Add user.info.stats and video.list for analytics.
DEFAULT_SCOPES = "user.info.basic,video.publish,video.upload"


def scopes() -> str:
    return config.env("TIKTOK_SCOPES", DEFAULT_SCOPES)
MB = 1024 * 1024
VIDEO_FIELDS = "id,title,video_description,create_time,duration,cover_image_url,share_url,view_count,like_count,comment_count,share_count"


async def refresh() -> str:
    s = config.tiktok_settings()
    if not (s["client_key"] and s["client_secret"] and s["refresh_token"]):
        raise RuntimeError("TikTok is not configured. Set TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET, "
                           "then run `social-autopilot-auth tiktok`.")
    async with client() as c:
        r = await c.post(f"{API}/oauth/token/", data={
            "client_key": s["client_key"], "client_secret": s["client_secret"],
            "grant_type": "refresh_token", "refresh_token": s["refresh_token"]})
    body = parse("tiktok", r)
    config.save_tokens("tiktok", access_token=body["access_token"],
                       refresh_token=body.get("refresh_token"),
                       expires_at=time.time() + body.get("expires_in", 86400))
    return body["access_token"]


async def access_token() -> str:
    stored = config.get_tokens("tiktok")
    tok = config.tiktok_settings()["access_token"]
    if tok and stored.get("expires_at", float("inf")) > time.time() + 120:
        return tok
    return await refresh()


async def _call(method: str, path: str, **kw):
    headers = {"Authorization": f"Bearer {await access_token()}",
               "Content-Type": "application/json; charset=UTF-8"}
    async with client() as c:
        r = await c.request(method, f"{API}/{path.lstrip('/')}", headers=headers, **kw)
    return parse("tiktok", r).get("data", {})


# --- read ------------------------------------------------------------------

async def creator_info() -> dict:
    return await _call("POST", "post/publish/creator_info/query/")


async def user_info() -> dict:
    d = await _call("GET", "user/info/", params={"fields": "open_id,display_name,username,bio_description,"
                                                 "is_verified,follower_count,following_count,likes_count,video_count"})
    return d.get("user", d)


async def list_videos(max_count: int = 20, cursor: int | None = None) -> dict:
    body = {"max_count": min(max_count, 20)}
    if cursor:
        body["cursor"] = cursor
    d = await _call("POST", "video/list/", params={"fields": VIDEO_FIELDS}, json=body)
    return {"videos": d.get("videos", []), "cursor": d.get("cursor"), "has_more": d.get("has_more")}


async def publish_status(publish_id: str) -> dict:
    return await _call("POST", "post/publish/status/fetch/", json={"publish_id": publish_id})


# --- write -----------------------------------------------------------------

def chunk_plan(size: int) -> tuple[int, int]:
    """(chunk_size, total_chunk_count) following TikTok's rules:
    chunks 5-64 MB, the last may be up to 128 MB; files <=64 MB go in one chunk."""
    if size <= 64 * MB:
        return size, 1
    chunk = 10 * MB
    return chunk, size // chunk  # remainder is folded into the last chunk


async def _upload_file(upload_url: str, path: str) -> None:
    size = os.path.getsize(path)
    chunk, count = chunk_plan(size)
    async with client() as c:
        with open(path, "rb") as f:
            for i in range(count):
                start = i * chunk
                end = size - 1 if i == count - 1 else start + chunk - 1
                f.seek(start)
                data = f.read(end - start + 1)
                r = await c.put(upload_url, content=data, headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(data)),
                    "Content-Range": f"bytes {start}-{end}/{size}"})
                if r.status_code >= 400:
                    parse("tiktok", r)


def _source(video_path: str | None, video_url: str | None) -> dict:
    if video_url:
        # The URL's domain must be verified in the TikTok developer portal.
        return {"source": "PULL_FROM_URL", "video_url": video_url}
    size = os.path.getsize(video_path)
    chunk, count = chunk_plan(size)
    return {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}


async def publish_video(post_info: dict, video_path: str | None, video_url: str | None) -> dict:
    d = await _call("POST", "post/publish/video/init/",
                    json={"post_info": post_info, "source_info": _source(video_path, video_url)})
    if video_path:
        await _upload_file(d["upload_url"], video_path)
    return {"publish_id": d["publish_id"],
            "note": "Processing happens asynchronously; check tiktok_publish_status."}


async def upload_draft(video_path: str | None, video_url: str | None) -> dict:
    d = await _call("POST", "post/publish/inbox/video/init/",
                    json={"source_info": _source(video_path, video_url)})
    if video_path:
        await _upload_file(d["upload_url"], video_path)
    return {"publish_id": d["publish_id"],
            "note": "The creator gets an inbox notification to finish editing and post it in the TikTok app."}


async def publish_photos(post_info: dict, image_urls: list[str], cover_index: int, direct: bool) -> dict:
    d = await _call("POST", "post/publish/content/init/", json={
        "post_info": post_info,
        "source_info": {"source": "PULL_FROM_URL", "photo_images": image_urls,
                        "photo_cover_index": cover_index},
        "post_mode": "DIRECT_POST" if direct else "MEDIA_UPLOAD",
        "media_type": "PHOTO"})
    return {"publish_id": d["publish_id"]}
