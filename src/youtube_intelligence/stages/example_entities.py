"""
Example usage of EntityExtractor for the YouTube Intelligence Pipeline.

Demonstrates:
1. Basic entity extraction from text
2. Pattern-only extraction (no LLM)
3. Full extraction with LLM
4. Statistics tracking
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from .entities import EntityExtractor


async def main():
    """Run entity extraction examples."""

    # Sample transcript with various entity types
    sample_transcript = """
    Today I want to show you how to build a RAG system using Claude Code and ChromaDB.

    First, install the dependencies:
    pip install anthropic chromadb
    npm install @anthropic-ai/sdk

    The architecture is based on the paper at arxiv.org/abs/2301.00234 which discusses
    retrieval augmented generation techniques.

    I learned this from Andrej Karpathy's tutorial and Dario Amodei's talk on AI agents.

    Check out the full code at github.com/anthropics/anthropic-cookbook

    Key concepts we'll cover:
    - Semantic chunking
    - Vector embeddings
    - Prompt engineering
    - Agentic workflows

    We'll use Docker for deployment and PostgreSQL for persistence.
    You can also use Pinecone or Weaviate as alternatives to ChromaDB.

    For the LLM, we're using Claude Sonnet 4 from Anthropic, but you could also
    use GPT-4 or Llama 3 depending on your needs.
    """

    sample_title = "Building a Production RAG System with Claude & ChromaDB"

    print("=" * 80)
    print("Entity Extraction Example")
    print("=" * 80)

    # Initialize extractor
    print("\nInitializing EntityExtractor...")
    try:
        extractor = EntityExtractor(max_concurrent=3)
    except ValueError as e:
        print(f"Error: {e}")
        print("\nPlease set ANTHROPIC_API_KEY environment variable:")
        print("  export ANTHROPIC_API_KEY='your-api-key-here'")
        return

    # Example 1: Pattern-only extraction (fast, no API calls)
    print("\n" + "-" * 80)
    print("Example 1: Pattern-only extraction (no LLM)")
    print("-" * 80)

    entities_pattern = await extractor.extract(
        transcript=sample_transcript,
        title=sample_title,
        use_llm=False
    )

    print("\nExtracted entities (patterns only):")
    for category, items in entities_pattern.items():
        if items:
            print(f"\n{category.upper()} ({len(items)}):")
            for item in items[:5]:  # Show first 5
                print(f"  - {item}")
            if len(items) > 5:
                print(f"  ... and {len(items) - 5} more")

    # Example 2: Full extraction with LLM
    print("\n" + "-" * 80)
    print("Example 2: Full extraction with LLM (more comprehensive)")
    print("-" * 80)

    entities_full = await extractor.extract(
        transcript=sample_transcript,
        title=sample_title,
        use_llm=True
    )

    print("\nExtracted entities (patterns + LLM):")
    for category, items in entities_full.items():
        if items:
            print(f"\n{category.upper()} ({len(items)}):")
            for item in items[:10]:  # Show first 10
                print(f"  - {item}")
            if len(items) > 10:
                print(f"  ... and {len(items) - 10} more")

    # Example 3: Statistics
    print("\n" + "-" * 80)
    print("Example 3: Extraction statistics")
    print("-" * 80)

    stats = extractor.get_statistics()
    print("\nStatistics:")
    print(f"  Total extractions: {stats['total_extractions']}")
    print(f"  LLM used: {stats['llm_used']}")
    print(f"  Pattern only: {stats['pattern_only']}")
    print(f"  Total input tokens: {stats['total_input_tokens']:,}")
    print(f"  Total output tokens: {stats['total_output_tokens']:,}")
    if stats['llm_used'] > 0:
        print(f"  Avg input tokens per call: {stats['avg_input_tokens']:,}")
        print(f"  Avg output tokens per call: {stats['avg_output_tokens']:,}")

    # Cost estimation (rough approximation)
    if stats['llm_used'] > 0:
        # Claude Haiku pricing (approximate as of Jan 2025)
        input_cost = stats['total_input_tokens'] / 1_000_000 * 0.80  # $0.80 per 1M tokens
        output_cost = stats['total_output_tokens'] / 1_000_000 * 4.00  # $4.00 per 1M tokens
        total_cost = input_cost + output_cost
        print(f"\n  Estimated cost: ${total_cost:.4f}")

    print("\n" + "=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
