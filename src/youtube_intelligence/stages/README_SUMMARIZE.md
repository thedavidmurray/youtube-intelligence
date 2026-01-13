# Claude Summarization Stage

Multi-layer summarization using Claude Haiku (fast) and Sonnet (quality) models.

## Architecture

The summarization follows a two-layer approach:

```
┌─────────────────────────────────────────────┐
│  Video Transcript (chunked)                 │
└─────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────┐
│  LAYER 1: Fact Extraction (Haiku)          │
│  - Process chunks in parallel               │
│  - Extract 3-5 facts per chunk              │
│  - Fast and cheap (~$0.25/1M tokens)        │
└─────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────┐
│  LAYER 2: Summary Synthesis (Sonnet)       │
│  - Generate 150-175 word summary            │
│  - Extract 3-5 actionable takeaways         │
│  - Identify 3-5 topic tags                  │
│  - High quality (~$3/1M tokens)             │
└─────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────┐
│  VideoSummary Output                        │
│  - summary, takeaways, topics, key_facts    │
└─────────────────────────────────────────────┘
```

## Usage

### Basic Usage

```python
import asyncio
from youtube_intelligence.stages import ClaudeSummarizer
from youtube_intelligence.models import TranscriptChunk

async def main():
    # Initialize summarizer
    summarizer = ClaudeSummarizer(max_concurrent=5)

    # Prepare transcript chunks
    chunks = [
        TranscriptChunk(
            video_id="abc123",
            chunk_index=0,
            text="Your transcript text here...",
            token_count=500,
            start_seconds=0.0,
            end_seconds=30.0
        ),
        # ... more chunks
    ]

    # Generate summary
    summary = await summarizer.summarize(
        video_id="abc123",
        title="How to Build Production LLM Apps",
        channel="Engineering Channel",
        chunks=chunks
    )

    # Access results
    print(summary.summary)
    print(summary.takeaways)
    print(summary.topics)
    print(summary.key_facts)

    # Check usage stats
    stats = summarizer.get_usage_stats()
    print(f"Cost: ${stats['estimated_total_cost_usd']:.4f}")

asyncio.run(main())
```

### Configuration

#### Environment Variables

```bash
# Required: Anthropic API key
export ANTHROPIC_API_KEY="sk-ant-..."
```

Get your API key from https://console.anthropic.com/

#### Parameters

```python
ClaudeSummarizer(
    max_concurrent=5  # Max parallel API requests (default: 5)
)
```

## Features

### Rate Limiting

- **10 requests/second** limit (configurable via `MAX_REQUESTS_PER_SECOND`)
- Uses `asyncio.Semaphore` for concurrency control
- Smooth request distribution to avoid bursts

### Retry Logic

- **3 attempts** with exponential backoff
- Base delay: 1 second
- Max delay: 60 seconds
- Handles transient API failures

### Cost Tracking

Track usage in real-time:

```python
stats = summarizer.get_usage_stats()

# Returns:
{
    "total_input_tokens": 15000,
    "total_output_tokens": 2000,
    "total_tokens": 17000,
    "haiku_requests": 10,
    "sonnet_requests": 1,
    "estimated_haiku_cost_usd": 0.0063,
    "estimated_sonnet_cost_usd": 0.0750,
    "estimated_total_cost_usd": 0.0813
}
```

### Error Handling

All API errors are logged and retried:

```python
try:
    summary = await summarizer.summarize(...)
except ValueError as e:
    # Configuration error (missing API key, empty chunks, etc.)
    print(f"Config error: {e}")
except Exception as e:
    # API failure after retries
    print(f"API error: {e}")
```

## Output Format

### VideoSummary Object

```python
VideoSummary(
    video_id="abc123",
    summary="150-175 word comprehensive summary...",
    takeaways=[
        "Use exponential backoff for API retries",
        "Monitor token usage for cost optimization",
        "Implement rate limiting from day one"
    ],
    topics=["AI", "LLM", "API Design", "Cost Optimization"],
    key_facts=[
        "Haiku is 20x cheaper than Sonnet",
        "Two-layer architecture balances speed and quality",
        "Exponential backoff prevents API throttling"
    ],
    generated_at=datetime.utcnow(),
    model_used="claude-3-5-haiku-latest,claude-sonnet-4-20250514"
)
```

## Cost Analysis

### Typical 30-Minute Video

Assumptions:
- ~15,000 words transcript
- 10 chunks (1,500 words each)
- ~2,000 tokens per chunk

**Layer 1 (Haiku):**
- Input: 10 chunks × 2,000 tokens = 20,000 tokens
- Output: 10 chunks × 100 tokens = 1,000 tokens
- Cost: ~$0.006

**Layer 2 (Sonnet):**
- Input: 100 facts × 50 tokens = 5,000 tokens
- Output: 500 tokens (summary + takeaways + topics)
- Cost: ~$0.023

**Total: ~$0.029 per video**

### Cost Optimization Tips

1. **Chunk size**: Larger chunks = fewer API calls
2. **Fact extraction**: Tune prompt to get exactly 3-5 facts (not more)
3. **Model selection**: Use Haiku for bulk processing, Sonnet only for synthesis
4. **Caching**: Cache summaries to avoid re-processing

## Models Used

### Claude 3.5 Haiku (Latest)

- **Purpose**: Fact extraction from chunks
- **Pricing**: $0.25/1M input, $1.25/1M output
- **Speed**: ~1-2 seconds per chunk
- **Temperature**: 0.3 (factual extraction)

### Claude Sonnet 4 (20250514)

- **Purpose**: Summary synthesis
- **Pricing**: $3/1M input, $15/1M output
- **Speed**: ~3-5 seconds per video
- **Temperature**: 0.5 (creative synthesis)

## Prompts

### Fact Extraction Prompt

```
Extract 3-5 key facts from this transcript segment.
Be specific and include any mentioned tools, techniques, or insights.

Transcript:
{chunk_text}

Output as a bullet list of facts.
```

### Summary Generation Prompt

```
You are summarizing a YouTube video for a technical audience.

Video: {title} by {channel}

Key facts extracted from the transcript:
{facts}

Generate:
1. A 150-175 word summary capturing the main points
2. 3-5 actionable takeaways (things the viewer should do or remember)
3. 3-5 topic tags (e.g., AI, Python, Machine Learning, DevOps)

Format as JSON:
{"summary": "...", "takeaways": ["...", "..."], "topics": ["...", "..."]}
```

## Logging

All operations are logged for debugging and monitoring:

```python
import logging

# Enable debug logging
logging.basicConfig(level=logging.DEBUG)

# Or configure specific logger
logger = logging.getLogger('youtube_intelligence.stages.summarize')
logger.setLevel(logging.INFO)
```

Log levels:
- **DEBUG**: Individual API calls, token counts
- **INFO**: Summary generation progress, usage stats
- **WARNING**: Retry attempts
- **ERROR**: Failed API calls, invalid responses

## Example Output

See `example_summarize.py` for a runnable example:

```bash
PYTHONPATH=/path/to/youtube-intelligence/src python3 \
  src/youtube_intelligence/stages/example_summarize.py
```

## Performance

### Benchmarks (M3 Max, 100 Mbps)

- **Fact extraction**: ~1.5s per chunk (parallel)
- **Summary synthesis**: ~3.5s per video
- **Total time (10 chunks)**: ~5s (with parallelism)

### Scalability

- **Concurrency**: Handles 5-10 parallel videos
- **Rate limiting**: Stays within Anthropic API limits
- **Memory**: <100MB per summarizer instance

## Integration

### With Pipeline

```python
from youtube_intelligence.pipeline import Pipeline
from youtube_intelligence.stages import ClaudeSummarizer

pipeline = Pipeline()
pipeline.add_stage("summarize", ClaudeSummarizer())

# Process video
result = await pipeline.run(video_id="abc123")
```

### With Storage

```python
from youtube_intelligence.storage import VideoStorage

storage = VideoStorage()
summarizer = ClaudeSummarizer()

# Generate and store summary
summary = await summarizer.summarize(...)
await storage.store_summary(summary)
```

## Troubleshooting

### "ANTHROPIC_API_KEY not set"

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

### "Rate limit exceeded"

Reduce `max_concurrent` parameter:

```python
summarizer = ClaudeSummarizer(max_concurrent=3)
```

### "Invalid JSON response"

Sonnet occasionally returns malformed JSON. The code handles markdown code blocks:

```python
# Automatic handling in _generate_summary()
if json_text.startswith('```'):
    json_text = '\n'.join(json_text.split('\n')[1:-1])
```

### High costs

Check usage stats regularly:

```python
summarizer.log_usage_stats()
```

Optimize:
- Reduce chunk count (larger chunks)
- Tune fact extraction prompt (fewer facts)
- Cache results to avoid re-processing

## Future Enhancements

- [ ] Entity extraction (tools, repos, papers, people)
- [ ] Multi-language support
- [ ] Custom prompts per channel/topic
- [ ] Summary quality scoring
- [ ] Batch processing for efficiency
- [ ] Cost budgets and alerts

## References

- [Anthropic API Documentation](https://docs.anthropic.com/)
- [Claude Model Pricing](https://www.anthropic.com/pricing)
- [YouTube Intelligence Pipeline](../README.md)
