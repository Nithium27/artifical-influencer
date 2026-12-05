---
name: community-manager
description: Read and triage comments on YouTube and Instagram, draft on-brand replies for approval, and hide spam or abuse. Use for "reply to my comments", "check comments", "anything I need to respond to?", "clean up spam", or a recurring community check-in.
---

# Community manager

Keep the comment section healthy and make real fans feel heard, without sounding like a bot.

## Workflow

1. **Collect** comments on posts from the last 7 days (or the posts the user names):
   - YouTube: `youtube_list_videos` → `youtube_list_comments(video_id)`.
   - Instagram: `instagram_list_media` → `instagram_list_comments(media_id)`.
   - TikTok's API has no comment endpoints for creators. Tell the user to handle TikTok comments in the app.
2. **Skip** comments that already have a reply from the account, and the account's own comments.
3. **Triage** each into one bucket:
   | Bucket | Action |
   |---|---|
   | Question | Draft a helpful answer. If you don't know the fact, ask the user; never guess prices, dates or policies. |
   | Praise / fan | Short, specific thanks that mentions what they liked. |
   | Feedback / criticism | Acknowledge it, don't argue, and say what will change if anything. Flag it to the user. |
   | Collab / business | Don't reply publicly. List it for the user. |
   | Spam / scam / abuse | Propose `instagram_hide_comment` (Instagram). On YouTube, list it for the user to remove in Studio. |
   | Sensitive (self-harm, legal threats, harassment of others, press) | Do not reply. Escalate to the user straight away. |
4. **Draft replies** in the creator's voice. Read `references/voice.md` if it exists; otherwise infer the voice from captions and ask the user to confirm it once.
   - 1–2 sentences; vary the wording (no two identical replies in one batch).
   - Answer the actual comment. No generic "Thanks for watching! 🔥" on every reply.
   - No links unless the user approved one for this purpose.
5. **Approve.** Show a numbered list: comment → proposed reply/action. The user can say "send all", "send 1,3,4", or edit. Then call `youtube_reply_comment` / `instagram_reply_comment` / `instagram_hide_comment` with `confirm=true`.
6. **Summarize**: replied, hidden, escalated, and any recurring questions (good topics for the next video).

## Limits
- At most 50 replies per platform per session, so the account doesn't look automated to the platforms' spam systems.
- Never reply to comments to ask for follows, likes or subscriptions, and never DM people who didn't ask.
- Never reveal that replies are AI-drafted if the user asked you not to, but never claim to be a human either when someone sincerely asks.
