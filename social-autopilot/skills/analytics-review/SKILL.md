---
name: analytics-review
description: Pull performance data from YouTube, Instagram and TikTok and turn it into a short report with what worked, what didn't and what to make next. Use for "how did my videos do", "weekly report", "which posts performed best", "why are views down", "analyze my channel", or before planning new content.
---

# Analytics review

Produce a decision-ready performance review, not a dump of numbers.

## 1. Gather (read-only tools, no confirmation needed)

Default window: last 28 days vs. the 28 days before. Use the user's window if given.

**YouTube**
- `youtube_channel_info` for totals.
- `youtube_analytics(start, end)` for the daily trend; run it again for the previous window.
- `youtube_analytics(start, end, dimensions="video", sort="-views", max_results=15, metrics="views,averageViewPercentage,averageViewDuration,likes,shares,subscribersGained")` to get top videos.
- `youtube_analytics(..., dimensions="insightTrafficSourceType", metrics="views")` to see where views come from (Shorts feed, search, browse, suggested).
- `youtube_list_videos` to map video ids to titles and dates.

**Instagram**
- `instagram_account_info`, `instagram_account_insights(since, until)`.
- `instagram_list_media(limit=30)`, then `instagram_media_insights` for each post in the window. Reels: add `ig_reels_avg_watch_time`.

**TikTok**
- `tiktok_user_stats`, then `tiktok_list_videos` (page with `cursor` until it is past the window). The TikTok API gives per-video totals only, so compute deltas by comparing against the previous report if one exists.

## 2. Normalize

Rank posts by an engagement rate the user can compare across platforms:
- **Engagement rate** = (likes + comments + shares + saves) / views (or reach on Instagram).
- **Retention**: YouTube `averageViewPercentage`; Instagram avg watch time ÷ video length.
- **Share rate** = shares / views. This is the strongest signal of distribution on all three platforms.

Flag outliers: posts above 2× or below 0.5× the account median views.

## 3. Explain

For the top 3 and bottom 3 posts, compare hook (first line or first 2 seconds), topic, format, length, posting time and caption style. State patterns only when at least 3 posts share them; otherwise call it a hypothesis.

## 4. Report format

```
## <Account> · <window> vs previous
Headline: one sentence on the most important change.

| Platform | Followers Δ | Views | Eng. rate | Best post |
|---|---|---|---|---|

### What worked
- pattern → evidence (post titles + numbers)
### What didn't
- ...
### Next 2 weeks
1. Concrete action (e.g. "Make 3 more 'myth vs fact' Shorts; they average 2.4× views")
2. ...
3. One experiment to run, with how we'll judge it
```

Keep it to one screen. If the user wants a shareable version, offer to turn it into a document or dashboard.

## Notes
- YouTube Analytics data lags about 48 h; say so if the window ends within 2 days.
- Never present estimated or missing metrics as real. Write "n/a" and give the reason (scope not granted, metric not available for that media type).
