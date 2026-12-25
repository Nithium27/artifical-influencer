"""Configuration and token storage.

Secrets (client ids/secrets) come from environment variables.
Tokens that rotate (access/refresh tokens) live in a JSON token store so a
refreshed token survives restarts. Env vars seed the store on first use.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

HOME = Path(os.environ.get("SOCIAL_AUTOPILOT_HOME", Path.home() / ".social-autopilot"))
TOKEN_FILE = HOME / "tokens.json"
AUDIT_FILE = HOME / "audit.jsonl"
QUEUE_FILE = HOME / "queue.json"

ENV_FILE = HOME / ".env"

_lock = threading.Lock()


def load_env_file(path: Path = ENV_FILE) -> None:
    """Load KEY=VALUE lines from ~/.social-autopilot/.env (written by the setup
    wizard). Real environment variables win, so MCP client configs can override."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file()


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def env_bool(name: str, default: bool) -> bool:
    v = env(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _load() -> dict:
    if TOKEN_FILE.exists():
        return json.loads(TOKEN_FILE.read_text(encoding="utf-8") or "{}")
    return {}


def get_tokens(platform: str) -> dict:
    with _lock:
        return dict(_load().get(platform, {}))


def save_tokens(platform: str, **values) -> None:
    with _lock:
        HOME.mkdir(parents=True, exist_ok=True)
        data = _load()
        data.setdefault(platform, {}).update({k: v for k, v in values.items() if v is not None})
        tmp = TOKEN_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(TOKEN_FILE)


def token(platform: str, key: str, env_name: str) -> str | None:
    """Stored value first (it may have been rotated), then env var."""
    return get_tokens(platform).get(key) or env(env_name)


# --- platform settings -----------------------------------------------------

def youtube_settings() -> dict:
    return {
        "client_id": env("YOUTUBE_CLIENT_ID"),
        "client_secret": env("YOUTUBE_CLIENT_SECRET"),
        "refresh_token": token("youtube", "refresh_token", "YOUTUBE_REFRESH_TOKEN"),
    }


def instagram_settings() -> dict:
    host = token("instagram", "host", "INSTAGRAM_GRAPH_HOST") or "graph.instagram.com"
    return {
        "access_token": token("instagram", "access_token", "INSTAGRAM_ACCESS_TOKEN"),
        "user_id": token("instagram", "user_id", "INSTAGRAM_USER_ID"),
        "base": f"https://{host}/{env('INSTAGRAM_API_VERSION', 'v23.0')}",
        "host": host,
        "app_secret": env("INSTAGRAM_APP_SECRET"),
    }


def tiktok_settings() -> dict:
    return {
        "client_key": env("TIKTOK_CLIENT_KEY"),
        "client_secret": env("TIKTOK_CLIENT_SECRET"),
        "access_token": token("tiktok", "access_token", "TIKTOK_ACCESS_TOKEN"),
        "refresh_token": token("tiktok", "refresh_token", "TIKTOK_REFRESH_TOKEN"),
    }


def safety_settings() -> dict:
    return {
        # Nothing is sent to any platform; write actions return what they would do.
        "dry_run": env_bool("SOCIAL_DRY_RUN", False),
        # Write actions need confirm=true; without it they return a preview.
        "require_confirm": env_bool("SOCIAL_REQUIRE_CONFIRM", True),
        # Hard cap on published posts per platform per 24h, across the whole toolkit.
        "daily_post_cap": int(env("SOCIAL_DAILY_POST_CAP", "10")),
    }
