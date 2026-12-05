# Artificial Influencer

[![tests](https://github.com/Nithium27/artifical-influencer/actions/workflows/test.yml/badge.svg)](https://github.com/Nithium27/artifical-influencer/actions/workflows/test.yml)

Let your AI run your **YouTube, Instagram and TikTok** channels: plan content, publish and schedule Shorts, Reels and TikToks, read analytics, and answer comments. It uses the official APIs, and nothing gets posted until you approve it.

Works with Claude Code, Claude Desktop, Cursor, VS Code and any other app that supports MCP.

## Install (2 minutes)

You need [Python 3.10+](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads).

**Windows** (PowerShell):
```powershell
irm https://raw.githubusercontent.com/Nithium27/artifical-influencer/main/install.ps1 | iex
```

**macOS / Linux**:
```bash
curl -fsSL https://raw.githubusercontent.com/Nithium27/artifical-influencer/main/install.sh | sh
```

The installer sets everything up in `~/.social-autopilot`, then starts a **setup wizard** that:
1. Walks you through getting API keys for each platform (all optional; skip any).
2. Signs you in to each platform.
3. Turns on **dry-run mode** so you can try everything safely first.
4. Connects it to Claude Code and Claude Desktop automatically, and prints the config for any other app.

Then open your AI app and say: **"Check my social-autopilot status."**

Run the same command again to update. Re-run the wizard any time:
```bash
~/.social-autopilot/venv/bin/python -m social_mcp.setup
```
On Windows:
```powershell
& "$env:USERPROFILE\.social-autopilot\venv\Scripts\python.exe" -m social_mcp.setup
```

Add `status` to see what's connected, or `connect` to only reconnect your AI apps.

## Get the skills too (Claude Code)

The skills teach the AI how to plan content, write per-platform captions, review analytics and handle comments. In Claude Code:
```
/plugin install social-autopilot --marketplace Nithium27/artifical-influencer
```
On Claude Code older than 2.1.275, use two steps instead:
```
/plugin marketplace add Nithium27/artifical-influencer
/plugin install social-autopilot@artificial-influencer
```
The plugin also brings its own copy of the connector, which needs [uv](https://docs.astral.sh/uv/getting-started/installation/). If you use the plugin, answer **no** when the wizard offers to connect Claude Code, so the tools aren't added twice. For claude.ai, upload each folder in [`social-autopilot/skills`](social-autopilot/skills) as a skill.

## Try it

- "Plan a week of Shorts for my cooking channel and write the first 3 scripts."
- "Post `C:\videos\pasta.mp4` to YouTube Shorts and TikTok."
- "How did my videos do this month? What should I make more of?"
- "Go through this week's comments and draft replies."

To post for real, re-run the wizard and answer **no** to dry-run mode. The AI still shows you a preview and waits for your OK before every post.

## Details

Everything else is in [social-autopilot/README.md](social-autopilot/README.md): what each platform supports, the safety model, platform approvals (new developer apps post privately until reviewed), scheduling and remote hosting.
