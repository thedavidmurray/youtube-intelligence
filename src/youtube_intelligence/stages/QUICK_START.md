# Claude Summarization - Quick Start

Get started with the Claude summarization stage in 5 minutes.

## Setup

### 1. Set API Key

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

Get your key: https://console.anthropic.com/

### 2. Verify Installation

```bash
PYTHONPATH=/path/to/youtube-intelligence/src python3 -c \
  "from youtube_intelligence.stages import ClaudeSummarizer; print('✓ Ready')"
```

## Basic Usage

```python
import asyncio
from youtube_intelligence.stages import ClaudeSummarizer
from youtube_intelligence.models import TranscriptChunk

async def summarize_video():
    # Initialize
    summarizer = ClaudeSummarizer()

    # Create chunks (typically from transcript extraction stage)
    chunks = [
        TranscriptChunk(
            video_id="abc123",
            chunk_index=0,
            text="Your transcript text here...",
            token_count=500,
            start_seconds=0.0,
            end_seconds=30.0
        )
    ]

    # Generate summary
    summary = await summarizer.summarize(
        video_id="abc123",
        title="Video Title",
        channel="Channel Name",
        chunks=chunks
    )

    # Use results
    print("Summary:", summary.summary)
    print("Takeaways:", summary.takeaways)
    print("Topics:", summary.topics)

    # Check cost
    stats = summarizer.get_usage_stats()
    print(f"Cost: ${stats['estimated_total_cost_usd']:.4f}")

asyncio.run(summarize_video())
```

## Run Example

```bash
PYTHONPATH=/path/to/youtube-intelligence/src python3 \
  src/youtube_intelligence/stages/example_summarize.py
```

## What You Get

```python
VideoSummary(
    summary="150-175 word overview...",
    takeaways=["Actionable insight 1", "Insight 2", ...],
    topics=["AI", "Python", "DevOps", ...],
    key_facts=["Fact 1", "Fact 2", ...]
)
```

## Cost

Typical 30-minute video: **~$0.03**

## Next Steps

- Read full docs: `README_SUMMARIZE.md`
- See implementation: `summarize.py`
- Check examples: `example_summarize.py`

## Troubleshooting

### API Key Not Set

```
ValueError: ANTHROPIC_API_KEY environment variable must be set
```

**Fix:** `export ANTHROPIC_API_KEY="sk-ant-..."`

### Rate Limited

```
429 Too Many Requests
```

**Fix:** Reduce concurrency in `ClaudeSummarizer(max_concurrent=3)`

### Import Error

```
ModuleNotFoundError: No module named 'youtube_intelligence'
```

**Fix:** Set `PYTHONPATH=/path/to/youtube-intelligence/src`

## Support

- Full documentation: `README_SUMMARIZE.md`
- Implementation summary: `IMPLEMENTATION_SUMMARY.md`
- Source code: `summarize.py`
