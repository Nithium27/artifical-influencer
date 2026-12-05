---
name: video-publisher
description: Publish or schedule videos, Shorts, Reels, TikToks, photo posts and carousels to YouTube, Instagram and TikTok, with platform-specific captions, titles and settings. Use when the user says "post this", "upload this video", "cross-post", "schedule this for Friday", "publish to TikTok/Reels/Shorts", or hands over a finished video or image to share.
---

# Video publisher

Turn one finished asset into correctly formatted posts on each platform, get the user's approval, then publish or schedule through the `social-autopilot` MCP tools.

## Workflow

1. **Check connections.** Call `social_status`. If a platform the user wants is `false`, tell them which `social-autopilot-auth <platform>` command to run and continue with the others.
2. **Check the asset** against `references/platform-specs.md`: aspect ratio, length, file size and format. If it breaks a hard limit (for example a 4-minute video for TikTok when `tiktok_creator_info` says `max_video_post_duration_sec` is 180), say so and stop for that platform. Do not silently trim.
3. **Work out where the file lives.**
   - YouTube and TikTok accept a local `file_path`.
   - Instagram fetches media itself and needs a **public HTTPS URL**. If there is only a local file, ask the user for a public link (their CDN, S3, R2, Drive "anyone with link" direct download) or skip Instagram.
4. **Write per-platform copy.** Never paste one caption everywhere; see "Copy by platform" below.
5. **Disclose.** If the video has realistic AI-generated people, voices or scenes, set `synthetic_media=true` (YouTube) and `is_aigc=true` (TikTok), and mention it in the Instagram caption. If it is a paid partnership, set TikTok `brand_content=true` and tell the user to add Instagram's paid-partnership label in the app.
6. **Preview.** Call each publish tool *without* `confirm`. Show the user one compact table: platform, title/caption, privacy, time. Wait for an explicit yes.
7. **Publish** by calling the same tools with `confirm=true`, or schedule:
   - YouTube: `youtube_upload_video(..., publish_at="<ISO UTC>")` (native scheduling).
   - Instagram / TikTok: `schedule_post(tool, arguments, run_at, confirm=true)`. Remind the user once that the queue runs only if `social-autopilot-run-queue` is in cron.
8. **Report** the links. For TikTok call `tiktok_publish_status` until `PUBLISH_COMPLETE` (or report it is still processing).

## Copy by platform

**YouTube Shorts / video**
- Title ≤ 100 chars and front-loaded: the searchable phrase goes in the first 40 characters. Shorts get ` #Shorts`.
- Description: 1–2 sentence hook, then context, links, 3–5 hashtags at the end.
- Tags: 5–15 search phrases people would type.
- Long-form: suggest a custom thumbnail (`youtube_set_thumbnail`), which needs a verified channel.

**Instagram Reels**
- First line ≤ 125 chars is the hook (it's all that shows before "more").
- Then value or story, a CTA ("save this for later", "send to someone who..."), and 3–5 specific hashtags.
- `share_to_feed=true` unless the user wants Reels-tab only.

**TikTok**
- `title` is the full caption (≤ 2200 chars) and is searchable: put keywords in plain words, then 3–5 hashtags.
- Read `tiktok_creator_info` first and only use a `privacy_level` from its options. Unaudited apps can only post `SELF_ONLY`; if so, tell the user and offer `tiktok_upload_draft`, which sends the video to their inbox to post from the app with trending sounds.
- Respect `comment_disabled` / `duet_disabled` / `stitch_disabled` from creator_info.

## Guardrails

- Never set `confirm=true` without the user's approval in this conversation, unless they set up a standing rule ("auto-post everything in the queue") and `SOCIAL_REQUIRE_CONFIRM=false`.
- Do not post the same video to the same platform twice; check `audit_log` if unsure.
- Respect caps: Instagram allows 100 API posts per 24h (`instagram_publishing_limit`), and the toolkit's own `SOCIAL_DAILY_POST_CAP` applies too.
- No misleading titles, engagement bait about giveaways that don't exist, or reposting other creators' content without rights.
