# Social Autopilot

Skills and a connector (MCP server) that let an AI agent run **YouTube, Instagram and TikTok** channels: publish and schedule videos, Shorts, Reels, TikToks, carousels and Stories; pull analytics; and manage comments. It uses only the platforms' **official APIs**, and every write action has an approval gate.

Works with any MCP client: Claude Code, Claude Desktop, claude.ai (as a remote connector), Cursor, ChatGPT connectors, VS Code, or your own agent built on an SDK.

```
social-autopilot/
├── mcp-server/            the connector: 33 tools, Python
│   └── social_mcp/        server.py · youtube.py · instagram.py · tiktok.py · guard.py · auth.py
├── skills/                Agent Skills (SKILL.md format)
│   ├── social-strategist/   positioning, pillars, calendar, hooks & scripts
│   ├── video-publisher/     per-platform copy, specs, approval, publish/schedule
│   ├── analytics-review/    cross-platform report → what to make next
│   └── community-manager/   triage comments, draft replies, hide spam
├── .claude-plugin/        Claude Code plugin manifest (skills + connector in one install)
└── .mcp.json
```

## What the AI can do

| | YouTube | Instagram | TikTok |
|---|---|---|---|
| Publish | upload video/Short from a file, thumbnail, edit metadata | image, Reel, carousel, Story (from public URLs) | direct post video, photo carousel, or send to the creator's inbox as a draft |
| Schedule | native `publish_at` | built-in queue | built-in queue |
| Analytics | YouTube Analytics reports (any metric/dimension) | account and per-post insights | profile stats and per-video counts |
| Comments | list, reply | list, reply, hide | (no API; use the app) |
| AI disclosure | `containsSyntheticMedia` | caption | `is_aigc` |

There is also `crosspost_short_video` (one vertical video to all three), plus `schedule_post`, `list_scheduled`, `cancel_scheduled`, `social_status` and `audit_log`.

## Safety model

- **Approval gate.** Every write tool returns a `needs_confirmation` preview until it is called with `confirm=true`. The skills tell the AI to show the preview and wait for your yes. Set `SOCIAL_REQUIRE_CONFIRM=false` only for fully unattended pipelines.
- **Dry run.** `SOCIAL_DRY_RUN=true` sends nothing for write actions.
- **Daily cap.** `SOCIAL_DAILY_POST_CAP` (default 10) per platform, enforced in the server.
- **Audit log.** Every write is appended to `~/.social-autopilot/audit.jsonl`.
- **Tokens** stay on your machine in `~/.social-autopilot/tokens.json` (mode 600). Rotating tokens (TikTok, Instagram) are refreshed and saved automatically.

What it deliberately does **not** do: follow/unfollow, auto-like, DMs to strangers, view or engagement boosting, or scraping. Those break all three platforms' terms and get accounts banned.

## Setup

### 1. Install

```bash
cd mcp-server && pip install -e .
```

Or, without installing, through [uv](https://docs.astral.sh/uv/): `uvx --from ./mcp-server social-autopilot-mcp`.

### 2. Create developer apps (one-time, per platform)

Copy `.env.example` to `.env`, fill it in, and export the variables (for example `set -a; source .env; set +a`).

**YouTube**
1. In [Google Cloud console](https://console.cloud.google.com/), create a project and enable **YouTube Data API v3** and **YouTube Analytics API**.
2. Configure the OAuth consent screen and add yourself as a test user.
3. Create OAuth credentials (type *Web application*) with redirect URI `http://localhost:8765/callback`.
4. Run `social-autopilot-auth youtube`.

Videos uploaded by unverified API projects are locked to private until the project passes Google's [API audit](https://support.google.com/youtube/contact/yt_api_form). Apply once things work.

**Instagram** (Business or Creator account, no Facebook Page needed)
1. At [developers.facebook.com](https://developers.facebook.com/), create an app and add **Instagram → API setup with Instagram login**.
2. Add an HTTPS redirect URI you control (Meta rejects `http://localhost`), for example `https://yourdomain.com/callback`. Set `OAUTH_REDIRECT_URI` to it.
3. Add your Instagram account as a tester, then run `social-autopilot-auth instagram`.

Publishing for accounts other than your own requires Meta App Review (`instagram_business_content_publish`).

**TikTok**
1. At [developers.tiktok.com](https://developers.tiktok.com/), create an app and add **Login Kit** and **Content Posting API** (enable Direct Post).
2. Request the scopes `user.info.basic, user.info.profile, user.info.stats, video.list, video.publish, video.upload`, and add an HTTPS redirect URI.
3. Run `social-autopilot-auth tiktok`.

Until TikTok audits your app, direct posts are forced to private (`SELF_ONLY`). `tiktok_upload_draft` works straight away.

**The auth flow:** the command prints a URL. Approve access in your browser, then paste back the URL you land on. Nothing has to be running at the redirect URI, because the code is read from the pasted URL.

### 3. Connect it to your AI

**Claude Code** (skills and connector together, loaded as a local plugin):
```bash
claude --plugin-dir /path/to/social-autopilot
```
To install it permanently, add the folder to a plugin marketplace (see the Claude Code plugin docs).
Or connector only:
```bash
claude mcp add social-autopilot -- social-autopilot-mcp
```

**Claude Desktop / Cursor / any stdio MCP client.** Add this to the client's MCP config (`claude_desktop_config.json`, `.cursor/mcp.json`, …). GUI apps don't inherit your shell's variables, so pass them in `env`:
```json
{
  "mcpServers": {
    "social-autopilot": {
      "command": "social-autopilot-mcp",
      "env": { "YOUTUBE_CLIENT_ID": "…", "YOUTUBE_CLIENT_SECRET": "…", "TIKTOK_CLIENT_KEY": "…", "TIKTOK_CLIENT_SECRET": "…" }
    }
  }
}
```

**claude.ai, ChatGPT or other remote connectors.** Serve over streamable HTTP and put it behind HTTPS with authentication (for example a reverse proxy or Cloudflare Access):
```bash
social-autopilot-mcp --http --host 0.0.0.0 --port 8000   # endpoint: /mcp
```
⚠️ This server holds publish rights to your accounts. Never expose it without auth in front.

**Skills in other agents.** Each `skills/*/SKILL.md` is plain Markdown with YAML front-matter (the open Agent Skills format). Upload the folders as skills in claude.ai, or paste them into another agent's system prompt or rules.

### 4. Scheduling

YouTube schedules natively. For Instagram and TikTok, `schedule_post` writes to a queue that this command executes:
```bash
crontab -e
*/5 * * * * set -a; . /path/to/.env; set +a; /usr/local/bin/social-autopilot-run-queue >> ~/.social-autopilot/queue.log 2>&1
```

## Example prompts

- "Plan next week of content for my cooking channel, then write scripts for the first 3 Shorts." → *social-strategist*
- "Post `~/videos/pasta.mp4` to Shorts and TikTok now, and to Reels from `https://cdn.me/pasta.mp4` at 6pm tomorrow." → *video-publisher*
- "How did we do this month? What should we make more of?" → *analytics-review*
- "Go through this week's comments and draft replies." → *community-manager*

Combine it with generation tools (video and image generators, TTS, ffmpeg) and the agent can go from idea → script → asset → post → analysis → next idea, with you approving each post.

## Development

```bash
cd mcp-server && pip install -e '.[test]' && pytest -q
```

The tests mock every platform API and check request shapes, the confirmation gate, dry run, the daily cap, the queue and token rotation.
