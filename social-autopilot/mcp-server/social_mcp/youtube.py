"""YouTube Data API v3 + YouTube Analytics API v2 client."""
from __future__ import annotations

import mimetypes
import os
import time

from . import config
from .http import APIError, client, parse

API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
CHUNK = 8 * 1024 * 1024  # multiple of 256 KiB, as resumable upload requires

_cache: dict = {}


async def access_token() -> str:
    if _cache.get("exp", 0) > time.time() + 60:
        return _cache["tok"]
    s = config.youtube_settings()
    if not (s["client_id"] and s["client_secret"] and s["refresh_token"]):
        raise RuntimeError(
            "YouTube is not configured. Set YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET, "
            "then run `social-autopilot-auth youtube`."
        )
    async with client() as c:
        r = await c.post(TOKEN_URL, data={
            "client_id": s["client_id"],
            "client_secret": s["client_secret"],
            "refresh_token": s["refresh_token"],
            "grant_type": "refresh_token",
        })
    body = parse("youtube", r)
    _cache.update(tok=body["access_token"], exp=time.time() + body.get("expires_in", 3600))
    return _cache["tok"]


async def _call(method: str, url: str, **kw):
    headers = kw.pop("headers", {})
    headers["Authorization"] = f"Bearer {await access_token()}"
    async with client() as c:
        r = await c.request(method, url, headers=headers, **kw)
    return parse("youtube", r)


# --- read ------------------------------------------------------------------

async def channel_info() -> dict:
    body = await _call("GET", f"{API}/channels", params={
        "part": "snippet,statistics,contentDetails", "mine": "true"})
    items = body.get("items", [])
    if not items:
        raise RuntimeError("No YouTube channel found for this account.")
    ch = items[0]
    return {
        "id": ch["id"],
        "title": ch["snippet"]["title"],
        "statistics": ch.get("statistics", {}),
        "uploads_playlist": ch["contentDetails"]["relatedPlaylists"]["uploads"],
    }


async def list_videos(max_results: int = 25, page_token: str | None = None) -> dict:
    ch = await channel_info()
    params = {"part": "contentDetails", "playlistId": ch["uploads_playlist"],
              "maxResults": min(max_results, 50)}
    if page_token:
        params["pageToken"] = page_token
    pl = await _call("GET", f"{API}/playlistItems", params=params)
    ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
    if not ids:
        return {"videos": [], "next_page_token": None}
    v = await _call("GET", f"{API}/videos", params={
        "part": "snippet,statistics,status,contentDetails", "id": ",".join(ids)})
    videos = [{
        "id": x["id"],
        "title": x["snippet"]["title"],
        "published_at": x["snippet"].get("publishedAt"),
        "duration": x["contentDetails"].get("duration"),
        "privacy": x["status"].get("privacyStatus"),
        "publish_at": x["status"].get("publishAt"),
        "stats": x.get("statistics", {}),
        "url": f"https://youtu.be/{x['id']}",
    } for x in v.get("items", [])]
    return {"videos": videos, "next_page_token": pl.get("nextPageToken")}


async def list_comments(video_id: str, max_results: int = 50) -> list[dict]:
    body = await _call("GET", f"{API}/commentThreads", params={
        "part": "snippet", "videoId": video_id, "maxResults": min(max_results, 100),
        "order": "time", "textFormat": "plainText"})
    out = []
    for t in body.get("items", []):
        top = t["snippet"]["topLevelComment"]
        out.append({
            "comment_id": top["id"],
            "author": top["snippet"].get("authorDisplayName"),
            "text": top["snippet"].get("textDisplay"),
            "likes": top["snippet"].get("likeCount"),
            "published_at": top["snippet"].get("publishedAt"),
            "reply_count": t["snippet"].get("totalReplyCount"),
        })
    return out


async def analytics(start_date: str, end_date: str, metrics: str, dimensions: str | None,
                    filters: str | None, sort: str | None, max_results: int | None) -> dict:
    params = {"ids": "channel==MINE", "startDate": start_date, "endDate": end_date, "metrics": metrics}
    for k, v in (("dimensions", dimensions), ("filters", filters), ("sort", sort), ("maxResults", max_results)):
        if v:
            params[k] = v
    body = await _call("GET", ANALYTICS, params=params)
    cols = [h["name"] for h in body.get("columnHeaders", [])]
    return {"columns": cols, "rows": [dict(zip(cols, r)) for r in body.get("rows", [])]}


# --- write -----------------------------------------------------------------

def video_resource(title, description, tags, category_id, privacy, publish_at,
                   made_for_kids, synthetic_media) -> dict:
    status = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": made_for_kids,
        "containsSyntheticMedia": synthetic_media,
    }
    if publish_at:
        status["publishAt"] = publish_at  # YouTube publishes it at this time
    return {
        "snippet": {"title": title[:100], "description": description[:5000],
                    "tags": tags or [], "categoryId": category_id},
        "status": status,
    }


async def upload_video(path: str, resource: dict) -> dict:
    size = os.path.getsize(path)
    mime = mimetypes.guess_type(path)[0] or "video/*"
    tok = await access_token()
    async with client() as c:
        r = await c.post(
            f"{UPLOAD}/videos",
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={"Authorization": f"Bearer {tok}",
                     "X-Upload-Content-Type": mime,
                     "X-Upload-Content-Length": str(size)},
            json=resource,
        )
        if r.status_code >= 400:
            parse("youtube", r)
        session = r.headers["Location"]
        offset = 0
        with open(path, "rb") as f:
            while offset < size:
                chunk = f.read(CHUNK)
                end = offset + len(chunk) - 1
                r = await c.put(session, content=chunk, headers={
                    "Authorization": f"Bearer {tok}",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {offset}-{end}/{size}",
                })
                if r.status_code == 308:  # resume incomplete
                    rng = r.headers.get("Range")
                    offset = int(rng.split("-")[1]) + 1 if rng else 0
                    f.seek(offset)
                    continue
                body = parse("youtube", r)
                return {"video_id": body["id"], "url": f"https://youtu.be/{body['id']}",
                        "status": body.get("status", {})}
    raise APIError("youtube", 0, "upload ended without a final response")


async def set_thumbnail(video_id: str, image_path: str) -> dict:
    mime = mimetypes.guess_type(image_path)[0] or "image/jpeg"
    with open(image_path, "rb") as f:
        data = f.read()
    return await _call("POST", f"{UPLOAD}/thumbnails/set", params={"videoId": video_id},
                       content=data, headers={"Content-Type": mime})


async def update_video(video_id: str, changes: dict) -> dict:
    cur = await _call("GET", f"{API}/videos", params={"part": "snippet,status", "id": video_id})
    if not cur.get("items"):
        raise RuntimeError(f"Video {video_id} not found")
    v = cur["items"][0]
    snippet, status = v["snippet"], v["status"]
    for k in ("title", "description", "tags", "categoryId"):
        if changes.get(k) is not None:
            snippet[k] = changes[k]
    if changes.get("privacyStatus"):
        status["privacyStatus"] = changes["privacyStatus"]
    if changes.get("publishAt"):
        status["privacyStatus"], status["publishAt"] = "private", changes["publishAt"]
    body = {"id": video_id,
            "snippet": {k: snippet[k] for k in ("title", "description", "tags", "categoryId") if k in snippet},
            "status": {k: status[k] for k in ("privacyStatus", "publishAt", "selfDeclaredMadeForKids",
                                              "containsSyntheticMedia", "embeddable", "license",
                                              "publicStatsViewable") if k in status}}
    return await _call("PUT", f"{API}/videos", params={"part": "snippet,status"}, json=body)


async def reply_comment(parent_id: str, text: str) -> dict:
    body = await _call("POST", f"{API}/comments", params={"part": "snippet"},
                       json={"snippet": {"parentId": parent_id, "textOriginal": text}})
    return {"comment_id": body["id"]}
