# YouTube Intelligence Fetchers Module

## Overview

The fetchers module is responsible for discovering and collecting video metadata from multiple sources. It provides a unified interface for fetching videos from YouTube channels, liked videos, and future sources like RSS feeds.

## Architecture

```
fetchers/
├── base.py           # BaseFetcher abstract class + exceptions
├── channel.py        # ChannelFetcher (yt-dlp)
├── likes.py          # LikesFetcher (YouTube API)
├── unified.py        # UnifiedFetcher (orchestration)
└── __init__.py       # Public exports

Key Flow:
UnifiedFetcher → [ChannelFetcher, LikesFetcher] → Deduplicate → Registry → Pipeline
```

## Quick Start

### Simple Usage

```python
from youtube_intelligence.config import Config
from youtube_intelligence.registry import VideoRegistry
from youtube_intelligence.fetchers import fetch_all_videos

# Load config and registry
config = Config.load()
registry = VideoRegistry()

# Fetch all new videos
videos = await fetch_all_videos(config, registry)

# Process videos
for video in videos:
    print(f"{video.title} ({video.channel_name})")
```

### Advanced Usage

```python
from youtube_intelligence.fetchers import UnifiedFetcher

fetcher = UnifiedFetcher(config, registry)

# Fetch with custom options
videos = await fetcher.fetch_all(
    include_channels=True,
    include_likes=False,  # Skip likes this time
    max_videos=10
)

# Check sources
for video in videos:
    if "liked" in video.sources:
        print(f"PRIORITY: {video.title}")
```

## Components

### 1. BaseFetcher (base.py)

Abstract base class for all fetchers.

**Key Features:**
- Common interface for all fetchers
- Video source attribution
- Error handling foundation

**Exceptions:**
- `FetcherError`: Base error for all fetchers
- `YtDlpNotFoundError`: yt-dlp not installed
- `ChannelFetchError`: Channel fetch failed
- `VideoParseError`: Invalid video metadata

### 2. ChannelFetcher (channel.py)

Fetches videos from YouTube channels using yt-dlp.

**Features:**
- Uses yt-dlp subprocess for fetching
- Date filtering (lookback_days)
- Concurrent channel fetching
- Graceful error recovery

**Configuration:**
```yaml
channels:
  - name: "ThePrimeagen"
    url: "https://www.youtube.com/@ThePrimeagen"
    priority: 9
    enabled: true
```

**Usage:**
```python
from youtube_intelligence.fetchers import ChannelFetcher

fetcher = ChannelFetcher(config)
videos = await fetcher.fetch()
```

**Requirements:**
- yt-dlp installed (`brew install yt-dlp`)
- Valid YouTube channel URLs in config

### 3. LikesFetcher (likes.py)

Fetches liked videos using YouTube Data API v3.

**Features:**
- OAuth2 authentication
- Token caching for reuse
- Paginated fetching
- ISO 8601 duration parsing

**Configuration:**
- Credentials: `~/.mcp/gmail/credentials.json`
- Token cache: `~/.mcp/gmail/youtube_token.json`

**Usage:**
```python
from youtube_intelligence.fetchers import LikesFetcher

fetcher = LikesFetcher(config)
videos = await fetcher.fetch(max_results=50)
```

**Requirements:**
- YouTube Data API v3 enabled
- OAuth credentials configured
- Token cached (runs OAuth flow on first use)

### 4. UnifiedFetcher (unified.py)

**THE KEY COMPONENT** - Orchestrates all fetchers.

**Features:**
1. **Multi-Source Fetching**: Concurrent fetching from all sources
2. **Deduplication**: By video_id with source merging
3. **Priority Sorting**: Liked > channel priority > recency
4. **Registry Integration**: Automatic registration and NEW-only filtering
5. **Error Resilience**: Individual source failures don't crash system

**Usage:**
```python
from youtube_intelligence.fetchers import fetch_all_videos

# Returns only NEW videos (not already completed)
videos = await fetch_all_videos(
    config,
    registry,
    max_videos=50
)
```

**Detailed Documentation:**
See [UNIFIED_FETCHER.md](./UNIFIED_FETCHER.md) for complete details.

## Configuration

Configuration is loaded from `config/youtube_channels.yaml`:

```yaml
settings:
  lookback_days: 14              # How far back to fetch
  max_videos_per_run: 50         # Maximum videos to return

channels:
  - name: "Channel Name"
    url: "https://www.youtube.com/@handle"
    priority: 9                   # 1-10 (10 = highest)
    categories: ["Programming"]
    enabled: true
```

## Video Metadata Model

All fetchers return `VideoMetadata` objects:

```python
class VideoMetadata(BaseModel):
    video_id: str                  # 11-char YouTube ID
    title: str
    channel_id: str
    channel_name: str
    published_at: datetime
    duration_seconds: int
    description: Optional[str]
    thumbnail_url: Optional[str]
    view_count: Optional[int]
    sources: list[str]             # ["channel:Name", "liked"]
```

## Deduplication

Videos are deduplicated by `video_id`. If the same video appears from multiple sources, sources are merged:

```python
# Video from channel
video.sources = ["channel:ThePrimeagen"]

# Also liked
video.sources = ["channel:ThePrimeagen", "liked"]

# Result: Single entry with both sources
```

## Priority Sorting

Videos are sorted using a three-tier system:

1. **Liked videos**: Always first
2. **Channel priority**: From config (1-10)
3. **Recency**: More recent videos first

```python
priority = (
    -int(is_liked),              # 0 or -1
    -channel_priority,            # -10 to -1
    -published_timestamp          # Larger = more recent
)
```

## Registry Integration

All fetched videos are registered in the SQLite registry:

- **New videos**: Status set to `pending`, returned for processing
- **Existing videos**: Sources merged, NOT returned
- **Completed videos**: Filtered out, NOT returned

This ensures videos are never processed twice.

## Error Handling

### Recoverable Errors

These errors allow fetching to continue:

- Network timeouts
- Rate limits (429)
- Individual channel fetch failures
- Temporary API failures (503)

### Non-Recoverable Errors

These errors propagate to the caller:

- Authentication failures
- Missing credentials
- Invalid configuration
- Database corruption

## Testing

Run the test suite:

```bash
# Full test suite
python -m src.youtube_intelligence.fetchers.test_unified

# Simple example
python src/youtube_intelligence/fetchers/example_usage.py
```

## Performance

### Concurrency
- Channel + likes fetch in parallel
- Total time: MAX(channel_time, likes_time) + overhead
- Typical: 2-5 seconds for 50 videos

### Memory
- ~1KB per video
- Safe for thousands of videos
- All-in-memory deduplication

### Database
- One INSERT/UPDATE per video
- Transactional for consistency
- Indexed for fast lookups

## Common Patterns

### Pattern 1: Fetch and Process

```python
config = Config.load()
registry = VideoRegistry()

videos = await fetch_all_videos(config, registry)
for video in videos:
    registry.mark_processing_started(video.video_id)
    try:
        await process_video(video)
        registry.mark_processing_completed(video.video_id, ...)
    except Exception as e:
        registry.update_status(video.video_id, 'failed', str(e))
```

### Pattern 2: Filtered Fetching

```python
# Only fetch from channels
videos = await fetch_all_videos(
    config,
    registry,
    include_channels=True,
    include_likes=False
)

# Only fetch liked videos
videos = await fetch_all_videos(
    config,
    registry,
    include_channels=False,
    include_likes=True
)
```

### Pattern 3: Priority-Based Processing

```python
videos = await fetch_all_videos(config, registry)

# Videos are already sorted by priority
for video in videos:
    if "liked" in video.sources:
        # Process liked videos with higher urgency
        await process_immediately(video)
    else:
        # Queue others for later
        await queue_for_processing(video)
```

## Troubleshooting

### No Videos Returned

**Problem**: `fetch_all_videos()` returns empty list

**Solutions:**
1. Check registry - all videos may be completed
2. Verify channels are enabled in config
3. Check lookback window (increase `lookback_days`)
4. Review error logs

```python
# Check registry stats
stats = registry.get_stats()
print(f"Completed: {stats['status_counts'].get('completed', 0)}")

# Reset stale videos
registry.reset_stale_processing(timeout_minutes=60)
```

### Authentication Errors

**Problem**: YouTube API authentication fails

**Solutions:**
1. Check credentials file exists: `~/.mcp/gmail/credentials.json`
2. Delete token and re-authenticate: `rm ~/.mcp/gmail/youtube_token.json`
3. Verify YouTube Data API is enabled in Google Cloud Console
4. Check OAuth consent screen configuration

### yt-dlp Not Found

**Problem**: ChannelFetcher fails with `YtDlpNotFoundError`

**Solutions:**
```bash
# Install yt-dlp
brew install yt-dlp

# Or with pip
pip install yt-dlp

# Verify installation
yt-dlp --version
```

## File Structure

```
fetchers/
├── __init__.py                              # Exports
├── base.py                                  # Base classes
├── channel.py                               # Channel fetcher
├── likes.py                                 # Likes fetcher
├── unified.py                               # Unified fetcher
├── test_unified.py                          # Test suite
├── example_usage.py                         # Simple example
├── README.md                                # This file
├── UNIFIED_FETCHER.md                       # Detailed docs
└── UNIFIED_IMPLEMENTATION_SUMMARY.md        # Implementation notes
```

## API Reference

### fetch_all_videos()

```python
async def fetch_all_videos(
    config: Config,
    registry: VideoRegistry,
    include_channels: bool = True,
    include_likes: bool = True,
    max_videos: Optional[int] = None
) -> list[VideoMetadata]
```

Convenience function for fetching all videos.

### UnifiedFetcher

```python
class UnifiedFetcher:
    def __init__(self, config: Config, registry: VideoRegistry)

    async def fetch_all(
        self,
        include_channels: bool = True,
        include_likes: bool = True,
        max_videos: Optional[int] = None
    ) -> list[VideoMetadata]
```

Main orchestration class.

### ChannelFetcher

```python
class ChannelFetcher(BaseFetcher):
    def __init__(self, config: Config)

    async def fetch(
        self,
        channels: Optional[list[ChannelConfig]] = None
    ) -> list[VideoMetadata]
```

Fetches from YouTube channels.

### LikesFetcher

```python
class LikesFetcher(BaseFetcher):
    def __init__(
        self,
        config: Config,
        token_path: Optional[Path] = None
    )

    async def fetch(
        self,
        max_results: int = 50,
        since_days: Optional[int] = None
    ) -> list[VideoMetadata]
```

Fetches liked videos.

## Next Steps

1. **Test the fetchers**: Run `test_unified.py`
2. **Try the example**: Run `example_usage.py`
3. **Integrate with pipeline**: Use in main processing loop
4. **Monitor performance**: Check registry stats

## Related Documentation

- [UNIFIED_FETCHER.md](./UNIFIED_FETCHER.md) - Detailed unified fetcher docs
- [UNIFIED_IMPLEMENTATION_SUMMARY.md](./UNIFIED_IMPLEMENTATION_SUMMARY.md) - Implementation notes
- [README_LIKES.md](./README_LIKES.md) - Likes fetcher setup guide

## Support

For issues or questions:
1. Check logs for error messages
2. Review troubleshooting section
3. Verify configuration is correct
4. Test individual fetchers separately

## Summary

The fetchers module provides a robust, multi-source video discovery system with:

- Concurrent fetching from multiple sources
- Intelligent deduplication
- Priority-based sorting
- SQLite registry integration
- Graceful error handling
- Comprehensive testing and documentation

Use `fetch_all_videos()` for most cases. See [UNIFIED_FETCHER.md](./UNIFIED_FETCHER.md) for advanced usage.
