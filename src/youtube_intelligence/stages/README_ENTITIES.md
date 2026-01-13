# Entity Extraction Stage

Extracts structured entities from YouTube video transcripts for the Intelligence Pipeline.

## Overview

The `EntityExtractor` uses a **hybrid approach** combining:
1. **Regex patterns** - Fast, deterministic extraction of well-structured entities
2. **Claude Haiku** - Comprehensive extraction of nuanced entities (names, concepts)

This two-tier approach balances **speed** and **cost** with **accuracy**.

## Extracted Entity Types

| Category | Examples | Extraction Method |
|----------|----------|-------------------|
| **tools** | Docker, PyTorch, ChromaDB, FastAPI | Patterns + LLM |
| **repos** | anthropics/claude-code, yt-dlp/yt-dlp | Patterns + LLM |
| **papers** | arxiv.org/abs/2301.00234 | Patterns + LLM |
| **people** | Andrej Karpathy, Dario Amodei | LLM only |
| **concepts** | RAG, agentic coding, semantic chunking | LLM only |

## Pattern Recognition

The extractor automatically recognizes:

- **GitHub URLs**: `github.com/user/repo`
- **arXiv papers**: `arxiv.org/abs/XXXX.XXXXX`
- **npm packages**: `npm install package-name`
- **pip packages**: `pip install package-name`
- **PyPI links**: `pypi.org/project/package-name`
- **Common tools**: 60+ popular tools/frameworks (Docker, React, PyTorch, etc.)

## Usage

### Basic Usage

```python
import asyncio
from youtube_intelligence.stages import EntityExtractor

async def extract_entities():
    # Initialize (requires ANTHROPIC_API_KEY env var)
    extractor = EntityExtractor(max_concurrent=5)

    # Extract from transcript
    entities = await extractor.extract(
        transcript="Today we'll build a RAG system using ChromaDB...",
        title="Building RAG with ChromaDB",
        use_llm=True  # Enable LLM extraction (recommended)
    )

    # Access results
    print(f"Tools: {entities['tools']}")
    print(f"Repos: {entities['repos']}")
    print(f"Papers: {entities['papers']}")
    print(f"People: {entities['people']}")
    print(f"Concepts: {entities['concepts']}")

asyncio.run(extract_entities())
```

### Pattern-Only Mode (No API Calls)

For fast extraction without LLM:

```python
entities = await extractor.extract(
    transcript=transcript,
    title=title,
    use_llm=False  # Pattern matching only
)
```

### Statistics Tracking

Monitor extraction performance and costs:

```python
stats = extractor.get_statistics()
print(f"Total extractions: {stats['total_extractions']}")
print(f"LLM used: {stats['llm_used']}")
print(f"Total input tokens: {stats['total_input_tokens']}")
print(f"Avg tokens per call: {stats['avg_input_tokens']}")

# Rough cost estimation
input_cost = stats['total_input_tokens'] / 1_000_000 * 0.80  # $0.80/M tokens
output_cost = stats['total_output_tokens'] / 1_000_000 * 4.00  # $4.00/M tokens
total_cost = input_cost + output_cost
print(f"Estimated cost: ${total_cost:.4f}")
```

## Example Output

For a video about building RAG systems:

```python
{
    "tools": [
        "anthropic",
        "chromadb",
        "docker",
        "fastapi",
        "postgresql",
        "pytorch"
    ],
    "repos": [
        "anthropics/anthropic-cookbook",
        "chroma-core/chroma"
    ],
    "papers": [
        "arxiv.org/abs/2301.00234"
    ],
    "people": [
        "Andrej Karpathy",
        "Dario Amodei"
    ],
    "concepts": [
        "agentic workflows",
        "prompt engineering",
        "retrieval augmented generation",
        "semantic chunking",
        "vector embeddings"
    ]
}
```

## Configuration

### Environment Variables

```bash
export ANTHROPIC_API_KEY='your-api-key-here'
```

### Constructor Parameters

```python
EntityExtractor(
    max_concurrent=5  # Max concurrent API requests (default: 5)
)
```

### Class Constants

```python
HAIKU_MODEL = "claude-3-5-haiku-latest"  # Model used
MAX_TOKENS = 1024                         # Max tokens per response
MAX_REQUESTS_PER_SECOND = 10              # Rate limit
```

## Features

### Deduplication

Entities are deduplicated **case-insensitively**:
- "Docker" and "docker" → "Docker" (prefers LLM casing)
- "PyTorch" and "pytorch" → "PyTorch" (longer version preferred)

### Error Handling

- **Graceful degradation**: Falls back to pattern-only if LLM fails
- **Retry logic**: 3 attempts with exponential backoff (via `@async_retry`)
- **Rate limiting**: Respects API rate limits automatically
- **Comprehensive logging**: All failures logged with context

### Performance

- **Pattern extraction**: ~1ms per video
- **LLM extraction**: ~2-5s per video (parallel processing)
- **Token usage**: ~3000 input tokens, ~200 output tokens per video
- **Cost**: ~$0.0012 per video with Claude Haiku

## Integration with Pipeline

```python
from youtube_intelligence.stages import (
    TranscriptExtractor,
    EntityExtractor
)

# Extract transcript
transcript_extractor = TranscriptExtractor()
transcript = await transcript_extractor.extract(video_id)

# Extract entities
entity_extractor = EntityExtractor()
entities = await entity_extractor.extract(
    transcript=transcript.text,
    title=video_metadata.title
)

# Store in VideoSummary model
summary = VideoSummary(
    video_id=video_id,
    summary="...",
    takeaways=[...],
    topics=[...],
    key_facts=[...],
    entities=entities,  # ← Entity extraction result
    generated_at=datetime.now(),
    model_used="claude-3-5-haiku-latest"
)
```

## Extending the Extractor

### Adding New Pattern Types

```python
# Add to class constants
CUSTOM_PATTERN = r'your-regex-pattern-here'

# Add to _extract_patterns method
custom_matches = re.finditer(self.CUSTOM_PATTERN, text, re.IGNORECASE)
for match in custom_matches:
    item = match.group(1)
    if item not in entities["category"]:
        entities["category"].append(item)
```

### Adding New Tool Keywords

```python
TOOL_KEYWORDS = {
    'docker', 'kubernetes', 'postgres', 'redis',
    # Add your tools here:
    'newtool', 'anothertool', 'framework-x'
}
```

## Testing

Run the example to verify functionality:

```bash
cd src/youtube_intelligence/stages
python3 example_entities.py
```

Without API key (pattern-only test):

```bash
python3 -c "
import sys; sys.path.insert(0, '/path/to/src')
from youtube_intelligence.stages.entities import EntityExtractor
import os; os.environ['ANTHROPIC_API_KEY'] = 'test'
extractor = EntityExtractor()
result = extractor._extract_patterns('pip install chromadb github.com/user/repo')
print(result)
"
```

## Common Issues

### Missing API Key

```
ValueError: ANTHROPIC_API_KEY environment variable must be set
```

**Solution**: Set the environment variable:
```bash
export ANTHROPIC_API_KEY='your-key-here'
```

### Rate Limit Errors

The extractor automatically handles rate limits with:
- Semaphore-based request limiting
- Exponential backoff retries
- Request queuing

If you still hit rate limits, reduce `max_concurrent`:

```python
extractor = EntityExtractor(max_concurrent=2)  # Slower but safer
```

### JSON Parse Errors

If LLM returns invalid JSON:
- Automatically retried up to 3 times
- Falls back to pattern-only extraction
- Logged as warning for monitoring

## Performance Tips

1. **Use pattern-only mode** for initial testing/development
2. **Batch process videos** to amortize API overhead
3. **Monitor token usage** via `get_statistics()`
4. **Cache results** to avoid re-extraction
5. **Adjust max_concurrent** based on rate limits

## Roadmap

Future enhancements:

- [ ] Add support for more entity types (companies, products, APIs)
- [ ] Implement confidence scoring per entity
- [ ] Add entity relationship extraction (X uses Y)
- [ ] Support custom entity schemas via config
- [ ] Add entity validation/disambiguation
- [ ] Implement entity caching layer

---

**Related Files:**
- Implementation: `entities.py`
- Example: `example_entities.py`
- Models: `../models.py` (VideoSummary entity field)
- Retry logic: `../retry.py`
