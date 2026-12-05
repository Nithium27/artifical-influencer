"""Safety layer for every write action: dry-run, human confirmation,
a daily post cap, and an append-only audit log."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from . import config


def audit(platform: str, action: str, payload: dict, result) -> None:
    config.HOME.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "platform": platform,
        "action": action,
        "payload": payload,
        "result": result,
    }
    with config.AUDIT_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, default=str) + "\n")


def posts_last_24h(platform: str) -> int:
    if not config.AUDIT_FILE.exists():
        return 0
    cutoff = time.time() - 86400
    n = 0
    for line in config.AUDIT_FILE.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if (
            e.get("platform") == platform
            and e.get("action", "").startswith("publish")
            and datetime.fromisoformat(e["ts"]).timestamp() >= cutoff
            and not (isinstance(e.get("result"), dict) and "error" in e["result"])
        ):
            n += 1
    return n


def gate(platform: str, action: str, payload: dict, confirm: bool) -> dict | None:
    """Return a response dict that should be returned *instead of* acting,
    or None when the action may proceed."""
    s = config.safety_settings()
    if action.startswith("publish"):
        used = posts_last_24h(platform)
        if used >= s["daily_post_cap"]:
            return {
                "blocked": True,
                "reason": f"Daily post cap reached for {platform} ({used}/{s['daily_post_cap']} in 24h). "
                "Raise SOCIAL_DAILY_POST_CAP if this is intended.",
            }
    if s["dry_run"]:
        return {"dry_run": True, "platform": platform, "action": action, "would_send": payload}
    if s["require_confirm"] and not confirm:
        return {
            "needs_confirmation": True,
            "platform": platform,
            "action": action,
            "preview": payload,
            "next_step": "Show this preview to the user. If they approve, call the same tool again with confirm=true.",
        }
    return None
