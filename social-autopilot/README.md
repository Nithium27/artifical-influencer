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

### Quick way: installer and wizard

See the [repository README](../README.md). It's one command on Windows, macOS or Linux, and the wizard handles keys, sign-in and connecting your AI app. Settings live in `~/.social-autopilot/.env`, which the server reads by itself, so AI apps don't need any keys in their config.

### Claude Code plugin (skills + connector)

```
/plugin install social-autopilot --marketplace Nithium27/artifical-influencer
```
The plugin's connector runs through [uv](https://docs.astral.sh/uv/). Run the wizard once for keys and sign-in, and answer no when it offers to connect Claude Code.

### Manual way

```bash
git clone https://github.com/Nithium27/artifical-influencer
cd artifical-influencer/social-autopilot/mcp-server
pip install -e ".[test]"
social-autopilot-setup
```
(Use double quotes around `".[test]"`: Windows `cmd` doesn't understand single quotes.)

### Developer apps (the wizard shows these steps too)

**YouTube**: in [Google Cloud console](https://console.cloud.google.com/), enable **YouTube Data API v3** and **YouTube Analytics API**, set up the OAuth consent screen with yourself as a test user, and create an OAuth client (*Web application*) with redirect URI `http://localhost:8765/callback`. Videos uploaded by unverified API projects are locked to private until the project passes Google's [API audit](https://support.google.com/youtube/contact/yt_api_form).

**Instagram** (Professional account: Creator or Business, free to switch; no Facebook Page needed): at [developers.facebook.com](https://developers.facebook.com/apps), create an app with the use case *Manage messaging & content on Instagram*, open **Instagram > API setup with Instagram login** (newer apps call it **Unified login** and may ask for a free business portfolio), click **Add account** and then **Generate token**, and paste the token into the wizard. That's it: no redirect URI or app review is needed for your own account. Both token kinds work: `IG...` tokens last 60 days and renew themselves while in use; `EAA...` tokens can't be renewed automatically, so generate a new one if it stops working. (`social-autopilot-auth instagram --token <TOKEN>` does the same from the command line.)

**TikTok**: at [developers.tiktok.com](https://developers.tiktok.com/), choose **Manage apps > Connect an app**. Use `https://nithium27.github.io/artifical-influencer/` as the website, plus its `terms.html` and `privacy.html`. Add **Login Kit** with the redirect URI `https://nithium27.github.io/artifical-influencer/callback.html`, and **Content Posting API** with Direct Post on. Then switch to **Sandbox**, add your account as a target user, and use the sandbox keys. Sandbox works without TikTok's review, but posts are private (`SELF_ONLY`); `tiktok_upload_draft` sends videos to your TikTok inbox to post publicly from the app. Analytics tools need the extra scopes `user.info.stats` and `video.list` (set `TIKTOK_SCOPES`).

**How sign-in works:** the wizard (or `social-autopilot-auth <platform>`) prints a link. Approve access in your browser, then paste back the URL you land on. For TikTok you land on a page with a **Copy** button. For YouTube the page won't load, which is expected: copy the address bar.

### Connecting AI apps by hand

`social-autopilot-setup connect` does this for Claude Code and Claude Desktop. For other apps, add this to the app's MCP config, using the Python path that `social-autopilot-setup status` prints:
```json
{ "mcpServers": { "social-autopilot": { "command": "<python path>", "args": ["-m", "social_mcp.server"] } } }
```

**Remote connectors (claude.ai, ChatGPT).** Serve over HTTP behind HTTPS and authentication, for example with a reverse proxy or Cloudflare Access:
```bash
social-autopilot-mcp --http --host 0.0.0.0 --port 8000   # endpoint: /mcp
```
⚠️ This server holds publish rights to your accounts. Never expose it without auth in front.

**Skills in other agents.** Each `skills/*/SKILL.md` is plain Markdown in the open Agent Skills format. Upload the folders as skills in claude.ai, or paste them into another agent's rules.

### Scheduling

YouTube schedules natively. For Instagram and TikTok, `schedule_post` writes to a queue that this command executes:
```bash
crontab -e
*/5 * * * * ~/.social-autopilot/venv/bin/social-autopilot-run-queue >> ~/.social-autopilot/queue.log 2>&1
```

## Example prompts

- "Plan next week of content for my cooking channel, then write scripts for the first 3 Shorts." → *social-strategist*
- "Post `~/videos/pasta.mp4` to Shorts and TikTok now, and to Reels from `https://cdn.me/pasta.mp4` at 6pm tomorrow." → *video-publisher*
- "How did we do this month? What should we make more of?" → *analytics-review*
- "Go through this week's comments and draft replies." → *community-manager*

Combine it with generation tools (video and image generators, TTS, ffmpeg) and the agent can go from idea → script → asset → post → analysis → next idea, with you approving each post.

## Development

```bash
cd mcp-server && pip install -e ".[test]" && pytest -q
```

The tests mock every platform API and check request shapes, the confirmation gate, dry run, the daily cap, the queue and token rotation.
