"""Interactive setup wizard.

    social-autopilot-setup           walk through keys, sign-in and connecting your AI app
    social-autopilot-setup status    show what is configured
    social-autopilot-setup connect   only (re)connect Claude Code / Claude Desktop
"""
from __future__ import annotations

import getpass
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from . import config

SERVER_NAME = "social-autopilot"
SITE = "https://nithium27.github.io/artifical-influencer/"
CALLBACK_PAGE = SITE + "callback.html"

PLATFORMS = {
    "youtube": {
        "label": "YouTube",
        "keys": [("YOUTUBE_CLIENT_ID", "OAuth Client ID", False),
                 ("YOUTUBE_CLIENT_SECRET", "OAuth Client secret", True)],
        "redirect_env": "YOUTUBE_REDIRECT_URI",
        "redirect_default": "http://localhost:8765/callback",
        "steps": [
            "Open https://console.cloud.google.com/ and create a project.",
            "APIs & Services > Library: enable 'YouTube Data API v3' and 'YouTube Analytics API'.",
            "OAuth consent screen: choose External, add your Google account under Test users.",
            "Credentials > Create credentials > OAuth client ID > Web application.",
            "Add the redirect URI http://localhost:8765/callback, then copy the ID and secret.",
        ],
    },
    "instagram": {
        "label": "Instagram",
        "keys": [("INSTAGRAM_APP_ID", "Instagram App ID", False),
                 ("INSTAGRAM_APP_SECRET", "Instagram App secret", True)],
        "redirect_env": "INSTAGRAM_REDIRECT_URI",
        "redirect_default": CALLBACK_PAGE,
        "steps": [
            "Your Instagram account must be Professional: Instagram app > Settings > Account type and tools "
            "> Switch to professional account (Creator or Business; free).",
            "Open https://developers.facebook.com/apps and click Create app.",
            "Use case: pick 'Manage messaging & content on Instagram'. Skip the business portfolio if asked.",
            "In the app, open the Instagram use case and add the permissions for content publishing, comments and insights.",
            "Open 'API setup with Instagram login' (newer apps call it 'API setup with Unified login').",
        ],
        "token_steps": [
            "Section 'Generate access tokens': click Add account and log in to your Instagram account.",
            "Click Generate token next to your account, accept, tick the box and copy the token.",
        ],
        "oauth_steps": [
            "Section 'Set up Instagram business login' > Business login settings: add the redirect URL "
            f"{CALLBACK_PAGE} and save.",
            "Copy the Instagram app ID and Instagram app secret shown at the top of that page.",
        ],
    },
    "tiktok": {
        "label": "TikTok",
        "keys": [("TIKTOK_CLIENT_KEY", "Client key", False),
                 ("TIKTOK_CLIENT_SECRET", "Client secret", True)],
        "redirect_env": "TIKTOK_REDIRECT_URI",
        "redirect_default": CALLBACK_PAGE,
        "steps": [
            "Open https://developers.tiktok.com, log in, then Manage apps > Connect an app.",
            "Fill in the basics: an app icon (any square 1024x1024 image), a name, a category and a description.",
            f"Terms of Service URL: {SITE}terms.html   Privacy Policy URL: {SITE}privacy.html",
            f"Platforms: tick Web, website URL: {SITE}",
            "Add products: Login Kit and Content Posting API (in Content Posting, turn on Direct Post).",
            f"Login Kit > Redirect URI: {CALLBACK_PAGE}",
            "At the top of the app page, switch to Sandbox, create a sandbox, and under Target users add your "
            "TikTok account. Sandbox apps work right away, without TikTok's review; posts are private.",
            "Copy the sandbox's Client key and Client secret.",
        ],
    },
}


# ------------------------------------------------------------------ helpers

def ask(prompt: str, default: str = "", secret: bool = False) -> str:
    suffix = f" [{default}]" if default and not secret else ""
    reader = getpass.getpass if secret else input
    val = reader(f"{prompt}{suffix}: ").strip()
    return val or default


def yes(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    val = input(f"{prompt} [{hint}]: ").strip().lower()
    return default if not val else val.startswith("y")


def read_env_file() -> dict:
    out = {}
    if config.ENV_FILE.exists():
        for line in config.ENV_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip()
    return out


def write_env_file(values: dict) -> None:
    config.HOME.mkdir(parents=True, exist_ok=True)
    merged = {**read_env_file(), **{k: v for k, v in values.items() if v is not None}}
    body = "# Written by social-autopilot-setup. Edit freely; re-run the wizard any time.\n"
    body += "".join(f"{k}={v}\n" for k, v in sorted(merged.items()))
    config.ENV_FILE.write_text(body, encoding="utf-8")
    try:
        os.chmod(config.ENV_FILE, 0o600)
    except OSError:
        pass
    os.environ.update({k: v for k, v in merged.items()})


def server_command() -> tuple[str, list[str]]:
    """The exact interpreter this package is installed in, so GUI apps that
    don't share the terminal's PATH still find it."""
    return sys.executable, ["-m", "social_mcp.server"]


def desktop_config_path() -> Path:
    system = platform.system()
    if system == "Windows":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "Claude" / "claude_desktop_config.json"
    if system == "Darwin":
        return Path.home() / "Library/Application Support/Claude/claude_desktop_config.json"
    return Path.home() / ".config/Claude/claude_desktop_config.json"


# ------------------------------------------------------------------ steps

def setup_instagram_token(p: dict) -> bool:
    """Easiest Instagram route: paste a token generated in the Meta dashboard."""
    print("\n  Connect with a token (easiest):")
    for i, step in enumerate(p["steps"] + p["token_steps"], 1):
        print(f"  {i}. {step}")
    token = ask("Paste the access token (it stays hidden)", secret=True)
    if not token:
        print("  Skipping Instagram: no token given.")
        return True
    from . import auth
    try:
        auth.instagram_from_token(token)
        if token.startswith("EAA"):
            print("  This kind of token can't be renewed automatically. If Instagram stops working, "
                  "generate a new one and run the wizard again.")
        else:
            print("  The token lasts 60 days and is renewed automatically while you use the tools at least "
                  "every few weeks. If it expires, generate a new one and run the wizard again.")
    except SystemExit as e:
        print(f"  {e}")
    return True


def setup_platform(name: str) -> None:
    p = PLATFORMS[name]
    print(f"\n=== {p['label']} ===")
    if name == "instagram":
        if yes("Connect by pasting a token from the Meta dashboard? (easiest; 'n' = sign in with app ID/secret)"):
            setup_instagram_token(p)
            return
        steps = p["steps"] + p["oauth_steps"]
    else:
        steps = p["steps"]
    for i, step in enumerate(steps, 1):
        print(f"  {i}. {step}")
    existing = read_env_file()
    values = {}
    for key, label, secret in p["keys"]:
        have = existing.get(key) or os.environ.get(key, "")
        prompt = f"{label}" + (" (Enter keeps the saved one)" if have and secret else "")
        val = ask(prompt, "" if secret else have, secret=secret) or have
        if not val:
            print(f"  Skipping {p['label']}: no {label} given.")
            return
        values[key] = val
    redirect = ask("Redirect URI (exactly as registered)",
                   existing.get(p["redirect_env"]) or p["redirect_default"])
    if not redirect:
        print(f"  Skipping {p['label']}: a redirect URI is required.")
        return
    values[p["redirect_env"]] = redirect
    if name == "tiktok":
        from . import tiktok
        print("  Scopes: the basic set lets the AI post. For analytics, add the scopes user.info.stats and "
              "video.list to your TikTok app first (Login Kit / Display API), then add them here.")
        values["TIKTOK_SCOPES"] = ask("Scopes", existing.get("TIKTOK_SCOPES") or tiktok.DEFAULT_SCOPES)
    write_env_file(values)
    print(f"  Saved {p['label']} keys to {config.ENV_FILE}")

    if yes(f"Sign in to {p['label']} now?"):
        from . import auth
        try:
            getattr(auth, f"do_{name}")(redirect)
        except SystemExit as e:
            print(f"  Sign-in did not finish: {e}. Retry later with: social-autopilot-auth {name}")


def setup_safety() -> None:
    print("\n=== Safety ===")
    print("  Dry run: the AI can plan and preview posts, but nothing is sent to any platform.")
    dry = yes("Start in dry-run mode? (recommended for your first try)", True)
    cap = ask("Max posts per platform per day", read_env_file().get("SOCIAL_DAILY_POST_CAP", "5"))
    write_env_file({"SOCIAL_DRY_RUN": "true" if dry else "false",
                    "SOCIAL_REQUIRE_CONFIRM": "true",
                    "SOCIAL_DAILY_POST_CAP": cap})


def connect_claude_code() -> bool:
    exe = shutil.which("claude")
    if not exe:
        return False
    cmd, args = server_command()
    subprocess.run([exe, "mcp", "remove", "--scope", "user", SERVER_NAME],
                   capture_output=True, text=True)
    r = subprocess.run([exe, "mcp", "add", "--scope", "user", SERVER_NAME, "--", cmd, *args],
                       capture_output=True, text=True)
    if r.returncode == 0:
        print("  Connected to Claude Code (all projects). Restart any open Claude Code session.")
        return True
    print(f"  Claude Code said: {(r.stderr or r.stdout).strip()}")
    return False


def connect_claude_desktop() -> bool:
    path = desktop_config_path()
    if not path.parent.exists():
        return False
    cmd, args = server_command()
    data = {}
    if path.exists():
        raw = path.read_text(encoding="utf-8").strip()
        if raw:
            try:
                data = json.loads(raw)
            except ValueError:
                print(f"  {path} is not valid JSON; not touching it.")
                return False
        shutil.copy2(path, path.with_suffix(".json.bak"))
    data.setdefault("mcpServers", {})[SERVER_NAME] = {"command": cmd, "args": args}
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"  Added to Claude Desktop ({path}). Quit Claude Desktop fully and reopen it.")
    return True


def connect() -> None:
    print("\n=== Connect your AI app ===")
    done = False
    if shutil.which("claude") and yes("Connect to Claude Code?"):
        done |= connect_claude_code()
    if desktop_config_path().parent.exists() and yes("Connect to Claude Desktop?"):
        done |= connect_claude_desktop()
    cmd, args = server_command()
    snippet = {"mcpServers": {SERVER_NAME: {"command": cmd, "args": args}}}
    print("\n  For any other MCP app (Cursor, VS Code, Windsurf...), add this to its MCP config:\n")
    print("  " + json.dumps(snippet, indent=2).replace("\n", "\n  "))
    if not done:
        print("\n  Claude Code / Claude Desktop weren't connected automatically. Use the snippet above.")


def status() -> None:
    import asyncio
    from . import server
    s = asyncio.run(server.social_status())
    print(f"\nSettings file: {config.ENV_FILE}  ({'found' if config.ENV_FILE.exists() else 'missing'})")
    for name in ("youtube", "instagram", "tiktok"):
        print(f"  {PLATFORMS[name]['label']:<10} {'connected' if s[name] else 'not connected'}")
    safe = s["safety"]
    print(f"  Dry run: {safe['dry_run']} | Ask before posting: {safe['require_confirm']} | "
          f"Daily cap: {safe['daily_post_cap']}")
    print(f"  Server command: {' '.join([server_command()[0], *server_command()[1]])}")


def wizard() -> None:
    print("Social Autopilot setup\n"
          "Connect YouTube, Instagram and TikTok so your AI can post, schedule and read analytics.\n"
          "Every platform is optional; press Enter to skip one. You can re-run this any time.")
    for name in PLATFORMS:
        if yes(f"\nSet up {PLATFORMS[name]['label']}?", False):
            setup_platform(name)
    setup_safety()
    connect()
    status()
    print("\nDone. Open your AI app and try: \"Check my social-autopilot status.\"")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "wizard"
    action = {"wizard": wizard, "status": status, "connect": connect}.get(cmd)
    if not action:
        print(__doc__)
        sys.exit(2)
    try:
        action()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Anything already saved is kept.")


if __name__ == "__main__":
    main()
