# Transcript Extraction Stage

## Overview

The transcript extraction stage extracts video transcripts from YouTube videos using yt-dlp with intelligent fallback strategies. It handles VTT parsing, deduplication, caching, and error handling.

## Features

- **Priority-based extraction**: Manual captions → Auto-generated → Description fallback
- **Multi-language support**: Tries both `en` and `en-US` language codes
- **VTT parsing**: Cleanly extracts text from VTT subtitle files
- **Deduplication**: Removes duplicate lines common in auto-generated captions
- **Caching**: Saves transcripts to disk to avoid re-fetching
- **Async execution**: Non-blocking yt-dlp calls with configurable timeout
- **Graceful degradation**: Returns empty string with FAILED source if all methods fail

## Installation

Requires `yt-dlp` to be installed:

```bash
brew install yt-dlp  # macOS
# or
pip install yt-dlp
```

## Usage

### Basic Usage

```python
import asyncio
from pathlib import Path
from youtube_intelligence.stages import extract_transcript

# Extract transcript for a single video
video_id = "dQw4w9WgXcQ"
text, source = await extract_transcript(video_id)

print(f"Source: {source}")
print(f"Length: {len(text)} characters")
print(text[:200])  # First 200 characters
```

### Using TranscriptExtractor Class

```python
from pathlib import Path
from youtube_intelligence.stages import TranscriptExtractor

# Initialize with custom cache directory and timeout
cache_dir = Path('/path/to/youtube-intelligence/data/transcripts')
extractor = TranscriptExtractor(cache_dir, timeout=120)

# Extract transcript
text, source = await extractor.extract(video_id)
```

### Batch Processing

```python
import asyncio
from youtube_intelligence.stages import TranscriptExtractor

async def process_videos(video_ids: list[str]):
    extractor = TranscriptExtractor(cache_dir)

    tasks = [extractor.extract(vid) for vid in video_ids]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    for video_id, result in zip(video_ids, results):
        if isinstance(result, Exception):
            print(f"Failed: {video_id} - {result}")
        else:
            text, source = result
            print(f"Success: {video_id} - {source.value} - {len(text)} chars")

# Run batch processing
video_ids = ["dQw4w9WgXcQ", "jNQXAC9IVRw", "9bZkp7q19f0"]
asyncio.run(process_videos(video_ids))
```

## Extraction Priority Chain

The extractor follows this priority order:

1. **Cache Check**: If transcript exists in cache, return immediately
2. **Manual Captions**: Try to extract official/manual captions (highest quality)
   - Language priority: `en` → `en-US`
3. **Auto-Generated Captions**: Try auto-generated captions (medium quality)
   - Language priority: `en` → `en-US`
4. **Video Description**: Use video description as last resort (low quality)
5. **Failure**: Return empty string with `TranscriptSource.FAILED`

## TranscriptSource Enum

```python
class TranscriptSource(str, Enum):
    MANUAL = "manual"          # Manual/official captions (best quality)
    AUTO = "auto"              # Auto-generated captions (good quality)
    WHISPER = "whisper"        # Whisper API transcription (not used here)
    DESCRIPTION = "description" # Video description fallback (low quality)
    CACHED = "cached"          # Previously fetched transcript
    FAILED = "failed"          # All extraction methods failed
```

## VTT Parsing

The VTT parser removes:

- VTT headers (`WEBVTT`, `Kind:`, `Language:`)
- Timestamps (`00:00:00.000 --> 00:00:05.000`)
- Cue identifiers (numeric IDs)
- Positioning tags (`<c>`, `</c>`, `<v Speaker>`, `align:start`)
- Duplicate consecutive lines (common in auto-captions)

Example:

```vtt
WEBVTT
Kind: captions
Language: en

00:00:00.000 --> 00:00:05.000
Hello world

00:00:05.000 --> 00:00:10.000
This is a test
```

Becomes:

```
Hello world This is a test
```

## Text Cleaning

The cleaner:

- Decodes HTML entities (`&amp;` → `&`, `&quot;` → `"`)
- Removes control characters (`\x00-\x1f`, `\x7f-\x9f`)
- Normalizes whitespace (multiple spaces → single space)
- Strips leading/trailing whitespace

## Caching

Transcripts are cached to disk to avoid repeated yt-dlp calls:

- **Location**: `/path/to/youtube-intelligence/data/transcripts/`
- **Filename format**: `{video_id}.txt`
- **Encoding**: UTF-8
- **Cache check**: Happens first in extraction chain

### Cache Management

```python
from pathlib import Path

cache_dir = Path('/path/to/youtube-intelligence/data/transcripts')

# Clear cache for specific video
(cache_dir / f"{video_id}.txt").unlink(missing_ok=True)

# Clear all cache
for cache_file in cache_dir.glob("*.txt"):
    cache_file.unlink()

# Check cache size
total_size = sum(f.stat().st_size for f in cache_dir.glob("*.txt"))
print(f"Cache size: {total_size / 1024 / 1024:.2f} MB")
```

## Error Handling

The extractor handles errors gracefully:

- **Timeout**: Commands timeout after specified duration (default: 120s)
- **Missing captions**: Falls back to next priority level
- **Network errors**: Logged and handled, returns FAILED source
- **Parsing errors**: Logged, returns empty string
- **Cache errors**: Logged, continues with extraction

All errors are logged at appropriate levels:
- `logger.debug()`: Expected failures (e.g., no manual captions)
- `logger.warning()`: Unexpected issues (e.g., cache write failure)
- `logger.info()`: Success cases

## Performance

- **Cache hit**: < 10ms (file read only)
- **Manual captions**: 2-5 seconds (yt-dlp download)
- **Auto captions**: 3-6 seconds (yt-dlp download)
- **Description fallback**: 1-2 seconds (yt-dlp metadata only)
- **Timeout**: 120 seconds (configurable)

### Optimization Tips

1. **Batch processing**: Use `asyncio.gather()` for parallel extraction
2. **Cache warming**: Pre-fetch transcripts for known videos
3. **Timeout tuning**: Reduce timeout for quick failures on missing captions
4. **Language restriction**: Only try `en` if you don't need `en-US`

## Integration with Pipeline

The transcript stage integrates with the YouTube Intelligence Pipeline:

```python
from youtube_intelligence.stages import TranscriptExtractor
from youtube_intelligence.models import TranscriptResult

async def process_video(video_id: str) -> TranscriptResult:
    extractor = TranscriptExtractor(cache_dir)
    text, source = await extractor.extract(video_id)

    return TranscriptResult(
        video_id=video_id,
        text=text,
        source=source,
        language="en",
        word_count=len(text.split())
    )
```

## Testing

Run the example script:

```bash
python -m src.youtube_intelligence.stages.transcript_example
```

Or test with a specific video:

```python
import asyncio
from youtube_intelligence.stages import extract_transcript

async def test():
    video_id = "dQw4w9WgXcQ"
    text, source = await extract_transcript(video_id)
    print(f"Source: {source.value}")
    print(f"Length: {len(text)} chars")
    print(f"Preview: {text[:100]}...")

asyncio.run(test())
```

## Troubleshooting

### "yt-dlp not found"

Install yt-dlp:
```bash
brew install yt-dlp  # macOS
pip install yt-dlp   # Python
```

### "Timeout after 120s"

Increase timeout:
```python
extractor = TranscriptExtractor(cache_dir, timeout=300)  # 5 minutes
```

### "No captions available"

Check if video has captions:
```bash
yt-dlp --list-subs https://www.youtube.com/watch?v=VIDEO_ID
```

### "Permission denied" on cache directory

Create directory with correct permissions:
```bash
mkdir -p /path/to/youtube-intelligence/data/transcripts
chmod 755 /path/to/youtube-intelligence/data/transcripts
```

## Future Enhancements

Potential improvements:

1. **Whisper integration**: Use OpenAI Whisper API for videos without captions
2. **Multi-language support**: Extract transcripts in multiple languages
3. **Timestamp preservation**: Keep timestamps for video segment analysis
4. **Quality scoring**: Rate transcript quality (manual > auto > description)
5. **Retry logic**: Exponential backoff for transient failures
6. **Metrics**: Track cache hit rate, extraction times, failure reasons

## References

- [yt-dlp documentation](https://github.com/yt-dlp/yt-dlp)
- [WebVTT specification](https://www.w3.org/TR/webvtt1/)
- [YouTube Data API](https://developers.google.com/youtube/v3)
