# LikesFetcher Implementation

## Overview

`LikesFetcher` retrieves videos from a user's YouTube liked videos playlist using the YouTube Data API v3 with OAuth2 authentication.

## Features

- **OAuth2 Authentication**: Uses existing token at `~/.mcp/gmail/youtube_token.json`
- **Token Refresh**: Automatically refreshes expired tokens
- **Date Filtering**: Filters videos by publish date (configurable lookback)
- **Pagination**: Handles YouTube API pagination automatically
- **Duration Parsing**: Converts ISO 8601 durations to seconds
- **Error Handling**: Distinguishes recoverable vs non-recoverable errors

## Usage

### Basic Usage

```python
from src.youtube_intelligence.config import Config
from src.youtube_intelligence.fetchers import LikesFetcher

# Load configuration
config = Config.load()

# Initialize fetcher
fetcher = LikesFetcher(config)

# Fetch up to 50 videos from last 14 days
videos = await fetcher.fetch(max_results=50, since_days=14)

for video in videos:
    print(f"{video.title} - {video.channel_name}")
```

### Convenience Function

```python
from src.youtube_intelligence.fetchers import fetch_liked_videos

# Quick fetch with defaults
videos = await fetch_liked_videos(config, max_results=20)
```

### Custom Token Path

```python
from pathlib import Path

fetcher = LikesFetcher(
    config,
    token_path=Path("/custom/path/to/token.json")
)
```

## Configuration

The fetcher uses these config settings:

- `config.settings.lookback_days`: Default days to look back (if `since_days` not specified)
- Token path: Defaults to `~/.mcp/gmail/youtube_token.json`
- Credentials path: Defaults to `~/.mcp/gmail/credentials.json`

## Authentication Flow

1. **Existing Token**: If token exists and is valid, use it
2. **Refresh Token**: If token expired but has refresh token, refresh it
3. **OAuth Flow**: If no token or refresh fails, start OAuth flow
4. **Save Token**: Save new/refreshed token for future use

## Error Handling

The fetcher raises `FetcherError` with these properties:

- `message`: Human-readable error description
- `source`: Always "liked" for this fetcher
- `recoverable`: Boolean indicating if retry might succeed

### Recoverable Errors

- Rate limiting (HTTP 429)
- Temporary server errors (HTTP 500, 503)

### Non-Recoverable Errors

- Missing credentials file
- Authentication failure
- Invalid API response
- Network errors

## Date Filtering

**Important**: YouTube API doesn't provide "liked at" timestamps. The fetcher filters by video **publish date**, not when the video was liked.

```python
# Fetch videos published in last 30 days
videos = await fetcher.fetch(since_days=30)

# Use config default (lookback_days)
videos = await fetcher.fetch()
```

## API Quota Usage

Each fetch operation uses:
- ~1 quota unit per API call
- Maximum 50 videos per page
- Typical run: 2-10 quota units depending on max_results

YouTube API quota limit: 10,000 units per day

## Output Format

Returns list of `VideoMetadata` objects with:

```python
VideoMetadata(
    video_id="dQw4w9WgXcQ",
    title="Never Gonna Give You Up",
    channel_id="UCuAXFkgsw1L7xaCfnd5JJOw",
    channel_name="Rick Astley",
    published_at=datetime(2009, 10, 25, tzinfo=timezone.utc),
    duration_seconds=213,
    description="Official music video...",
    thumbnail_url="https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
    view_count=1234567890,
    sources=["liked"]
)
```

## Testing

Run the test script:

```bash
python -m src.youtube_intelligence.fetchers.test_likes
```

This will:
1. Load configuration
2. Initialize fetcher
3. Fetch 5 liked videos
4. Display results with metadata

## Dependencies

Required packages:
- `google-auth`
- `google-auth-oauthlib`
- `google-auth-httplib2`
- `google-api-python-client`

Install with:
```bash
pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
```

## Integration with Pipeline

The LikesFetcher integrates with the YouTube Intelligence Pipeline:

1. **Fetch Stage**: Retrieves liked videos
2. **Storage Stage**: Videos are deduplicated and stored
3. **Transcript Stage**: Transcripts are fetched for each video
4. **Digest Stage**: Videos included in weekly digest

## Troubleshooting

### "No credentials file found"

Create OAuth credentials:
1. Go to Google Cloud Console
2. Enable YouTube Data API v3
3. Create OAuth 2.0 credentials
4. Download as `credentials.json`
5. Place in `~/.mcp/gmail/credentials.json`

### "Authentication failed"

Delete existing token and re-authenticate:
```bash
rm ~/.mcp/gmail/youtube_token.json
python -m src.youtube_intelligence.fetchers.test_likes
```

### "No videos fetched"

Check date filter:
- Videos filtered by publish date, not like date
- Increase `since_days` or remove date filter
- Verify you have liked videos in the specified timeframe

### Rate Limiting

If hitting rate limits:
- Reduce `max_results`
- Add delay between runs
- Check quota usage in Google Cloud Console
