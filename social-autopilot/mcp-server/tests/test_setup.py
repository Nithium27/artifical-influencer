import json
import os

from social_mcp import config, setup


def test_env_file_roundtrip_and_env_wins(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setenv("KEEP_ME", "from-shell")
    monkeypatch.delenv("NEW_KEY", raising=False)
    setup.write_env_file({"NEW_KEY": "abc", "OTHER": "1"})
    setup.write_env_file({"OTHER": "2"})  # merge, not overwrite
    assert setup.read_env_file() == {"NEW_KEY": "abc", "OTHER": "2"}
    (tmp_path / ".env").write_text('KEEP_ME=from-file\nQUOTED="x y"\n# c\n', encoding="utf-8")
    monkeypatch.delenv("QUOTED", raising=False)
    config.load_env_file(tmp_path / ".env")
    assert os.environ["KEEP_ME"] == "from-shell" and os.environ["QUOTED"] == "x y"
    monkeypatch.delenv("QUOTED")


def test_claude_desktop_merge_keeps_other_servers(tmp_path, monkeypatch):
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}))
    monkeypatch.setattr(setup, "desktop_config_path", lambda: cfg)
    assert setup.connect_claude_desktop()
    data = json.loads(cfg.read_text())
    assert data["theme"] == "dark" and "other" in data["mcpServers"]
    assert data["mcpServers"]["social-autopilot"]["args"] == ["-m", "social_mcp.server"]
    assert cfg.with_suffix(".json.bak").exists()


def test_claude_desktop_refuses_broken_json(tmp_path, monkeypatch):
    cfg = tmp_path / "claude_desktop_config.json"
    cfg.write_text("{not json")
    monkeypatch.setattr(setup, "desktop_config_path", lambda: cfg)
    assert not setup.connect_claude_desktop()
    assert cfg.read_text() == "{not json"


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def test_instagram_token_saved_with_user_id_and_expiry(tmp_path, monkeypatch):
    import time

    import pytest

    from social_mcp import auth
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "TOKEN_FILE", tmp_path / "tokens.json")
    seen = {}

    def fake_get(url, params=None, timeout=None):
        seen.update(url=url, params=params)
        if params["access_token"] == "good":
            return _Resp(200, {"user_id": 1784, "username": "percie"})
        return _Resp(400, {"error": {"message": "Invalid OAuth access token"}})

    monkeypatch.setattr(auth.httpx, "get", fake_get)
    assert auth.instagram_from_token("  good \n") == "percie"
    saved = config.get_tokens("instagram")
    assert saved["access_token"] == "good" and saved["user_id"] == "1784"
    assert 59 * 86400 < saved["expires_at"] - time.time() <= 60 * 86400
    assert "graph.instagram.com" in seen["url"]
    with pytest.raises(SystemExit, match="Invalid OAuth"):
        auth.instagram_from_token("bad")


def test_tiktok_scopes_configurable(monkeypatch):
    from social_mcp import tiktok
    monkeypatch.delenv("TIKTOK_SCOPES", raising=False)
    assert tiktok.scopes() == "user.info.basic,video.publish,video.upload"
    monkeypatch.setenv("TIKTOK_SCOPES", "user.info.basic,video.list")
    assert tiktok.scopes() == "user.info.basic,video.list"


def _fb(monkeypatch, tmp_path, assigned, pages, perms=("instagram_content_publish",)):
    from social_mcp import auth
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "TOKEN_FILE", tmp_path / "tokens.json")

    def fake_get(url, params=None, timeout=None):
        assert url.startswith("https://graph.facebook.com/")
        if url.endswith("/me/permissions"):
            return _Resp(200, {"data": [{"permission": p, "status": "granted"} for p in perms]})
        if url.endswith("/me/assigned_instagram_accounts"):
            return _Resp(200, {"data": assigned})
        return _Resp(200, {"data": pages})

    monkeypatch.setattr(auth.httpx, "get", fake_get)
    return auth


def test_facebook_token_uses_assigned_account_and_facebook_host(tmp_path, monkeypatch, capsys):
    auth = _fb(monkeypatch, tmp_path, [{"id": "178", "username": "me"}], [])
    assert auth.instagram_from_token("EAAx") == "me"
    s = config.instagram_settings()
    assert s["user_id"] == "178" and s["base"].startswith("https://graph.facebook.com/")
    assert "instagram_manage_insights" in capsys.readouterr().out


def test_facebook_token_via_page_and_no_account(tmp_path, monkeypatch):
    import pytest
    auth = _fb(monkeypatch, tmp_path, [], [{"id": "p"}, {"instagram_business_account": {"id": "9", "username": "pg"}}])
    assert auth.instagram_from_token("EAAx") == "pg"
    auth = _fb(monkeypatch, tmp_path, [], [])
    with pytest.raises(SystemExit, match="no Instagram account"):
        auth.instagram_from_token("EAAx")
