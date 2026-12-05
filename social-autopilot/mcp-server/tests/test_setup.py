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
