# Unified Fetcher Documentation

## Overview

The `UnifiedFetcher` is the central orchestration component for video discovery in the YouTube Intelligence Pipeline. It coordinates multiple fetchers, handles deduplication, manages priority-based sorting, and integrates with the SQLite registry.

## Architecture

```
UnifiedFetcher
├── ChannelFetcher (yt-dlp)
├── LikesFetcher (YouTube API)
└── Future: RSS Fetcher

Flow:
1. Fetch from all sources concurrently
2. Deduplicate by video_id
3. Merge sources for duplicate videos
4. Register all videos in SQLite
5. Filter to only NEW videos (not completed)
6. Sort by priority (liked > channel priority > recency)
7. Return limited results
```

## Key Features

### 1. Multi-Source Fetching

Fetches from multiple sources concurrently using `asyncio.gather()`:

```python
videos = await fetch_all_videos(
    config,
    registry,
    include_channels=True,  # Fetch from subscribed channels
    include_likes=True,     # Fetch from liked videos
    max_videos=50           # Limit results
)
```

### 2. Deduplication

Videos are deduplicated by `video_id`. If the same video appears from multiple sources, sources are merged:

```python
# Video appears in both channel and likes
video.sources = ["channel:ThePrimeagen", "liked"]
```

### 3. Priority-Based Sorting

Videos are sorted using a three-tier priority system:

1. **Liked videos first**: Videos from liked playlist get highest priority
2. **Channel priority**: Channels have configurable priority (1-10)
3. **Recency**: More recent videos ranked higher

```python
# Priority calculation
priority_score = (
    -int(is_liked),              # 0 or -1 (liked first)
    -channel_priority,            # -10 to -1 (higher first)
    -published_at.timestamp()     # Negative for descending
)
```

### 4. SQLite Registry Integration

All fetched videos are registered in the SQLite registry:

- **New videos**: Status set to `pending`, returned for processing
- **Existing videos**: Sources merged, NOT returned
- **Completed videos**: Skipped, NOT returned

This ensures videos are never processed twice.

### 5. Graceful Error Handling

Individual fetcher failures don't stop the entire process:

```python
# If channel fetcher fails, likes still succeed
results = await asyncio.gather(*tasks, return_exceptions=True)
for result in results:
    if isinstance(result, Exception):
        logger.error(f"Fetcher failed: {result}")
        continue  # Continue with other sources
```

## Usage Examples

### Basic Usage

```python
from youtube_intelligence.config import Config
from youtube_intelligence.registry import VideoRegistry
from youtube_intelligence.fetchers import fetch_all_videos

# Load configuration and registry
config = Config.load()
registry = VideoRegistry()

# Fetch all videos
videos = await fetch_all_videos(config, registry)

print(f"Found {len(videos)} new videos to process")
for video in videos:
    print(f"- [{', '.join(video.sources)}] {video.title}")
```

### Advanced Usage

```python
from youtube_intelligence.fetchers import UnifiedFetcher

# Create fetcher
fetcher = UnifiedFetcher(config, registry)

# Fetch with custom options
videos = await fetcher.fetch_all(
    include_channels=True,
    include_likes=False,  # Skip likes this time
    max_videos=10         # Limit to 10 videos
)

# Check priority
for video in videos:
    is_liked = "liked" in video.sources
    channel_priority = fetcher._get_channel_priority(video.channel_name)
    print(f"{video.title}: liked={is_liked}, priority={channel_priority}")
```

### Integration with Pipeline

```python
from youtube_intelligence.pipeline import process_videos

# Fetch new videos
videos = await fetch_all_videos(config, registry, max_videos=50)

# Process them through the pipeline
for video in videos:
    try:
        await process_videos(video, config, registry)
    except Exception as e:
        logger.error(f"Failed to process {video.video_id}: {e}")
```

## Configuration

The unified fetcher uses settings from `youtube_channels.yaml`:

```yaml
settings:
  lookback_days: 14              # How far back to look for videos
  max_videos_per_run: 50         # Maximum videos to return

channels:
  - name: "ThePrimeagen"
    url: "https://www.youtube.com/@ThePrimeagen"
    priority: 9                   # High priority (1-10)
    categories: ["Programming"]
    enabled: true

  - name: "Fireship"
    url: "https://www.youtube.com/@Fireship"
    priority: 8
    categories: ["Web Dev"]
    enabled: true
```

## Deduplication Logic

### Source Merging

When a video is found from multiple sources:

```python
# First seen from channel
video.sources = ["channel:ThePrimeagen"]

# Also found in likes
video.sources = ["channel:ThePrimeagen", "liked"]

# Result: Single entry with merged sources
```

### Registry Deduplication

The SQLite registry handles deduplication across runs:

```python
# Run 1: Video is new
registry.register_video(video)  # Returns True (new)
# Video is added to pending queue

# Run 2: Same video seen again
registry.register_video(video)  # Returns False (existing)
# Video is NOT returned for processing
```

## Priority Sorting Details

### Priority Calculation

```python
def priority_score(video):
    # 1. Check if liked (highest priority)
    is_liked = "liked" in video.sources

    # 2. Get channel priority from config
    channel_priority = config.get_channel_priority(video.channel_name)

    # 3. Get recency (timestamp)
    timestamp = video.published_at.timestamp()

    # Return tuple (all negative for descending sort)
    return (
        -int(is_liked),        # 0 or -1
        -channel_priority,      # -10 to -1
        -timestamp              # Larger = more recent
    )
```

### Priority Examples

| Video | Liked | Channel Priority | Published | Score | Rank |
|-------|-------|------------------|-----------|-------|------|
| A     | Yes   | 5                | 2026-01-10 | (-1, -5, -timestamp) | 1 |
| B     | Yes   | 3                | 2026-01-09 | (-1, -3, -timestamp) | 2 |
| C     | No    | 10               | 2026-01-12 | (0, -10, -timestamp) | 3 |
| D     | No    | 8                | 2026-01-11 | (0, -8, -timestamp)  | 4 |

All liked videos appear first, then sorted by channel priority, then by date.

## Performance Characteristics

### Concurrency

- Fetchers run in parallel using `asyncio.gather()`
- Channel fetcher: ~2-5 seconds per channel
- Likes fetcher: ~1-3 seconds for 50 videos
- **Total time**: MAX(channel_time, likes_time) + dedup/sorting overhead

### Memory Usage

- Stores all fetched videos in memory during deduplication
- Typical: 50-100 videos × ~1KB each = 50-100KB
- Safe for thousands of videos

### Database Operations

- One `INSERT OR UPDATE` per video (bulk-friendly)
- Uses transactions for consistency
- Indexed queries for fast lookups

## Error Handling

### Recoverable Errors

These errors allow the fetcher to continue with other sources:

- Network timeouts
- Rate limits (429)
- Temporary API failures (503)
- Individual channel fetch failures

```python
try:
    videos = await self.channel_fetcher.fetch()
except Exception as e:
    logger.error(f"Channel fetch failed: {e}")
    return []  # Return empty list, don't crash
```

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

# Or use pytest
pytest src/youtube_intelligence/fetchers/test_unified.py -v
```

Test coverage includes:

- Multi-source fetching
- Deduplication logic
- Source merging
- Priority sorting
- Registry integration
- Error handling
- Convenience functions

## Future Enhancements

### Planned Features

1. **RSS Fetcher Integration**
   - Add RSS feed support for channels without API access
   - Merge RSS videos into unified pipeline

2. **Smart Caching**
   - Cache channel results for X minutes
   - Avoid re-fetching same channels

3. **Rate Limit Management**
   - Track API quota usage
   - Adaptive backoff on rate limits
   - Priority-based quota allocation

4. **Incremental Fetching**
   - Use `last_seen_at` timestamps
   - Only fetch videos newer than last run
   - Reduce API calls by 80%+

5. **Parallel Channel Fetching**
   - Fetch channels in parallel (not sequential)
   - Use semaphore to limit concurrency

## API Reference

### UnifiedFetcher

```python
class UnifiedFetcher:
    def __init__(self, config: Config, registry: VideoRegistry):
        """Initialize with config and registry."""

    async def fetch_all(
        self,
        include_channels: bool = True,
        include_likes: bool = True,
        max_videos: Optional[int] = None
    ) -> list[VideoMetadata]:
        """Fetch from all sources, deduplicate, and return new videos."""
```

### Convenience Function

```python
async def fetch_all_videos(
    config: Config,
    registry: VideoRegistry,
    **kwargs
) -> list[VideoMetadata]:
    """Convenience function to fetch all videos."""
```

## Troubleshooting

### No Videos Returned

**Problem**: `fetch_all()` returns empty list

**Causes**:
1. All videos already processed (check registry)
2. No new videos in lookback window
3. All sources disabled in config
4. Fetcher errors (check logs)

**Solution**:
```python
# Check registry stats
stats = registry.get_stats()
print(f"Total videos: {stats['total_videos']}")
print(f"Completed: {stats['status_counts'].get('completed', 0)}")

# Reset stale processing
registry.reset_stale_processing(timeout_minutes=60)
```

### Duplicate Videos

**Problem**: Same video processed multiple times

**Causes**:
1. Registry not being checked properly
2. Video ID mismatch
3. Race condition in concurrent processing

**Solution**:
- Ensure `register_video()` is called before processing
- Check video IDs are 11-character strings
- Use registry locks for concurrent access

### Slow Fetching

**Problem**: Fetching takes too long

**Causes**:
1. Too many channels configured
2. Network latency
3. Sequential fetching

**Solution**:
```yaml
# Reduce lookback window
settings:
  lookback_days: 7  # Instead of 14

# Disable slow channels
channels:
  - name: "SlowChannel"
    enabled: false  # Skip this one
```

## Integration Points

### With Registry

```python
# Unified fetcher automatically:
1. Registers all fetched videos
2. Merges sources for duplicates
3. Returns only NEW videos
4. Filters out completed videos
```

### With Pipeline

```python
# Typical integration
videos = await fetch_all_videos(config, registry)
for video in videos:
    registry.mark_processing_started(video.video_id)
    result = await process_video(video)
    registry.mark_processing_completed(
        video.video_id,
        transcript_source=result.transcript_source,
        transcript_words=result.word_count,
        summary_words=len(result.summary.split())
    )
```

### With Digest Generator

```python
# For weekly digest
videos = registry.get_videos_for_digest(
    since_date=datetime.now() - timedelta(days=7)
)
digest = generate_digest(videos, config)
```

## Summary

The `UnifiedFetcher` is the backbone of video discovery in the YouTube Intelligence Pipeline. It:

- Fetches from multiple sources concurrently
- Deduplicates videos by ID
- Merges sources for better context
- Sorts by intelligent priority system
- Integrates seamlessly with SQLite registry
- Handles errors gracefully
- Returns only NEW videos ready for processing

Use `fetch_all_videos()` for most cases, or instantiate `UnifiedFetcher` directly for advanced control.
