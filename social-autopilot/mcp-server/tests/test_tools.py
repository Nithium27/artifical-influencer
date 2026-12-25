"""Offline tests: every platform API is mocked with httpx.MockTransport."""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from social_mcp import config, instagram, server, tiktok, youtube


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "TOKEN_FILE", tmp_path / "tokens.json")
    monkeypatch.setattr(config, "AUDIT_FILE", tmp_path / "audit.jsonl")
    monkeypatch.setattr(config, "QUEUE_FILE", tmp_path / "queue.json")
    for k, v in {
        "YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "cs", "YOUTUBE_REFRESH_TOKEN": "rt",
        "INSTAGRAM_ACCESS_TOKEN": "igtok", "INSTAGRAM_USER_ID": "17841",
        "TIKTOK_CLIENT_KEY": "tk", "TIKTOK_CLIENT_SECRET": "ts", "TIKTOK_REFRESH_TOKEN": "trt",
        "SOCIAL_REQUIRE_CONFIRM": "true", "SOCIAL_DRY_RUN": "false",
    }.items():
        monkeypatch.setenv(k, v)
    youtube._cache.clear()


def mock(monkeypatch, handler):
    calls = []

    def wrapped(req: httpx.Request):
        calls.append(req)
        return handler(req)

    factory = lambda: httpx.AsyncClient(transport=httpx.MockTransport(wrapped))
    for mod in (youtube, instagram, tiktok):
        monkeypatch.setattr(mod, "client", factory)
    return calls


def run(coro):
    return asyncio.run(coro)


def test_write_needs_confirmation_and_sends_nothing(monkeypatch):
    calls = mock(monkeypatch, lambda r: httpx.Response(500))
    out = run(server.instagram_publish_image("https://x.test/a.jpg", "hi"))
    assert out["needs_confirmation"] and calls == []


def test_dry_run(monkeypatch):
    monkeypatch.setenv("SOCIAL_DRY_RUN", "1")
    calls = mock(monkeypatch, lambda r: httpx.Response(500))
    out = run(server.instagram_publish_image("https://x.test/a.jpg", "hi", confirm=True))
    assert out["dry_run"] and calls == []


def test_instagram_reel_flow(monkeypatch):
    def h(r: httpx.Request):
        p = r.url.path
        if p.endswith("/17841/media") and r.method == "POST":
            body = dict(httpx.QueryParams(r.content.decode()))
            assert body["media_type"] == "REELS" and body["video_url"] == "https://x.test/v.mp4"
            return httpx.Response(200, json={"id": "c1"})
        if p.endswith("/c1"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if p.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "m1"})
        if p.endswith("/m1"):
            return httpx.Response(200, json={"permalink": "https://instagram.com/reel/m1"})
        return httpx.Response(404)

    calls = mock(monkeypatch, h)
    out = run(server.instagram_publish_reel("https://x.test/v.mp4", "caption", confirm=True))
    assert out == {"media_id": "m1", "permalink": "https://instagram.com/reel/m1"}
    assert all(c.url.params["access_token"] == "igtok" for c in calls)
    log = server.audit_log  # audit entry written
    assert len(run(log())) == 1


def test_youtube_resumable_upload(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x" * 1000)

    def h(r: httpx.Request):
        if r.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "yt", "expires_in": 3600})
        if r.method == "POST" and "upload" in r.url.path:
            meta = json.loads(r.content)
            assert meta["status"]["privacyStatus"] == "private"
            assert meta["status"]["publishAt"] == "2027-01-01T10:00:00Z"
            assert meta["status"]["containsSyntheticMedia"] is True
            assert r.headers["X-Upload-Content-Length"] == "1000"
            return httpx.Response(200, headers={"Location": "https://upload.test/session1"})
        if r.method == "PUT":
            assert r.headers["Content-Range"] == "bytes 0-999/1000"
            return httpx.Response(200, json={"id": "vid1", "status": {"uploadStatus": "uploaded"}})
        return httpx.Response(404)

    mock(monkeypatch, h)
    out = run(server.youtube_upload_video(str(f), "Title", publish_at="2027-01-01T10:00:00Z",
                                          privacy="public", synthetic_media=True, confirm=True))
    assert out["video_id"] == "vid1" and out["url"] == "https://youtu.be/vid1"


def test_tiktok_direct_post_checks_privacy(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x" * 2048)

    def h(r: httpx.Request):
        if r.url.path == "/v2/oauth/token/":
            return httpx.Response(200, json={"access_token": "tt", "refresh_token": "trt2", "expires_in": 86400})
        if r.url.path.endswith("creator_info/query/"):
            return httpx.Response(200, json={"data": {"privacy_level_options": ["SELF_ONLY"]},
                                             "error": {"code": "ok"}})
        if r.url.path.endswith("video/init/"):
            body = json.loads(r.content)
            assert body["source_info"] == {"source": "FILE_UPLOAD", "video_size": 2048,
                                           "chunk_size": 2048, "total_chunk_count": 1}
            assert body["post_info"]["is_aigc"] is True
            return httpx.Response(200, json={"data": {"publish_id": "p1", "upload_url": "https://up.test/u"},
                                             "error": {"code": "ok"}})
        if r.method == "PUT":
            assert r.headers["Content-Range"] == "bytes 0-2047/2048"
            return httpx.Response(201)
        return httpx.Response(404)

    mock(monkeypatch, h)
    bad = run(server.tiktok_publish_video("t", "PUBLIC_TO_EVERYONE", file_path=str(f), confirm=True))
    assert "not allowed" in bad["error"]
    ok = run(server.tiktok_publish_video("t", "SELF_ONLY", file_path=str(f), is_aigc=True, confirm=True))
    assert ok["publish_id"] == "p1"
    assert config.get_tokens("tiktok")["refresh_token"] == "trt2"  # rotated token persisted


def test_tiktok_chunk_plan():
    MB = tiktok.MB
    assert tiktok.chunk_plan(3 * MB) == (3 * MB, 1)
    size = 105 * MB + 123
    chunk, n = tiktok.chunk_plan(size)
    assert chunk == 10 * MB and n == 10 and size - chunk * (n - 1) < 128 * MB


def test_daily_cap(monkeypatch):
    monkeypatch.setenv("SOCIAL_DAILY_POST_CAP", "1")
    mock(monkeypatch, lambda r: httpx.Response(200, json={"id": "c1", "status_code": "FINISHED"}))
    run(server.instagram_publish_image("https://x.test/a.jpg", confirm=True))
    out = run(server.instagram_publish_image("https://x.test/b.jpg", confirm=True))
    assert out["blocked"]


def test_queue_runs_due_items(monkeypatch):
    mock(monkeypatch, lambda r: httpx.Response(200, json={"id": "c1", "status_code": "FINISHED"}))
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    run(server.schedule_post("instagram_publish_image", {"image_url": "https://x.test/a.jpg"}, past, confirm=True))
    run(server.schedule_post("instagram_publish_image", {"image_url": "https://x.test/b.jpg"}, future, confirm=True))
    ran = run(server.run_due())
    assert len(ran) == 1 and ran[0]["status"] == "done"
    assert len(run(server.list_scheduled())) == 1


def test_api_error_is_reported_not_raised(monkeypatch):
    mock(monkeypatch, lambda r: httpx.Response(400, json={"error": {"message": "bad url"}}))
    out = run(server.instagram_publish_image("https://x.test/a.jpg", confirm=True))
    assert "bad url" in out["error"]


def test_all_tools_registered():
    names = {t.name for t in run(server.mcp.list_tools())}
    assert {"youtube_upload_video", "instagram_publish_reel", "tiktok_publish_video",
            "crosspost_short_video", "schedule_post"} <= names


def test_access_token_never_logged(monkeypatch, caplog):
    import logging
    mock(monkeypatch, lambda r: httpx.Response(200, json={"id": "1"}))
    with caplog.at_level(logging.INFO):
        run(server.instagram_account_info())
    assert "igtok" not in caplog.text
