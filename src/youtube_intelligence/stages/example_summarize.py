"""
Example usage of the ClaudeSummarizer.

This script demonstrates how to use the summarization stage with sample data.
"""

import asyncio
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ..models import TranscriptChunk
from .summarize import ClaudeSummarizer


async def main():
    """Example summarization workflow."""

    # Sample transcript chunks (from a hypothetical AI tutorial video)
    chunks = [
        TranscriptChunk(
            video_id="dQw4w9WgXcQ",
            chunk_index=0,
            text="""
            Today we're going to talk about building production-ready LLM applications.
            The key insight is that you need to think about rate limiting, retries, and
            cost tracking from day one. Many developers skip these fundamentals and run
            into issues later. We'll cover the Claude API, which offers both Haiku for
            fast cheap calls and Sonnet for high-quality synthesis.
            """,
            token_count=120,
            start_seconds=0.0,
            end_seconds=30.0
        ),
        TranscriptChunk(
            video_id="dQw4w9WgXcQ",
            chunk_index=1,
            text="""
            The architecture I recommend is a two-layer approach. Use Haiku to process
            individual chunks in parallel - it's 20x cheaper than Sonnet. Then use Sonnet
            once to synthesize all the facts into a coherent summary. This gives you
            the best of both worlds: speed and quality. You can also implement exponential
            backoff for retries to handle transient failures.
            """,
            token_count=115,
            start_seconds=30.0,
            end_seconds=60.0
        ),
        TranscriptChunk(
            video_id="dQw4w9WgXcQ",
            chunk_index=2,
            text="""
            For cost tracking, always monitor input and output tokens separately.
            Anthropic charges different rates for each. Use structured logging to track
            every API call. This helps you identify expensive operations and optimize
            your prompts. I've seen teams reduce costs by 60% just by tuning their
            chunking strategy and using the right model for each task.
            """,
            token_count=110,
            start_seconds=60.0,
            end_seconds=90.0
        )
    ]

    # Initialize summarizer
    print("Initializing ClaudeSummarizer...")
    summarizer = ClaudeSummarizer(max_concurrent=3)

    # Generate summary
    print("\nGenerating summary...")
    print("This will make API calls to Claude (Haiku + Sonnet)")
    print("Ensure ANTHROPIC_API_KEY environment variable is set\n")

    try:
        summary = await summarizer.summarize(
            video_id="dQw4w9WgXcQ",
            title="Building Production LLM Applications",
            channel="AI Engineering",
            chunks=chunks
        )

        # Display results
        print("=" * 80)
        print("SUMMARY RESULTS")
        print("=" * 80)
        print(f"\nVideo: {summary.video_id}")
        print(f"Model: {summary.model_used}")
        print(f"Generated: {summary.generated_at}")

        print(f"\n📝 SUMMARY ({len(summary.summary)} chars):")
        print(summary.summary)

        print(f"\n💡 TAKEAWAYS ({len(summary.takeaways)}):")
        for i, takeaway in enumerate(summary.takeaways, 1):
            print(f"  {i}. {takeaway}")

        print(f"\n🏷️  TOPICS ({len(summary.topics)}):")
        print(f"  {', '.join(summary.topics)}")

        print(f"\n🔍 KEY FACTS ({len(summary.key_facts)}):")
        for i, fact in enumerate(summary.key_facts, 1):
            print(f"  {i}. {fact}")

        # Usage stats
        print("\n" + "=" * 80)
        print("API USAGE STATS")
        print("=" * 80)
        stats = summarizer.get_usage_stats()
        print(f"Total tokens: {stats['total_tokens']:,}")
        print(f"  Input:  {stats['total_input_tokens']:,}")
        print(f"  Output: {stats['total_output_tokens']:,}")
        print(f"Haiku requests:  {stats['haiku_requests']}")
        print(f"Sonnet requests: {stats['sonnet_requests']}")
        print(f"\nEstimated cost: ${stats['estimated_total_cost_usd']:.4f}")
        print("  Haiku:  ${:.4f}".format(stats['estimated_haiku_cost_usd']))
        print("  Sonnet: ${:.4f}".format(stats['estimated_sonnet_cost_usd']))

    except ValueError as e:
        print(f"\n❌ Configuration error: {e}")
        print("\nMake sure to set ANTHROPIC_API_KEY:")
        print("  export ANTHROPIC_API_KEY='your-api-key'")
        return 1

    except Exception as e:
        print(f"\n❌ Error during summarization: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
