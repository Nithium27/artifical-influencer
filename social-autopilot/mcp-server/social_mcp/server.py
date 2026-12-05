"""Social Autopilot MCP server: YouTube, Instagram and TikTok tools for any MCP client.

Run:  social-autopilot-mcp                      (stdio, for Claude Code / Desktop / Cursor)
      social-autopilot-mcp --http --port 8000   (streamable HTTP, for remote connectors)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Literal

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from . import config, guard, instagram, tiktok, youtube
from .http import APIError

mcp = _Server(
    "social-autopilot",
    instructions=(
        "Tools to run YouTube, Instagram and TikTok channels through their official APIs. "
        "Write tools (publish, reply, update) return a preview with needs_confirmation=true unless "
        "confirm=true is passed: show the preview to the user and get approval before confirming. "
        "Mark AI-generated media as such (synthetic_media / is_aigc). Never post spam, mass identical "
        "replies or misleading content. Call social_status first to see which platforms are connected."
    ),
)


async def _write(platform: str, action: str, payload: dict, confirm: bool, fn):
    stop = guard.gate(platform, action, payload, confirm)
    if stop:
        return stop
    try:
        result = await fn()
    except (APIError, RuntimeError, TimeoutError, OSError) as e:
        result = {"error": str(e)}
    guard.audit(platform, action, payload, result)
    return result


async def _read(fn):
    try:
        return await fn()
    except (APIError, RuntimeError, OSError) as e:
        return {"error": str(e)}


def _check_file(path: str | None) -> None:
    if path and not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")


# ============================== general =====================================

@mcp.tool()
async def social_status() -> dict:
    """Show which platforms are configured and the active safety settings."""
    yt, ig, tt = config.youtube_settings(), config.instagram_settings(), config.tiktok_settings()
    return {
        "youtube": bool(yt["client_id"] and yt["refresh_token"]),
        "instagram": bool(ig["access_token"] and ig["user_id"]),
        "tiktok": bool(tt["client_key"] and (tt["access_token"] or tt["refresh_token"])),
        "safety": config.safety_settings(),
        "posts_last_24h": {p: guard.posts_last_24h(p) for p in ("youtube", "instagram", "tiktok")},
        "data_dir": str(config.HOME),
    }


@mcp.tool()
async def audit_log(limit: int = 20) -> list[dict]:
    """Return the most recent write actions this toolkit performed (newest last)."""
    if not config.AUDIT_FILE.exists():
        return []
    lines = config.AUDIT_FILE.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(l) for l in lines]


# ============================== YouTube =====================================

@mcp.tool()
async def youtube_channel_info() -> dict:
    """Channel id, title and statistics (subscribers, views, video count)."""
    return await _read(youtube.channel_info)


@mcp.tool()
async def youtube_list_videos(max_results: int = 25, page_token: str | None = None) -> dict:
    """List the channel's uploads, newest first, with stats and privacy status."""
    return await _read(lambda: youtube.list_videos(max_results, page_token))


@mcp.tool()
async def youtube_upload_video(
    file_path: str,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    category_id: str = "22",
    privacy: Literal["private", "unlisted", "public"] = "private",
    publish_at: str | None = None,
    made_for_kids: bool = False,
    synthetic_media: bool = False,
    thumbnail_path: str | None = None,
    confirm: bool = False,
) -> dict:
    """Upload a video (regular or Short) from a local file.

    Shorts: vertical video up to 3 minutes; adding #Shorts to the title or description helps.
    publish_at: ISO 8601 UTC time (e.g. 2026-12-24T17:00:00Z) to schedule; the video stays private until then.
    synthetic_media: set true if the video contains realistic AI-generated or altered content (YouTube requires disclosure).
    category_id: 22 People & Blogs, 24 Entertainment, 27 Education, 28 Science & Tech, 20 Gaming, 10 Music, 26 Howto & Style.
    """
    _check_file(file_path)
    _check_file(thumbnail_path)
    res = youtube.video_resource(title, description, tags, category_id, privacy, publish_at,
                                 made_for_kids, synthetic_media)
    payload = {"file": file_path, "size_mb": round(os.path.getsize(file_path) / 2**20, 1),
               **res, "thumbnail": thumbnail_path}

    async def go():
        out = await youtube.upload_video(file_path, res)
        if thumbnail_path:
            try:
                await youtube.set_thumbnail(out["video_id"], thumbnail_path)
                out["thumbnail"] = "set"
            except APIError as e:
                out["thumbnail_error"] = str(e)  # custom thumbnails need a verified channel
        return out

    return await _write("youtube", "publish_video", payload, confirm, go)


@mcp.tool()
async def youtube_update_video(
    video_id: str,
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
    category_id: str | None = None,
    privacy: Literal["private", "unlisted", "public"] | None = None,
    publish_at: str | None = None,
    confirm: bool = False,
) -> dict:
    """Change an existing video's title, description, tags, category, privacy or scheduled time."""
    changes = {"title": title, "description": description, "tags": tags, "categoryId": category_id,
               "privacyStatus": privacy, "publishAt": publish_at}
    changes = {k: v for k, v in changes.items() if v is not None}
    return await _write("youtube", "update_video", {"video_id": video_id, **changes}, confirm,
                        lambda: youtube.update_video(video_id, changes))


@mcp.tool()
async def youtube_set_thumbnail(video_id: str, image_path: str, confirm: bool = False) -> dict:
    """Set a custom thumbnail (JPG/PNG, 1280x720 recommended, under 2 MB). Needs a verified channel."""
    _check_file(image_path)
    return await _write("youtube", "set_thumbnail", {"video_id": video_id, "image": image_path}, confirm,
                        lambda: youtube.set_thumbnail(video_id, image_path))


@mcp.tool()
async def youtube_list_comments(video_id: str, max_results: int = 50) -> list[dict] | dict:
    """Newest top-level comments on a video."""
    return await _read(lambda: youtube.list_comments(video_id, max_results))


@mcp.tool()
async def youtube_reply_comment(comment_id: str, text: str, confirm: bool = False) -> dict:
    """Reply to a top-level comment."""
    return await _write("youtube", "reply_comment", {"comment_id": comment_id, "text": text}, confirm,
                        lambda: youtube.reply_comment(comment_id, text))


@mcp.tool()
async def youtube_analytics(
    start_date: str,
    end_date: str,
    metrics: str = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost",
    dimensions: str | None = "day",
    filters: str | None = None,
    sort: str | None = None,
    max_results: int | None = None,
) -> dict:
    """YouTube Analytics report for the channel. Dates are YYYY-MM-DD.

    Useful combos: dimensions="video", sort="-views", max_results=10 (top videos);
    dimensions="insightTrafficSourceType" (where views come from);
    filters="video==VIDEO_ID" (one video); dimensions="ageGroup,gender" with metrics="viewerPercentage".
    """
    return await _read(lambda: youtube.analytics(start_date, end_date, metrics, dimensions, filters,
                                                 sort, max_results))


# ============================== Instagram ===================================

@mcp.tool()
async def instagram_account_info() -> dict:
    """Username, follower count, media count and bio of the connected account."""
    return await _read(instagram.account_info)


@mcp.tool()
async def instagram_list_media(limit: int = 25, after: str | None = None) -> dict:
    """Recent posts/reels with likes, comments and permalink."""
    return await _read(lambda: instagram.list_media(limit, after))


@mcp.tool()
async def instagram_publishing_limit() -> dict:
    """How many API posts were used in the last 24h (Instagram allows 100 per 24h)."""
    return await _read(instagram.publishing_limit)


@mcp.tool()
async def instagram_publish_image(image_url: str, caption: str = "", confirm: bool = False) -> dict:
    """Publish a single image post. image_url must be a public HTTPS JPEG."""
    payload = {"image_url": image_url, "caption": caption}
    return await _write("instagram", "publish_image", payload, confirm, lambda: instagram.publish(payload))


@mcp.tool()
async def instagram_publish_reel(
    video_url: str,
    caption: str = "",
    cover_url: str | None = None,
    thumb_offset_ms: int | None = None,
    share_to_feed: bool = True,
    confirm: bool = False,
) -> dict:
    """Publish a Reel. video_url must be a public HTTPS MP4 (H.264/AAC, 9:16, 3s-15min)."""
    payload = {"media_type": "REELS", "video_url": video_url, "caption": caption,
               "share_to_feed": str(share_to_feed).lower()}
    if cover_url:
        payload["cover_url"] = cover_url
    if thumb_offset_ms is not None:
        payload["thumb_offset"] = thumb_offset_ms
    return await _write("instagram", "publish_reel", payload, confirm, lambda: instagram.publish(payload, 600))


@mcp.tool()
async def instagram_publish_carousel(items: list[dict], caption: str = "", confirm: bool = False) -> dict:
    """Publish a carousel of 2-10 items. Each item is {"image_url": ...} or {"video_url": ...} (public HTTPS)."""
    if not 2 <= len(items) <= 10:
        return {"error": "A carousel needs 2 to 10 items."}
    payload = {"items": items, "caption": caption}
    return await _write("instagram", "publish_carousel", payload, confirm,
                        lambda: instagram.publish_carousel(items, caption, 600))


@mcp.tool()
async def instagram_publish_story(image_url: str | None = None, video_url: str | None = None,
                                  confirm: bool = False) -> dict:
    """Publish a Story from one public image or video URL."""
    if bool(image_url) == bool(video_url):
        return {"error": "Give exactly one of image_url or video_url."}
    payload = {"media_type": "STORIES", **({"image_url": image_url} if image_url else {"video_url": video_url})}
    return await _write("instagram", "publish_story", payload, confirm, lambda: instagram.publish(payload, 600))


@mcp.tool()
async def instagram_media_insights(
    media_id: str, metrics: str = "reach,views,likes,comments,shares,saved,total_interactions"
) -> dict:
    """Insights for one post or reel. Reels also support ig_reels_avg_watch_time,ig_reels_video_view_total_time."""
    return await _read(lambda: instagram.media_insights(media_id, metrics))


@mcp.tool()
async def instagram_account_insights(
    metrics: str = "reach,views,accounts_engaged,total_interactions,follows_and_unfollows",
    period: str = "day",
    since: str | None = None,
    until: str | None = None,
    metric_type: str | None = "total_value",
) -> dict:
    """Account-level insights. since/until are unix timestamps or YYYY-MM-DD (max 30 days apart)."""
    return await _read(lambda: instagram.account_insights(metrics, period, since, until, metric_type))


@mcp.tool()
async def instagram_list_comments(media_id: str, limit: int = 50) -> list[dict] | dict:
    """Comments (with replies) on a post or reel."""
    return await _read(lambda: instagram.list_comments(media_id, limit))


@mcp.tool()
async def instagram_reply_comment(comment_id: str, message: str, confirm: bool = False) -> dict:
    """Reply to a comment on one of your posts."""
    return await _write("instagram", "reply_comment", {"comment_id": comment_id, "message": message}, confirm,
                        lambda: instagram.reply_comment(comment_id, message))


@mcp.tool()
async def instagram_hide_comment(comment_id: str, hide: bool = True, confirm: bool = False) -> dict:
    """Hide (or unhide) a comment, e.g. spam or abuse."""
    return await _write("instagram", "hide_comment", {"comment_id": comment_id, "hide": hide}, confirm,
                        lambda: instagram.hide_comment(comment_id, hide))


# ============================== TikTok ======================================

@mcp.tool()
async def tiktok_creator_info() -> dict:
    """Creator's allowed privacy levels, max video duration and whether comments/duet/stitch are disabled.
    Call before posting: the post must use one of the privacy levels returned here."""
    return await _read(tiktok.creator_info)


@mcp.tool()
async def tiktok_user_stats() -> dict:
    """Profile and follower/like/video counts."""
    return await _read(tiktok.user_info)


@mcp.tool()
async def tiktok_list_videos(max_count: int = 20, cursor: int | None = None) -> dict:
    """Recent public videos with view, like, comment and share counts."""
    return await _read(lambda: tiktok.list_videos(max_count, cursor))


@mcp.tool()
async def tiktok_publish_video(
    title: str,
    privacy_level: Literal["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY"],
    file_path: str | None = None,
    video_url: str | None = None,
    disable_comment: bool = False,
    disable_duet: bool = False,
    disable_stitch: bool = False,
    cover_timestamp_ms: int = 1000,
    is_aigc: bool = False,
    brand_content: bool = False,
    brand_organic: bool = False,
    confirm: bool = False,
) -> dict:
    """Post a video straight to the TikTok profile (Direct Post).

    title: the caption, up to 2200 characters, hashtags included.
    Give file_path (local MP4) or video_url (on a domain verified in the TikTok developer portal).
    is_aigc: label as AI-generated. brand_content: paid partnership; brand_organic: promoting your own business.
    Unaudited TikTok apps can only post SELF_ONLY.
    """
    if bool(file_path) == bool(video_url):
        return {"error": "Give exactly one of file_path or video_url."}
    _check_file(file_path)
    post_info = {"title": title, "privacy_level": privacy_level, "disable_comment": disable_comment,
                 "disable_duet": disable_duet, "disable_stitch": disable_stitch,
                 "video_cover_timestamp_ms": cover_timestamp_ms, "is_aigc": is_aigc,
                 "brand_content_toggle": brand_content, "brand_organic_toggle": brand_organic}
    if brand_content and privacy_level == "SELF_ONLY":
        return {"error": "Branded content cannot be private (SELF_ONLY)."}
    payload = {"post_info": post_info, "file": file_path, "video_url": video_url}

    async def go():
        info = await tiktok.creator_info()
        allowed = info.get("privacy_level_options", [])
        if allowed and privacy_level not in allowed:
            return {"error": f"privacy_level {privacy_level} not allowed for this creator; options: {allowed}"}
        return await tiktok.publish_video(post_info, file_path, video_url)

    return await _write("tiktok", "publish_video", payload, confirm, go)


@mcp.tool()
async def tiktok_upload_draft(file_path: str | None = None, video_url: str | None = None,
                              confirm: bool = False) -> dict:
    """Send a video to the creator's TikTok inbox as a draft; they add sounds/caption and post from the app.
    Works without app audit, so it is the safest way to start."""
    if bool(file_path) == bool(video_url):
        return {"error": "Give exactly one of file_path or video_url."}
    _check_file(file_path)
    return await _write("tiktok", "upload_draft", {"file": file_path, "video_url": video_url}, confirm,
                        lambda: tiktok.upload_draft(file_path, video_url))


@mcp.tool()
async def tiktok_publish_photos(
    image_urls: list[str],
    title: str,
    description: str = "",
    privacy_level: str = "PUBLIC_TO_EVERYONE",
    cover_index: int = 0,
    direct_post: bool = True,
    disable_comment: bool = False,
    auto_add_music: bool = True,
    is_aigc: bool = False,
    confirm: bool = False,
) -> dict:
    """Post a photo carousel (1-35 JPEG/WEBP images from a verified domain). direct_post=false sends it to the inbox."""
    post_info = {"title": title[:90], "description": description[:4000], "disable_comment": disable_comment,
                 "auto_add_music": auto_add_music, "is_aigc": is_aigc}
    if direct_post:
        post_info["privacy_level"] = privacy_level
    payload = {"post_info": post_info, "images": image_urls, "direct_post": direct_post}
    action = "publish_photos" if direct_post else "upload_photo_draft"
    return await _write("tiktok", action, payload, confirm,
                        lambda: tiktok.publish_photos(post_info, image_urls, cover_index, direct_post))


@mcp.tool()
async def tiktok_publish_status(publish_id: str) -> dict:
    """Processing status of a TikTok post (PROCESSING_UPLOAD, PUBLISH_COMPLETE, FAILED...)."""
    return await _read(lambda: tiktok.publish_status(publish_id))


# ============================== cross-posting ===============================

@mcp.tool()
async def crosspost_short_video(
    caption: str,
    file_path: str | None = None,
    public_video_url: str | None = None,
    youtube_title: str | None = None,
    platforms: list[Literal["youtube", "instagram", "tiktok"]] = ["youtube", "instagram", "tiktok"],
    tiktok_privacy: str = "PUBLIC_TO_EVERYONE",
    youtube_privacy: Literal["private", "unlisted", "public"] = "public",
    synthetic_media: bool = False,
    confirm: bool = False,
) -> dict:
    """Publish one vertical short video to YouTube Shorts, Instagram Reels and TikTok in one call.

    YouTube and TikTok upload from file_path. Instagram needs public_video_url (it fetches the file itself);
    without it Instagram is skipped. Tailor captions per platform when you can: call the single-platform tools instead.
    """
    _check_file(file_path)
    plan = {}
    if "youtube" in platforms:
        plan["youtube"] = {"title": (youtube_title or caption.split("\n")[0])[:90] + " #Shorts",
                           "privacy": youtube_privacy, "needs": "file_path"}
    if "instagram" in platforms:
        plan["instagram"] = {"caption": caption, "needs": "public_video_url"}
    if "tiktok" in platforms:
        plan["tiktok"] = {"privacy_level": tiktok_privacy, "needs": "file_path or public_video_url"}
    if not confirm or config.safety_settings()["dry_run"]:
        stop = guard.gate("crosspost", "crosspost", {"plan": plan, "caption": caption,
                                                     "synthetic_media": synthetic_media}, confirm)
        if stop:
            return stop

    async def one(p):
        if p == "youtube":
            if not file_path:
                return {"skipped": "YouTube needs file_path"}
            return await youtube_upload_video(file_path, plan["youtube"]["title"], caption, None, "22",
                                              youtube_privacy, None, False, synthetic_media, None, True)
        if p == "instagram":
            if not public_video_url:
                return {"skipped": "Instagram needs public_video_url"}
            return await instagram_publish_reel(public_video_url, caption, confirm=True)
        return await tiktok_publish_video(caption, tiktok_privacy,
                                          file_path if file_path else None,
                                          None if file_path else public_video_url,
                                          is_aigc=synthetic_media, confirm=True)

    results = await asyncio.gather(*(one(p) for p in plan), return_exceptions=True)
    return {p: (r if not isinstance(r, Exception) else {"error": str(r)}) for p, r in zip(plan, results)}


# ============================== scheduling queue ============================

SCHEDULABLE = {
    "youtube_upload_video", "instagram_publish_image", "instagram_publish_reel",
    "instagram_publish_carousel", "instagram_publish_story", "tiktok_publish_video",
    "tiktok_upload_draft", "tiktok_publish_photos", "crosspost_short_video",
}


def _queue() -> list[dict]:
    return json.loads(config.QUEUE_FILE.read_text(encoding="utf-8")) if config.QUEUE_FILE.exists() else []


def _save_queue(q: list[dict]) -> None:
    config.HOME.mkdir(parents=True, exist_ok=True)
    config.QUEUE_FILE.write_text(json.dumps(q, indent=2), encoding="utf-8")


@mcp.tool()
async def schedule_post(tool: str, arguments: dict, run_at: str, confirm: bool = False) -> dict:
    """Queue a publishing tool call to run later (Instagram and TikTok have no native scheduling).

    tool: one of the publish tools, e.g. "instagram_publish_reel". arguments: its arguments (without confirm).
    run_at: ISO 8601 time with timezone, e.g. 2026-12-24T17:00:00+00:00.
    Queued items run when `social-autopilot-run-queue` executes (put it in cron every 5 minutes).
    Approving the schedule (confirm=true) counts as approving the post.
    For YouTube you can also use youtube_upload_video(publish_at=...) directly.
    """
    if tool not in SCHEDULABLE:
        return {"error": f"Not schedulable. Choose from {sorted(SCHEDULABLE)}"}
    try:
        when = datetime.fromisoformat(run_at.replace("Z", "+00:00"))
        if when.tzinfo is None:
            return {"error": "run_at needs a timezone, e.g. +00:00"}
    except ValueError:
        return {"error": "run_at must be ISO 8601"}
    item = {"id": uuid.uuid4().hex[:8], "tool": tool, "arguments": arguments,
            "run_at": when.isoformat(), "status": "pending"}
    stop = guard.gate("queue", "schedule", item, confirm)
    if stop:
        return stop
    q = _queue()
    q.append(item)
    _save_queue(q)
    return {"scheduled": item}


@mcp.tool()
async def list_scheduled(include_done: bool = False) -> list[dict]:
    """List queued posts."""
    return [i for i in _queue() if include_done or i["status"] == "pending"]


@mcp.tool()
async def cancel_scheduled(item_id: str) -> dict:
    """Cancel a pending queued post."""
    q = _queue()
    for i in q:
        if i["id"] == item_id and i["status"] == "pending":
            i["status"] = "cancelled"
            _save_queue(q)
            return {"cancelled": item_id}
    return {"error": "No pending item with that id"}


async def run_due() -> list[dict]:
    q, ran = _queue(), []
    now = datetime.now(timezone.utc)
    for i in q:
        if i["status"] != "pending" or datetime.fromisoformat(i["run_at"]) > now:
            continue
        fn = globals()[i["tool"]]
        try:
            i["result"] = await fn(**{**i["arguments"], "confirm": True})
            i["status"] = "failed" if isinstance(i["result"], dict) and (
                "error" in i["result"] or i["result"].get("blocked")) else "done"
        except Exception as e:  # keep the queue moving
            i["result"], i["status"] = {"error": str(e)}, "failed"
        i["ran_at"] = now.isoformat()
        ran.append(i)
        _save_queue(q)
    return ran


def run_queue_cli() -> None:
    print(json.dumps(asyncio.run(run_due()), indent=2, default=str))


def main() -> None:
    ap = argparse.ArgumentParser(description="Social Autopilot MCP server")
    ap.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    if a.http:
        if hasattr(mcp, "settings"):  # SDK 1.x
            mcp.settings.host, mcp.settings.port = a.host, a.port
            mcp.run(transport="streamable-http")
        else:
            mcp.run(transport="streamable-http", host=a.host, port=a.port)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
