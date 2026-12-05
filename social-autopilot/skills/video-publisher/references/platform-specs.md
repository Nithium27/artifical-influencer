# Platform specs (API publishing)

Limits change; when a publish fails with a format error, trust the API error over this table.

| | YouTube Shorts | YouTube video | Instagram Reels | Instagram feed image | Instagram Story | TikTok video | TikTok photo |
|---|---|---|---|---|---|---|---|
| Aspect | 9:16 (vertical or square) | 16:9 | 9:16 (0.01:1–10:1 accepted) | 4:5 to 1.91:1 | 9:16 | 9:16 | any; 1080×1920 best |
| Length | ≤ 3 min | ≤ 12 h (≤ 15 min unverified) | 3 s – 15 min | – | ≤ 60 s video | creator_info `max_video_post_duration_sec` (often 10 min) | 1–35 images |
| Max size | 256 GB | 256 GB | 300 MB | 8 MB | 100 MB video | 4 GB | 20 MB/image |
| Format | MP4/MOV | MP4/MOV | MP4/MOV, H.264/HEVC, AAC ≤ 48 kHz, ≤ 60 fps | JPEG only | JPEG / MP4 | MP4/WebM/MOV, H.264/H.265 | JPEG/WEBP |
| Source | local file | local file | public HTTPS URL | public HTTPS URL | public HTTPS URL | local file, or URL on a verified domain | URL on a verified domain |
| Caption | title 100, description 5000 | same | 2200, ≤ 30 hashtags, ≤ 20 @tags | same | – | 2200 (`title`) | title 90, description 4000 |
| Schedule | native `publish_at` | native `publish_at` | `schedule_post` queue | queue | queue | queue | queue |
| AI label | `synthetic_media` | `synthetic_media` | caption / in-app label | – | – | `is_aigc` | `is_aigc` |

## Rate limits and quotas
- **YouTube Data API**: 10,000 units/day by default. An upload costs 1,600 units, so that's about 6 uploads/day before you request a quota increase. A read costs 1 unit and a comment reply 50. Check the current costs in the Google Cloud console's quota page.
- **Instagram**: 100 API-published posts per rolling 24 h per account (carousels count as one).
- **TikTok**: about 6 init requests/min per user token; daily creator posting caps apply (`spam_risk_too_many_posts` error).

## Recommended export
1080×1920, 30 fps, H.264 High, 8–12 Mbps, AAC 128–192 kbps 48 kHz, MP4 with `+faststart`.

```bash
ffmpeg -i in.mov -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2" -r 30 -c:v libx264 -profile:v high -b:v 10M -c:a aac -b:a 160k -ar 48000 -movflags +faststart out.mp4
```

Keep text and faces out of the bottom 20% and the right 15% of the frame, where the platform UI sits.
