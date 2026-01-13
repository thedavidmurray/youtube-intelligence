"""
Example usage of TranscriptExtractor.

This script demonstrates how to extract transcripts from YouTube videos.
"""

import asyncio
import logging

from .transcript import TranscriptExtractor, get_default_cache_dir
from ..models import TranscriptSource

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


async def main():
    """Demonstrate transcript extraction."""

    # Initialize extractor
    cache_dir = get_default_cache_dir()
    extractor = TranscriptExtractor(cache_dir, timeout=120)

    # Example video IDs (replace with real ones)
    video_ids = [
        'dQw4w9WgXcQ',  # Example: Rick Astley - Never Gonna Give You Up
        # Add more video IDs here
    ]

    for video_id in video_ids:
        print(f"\n{'='*60}")
        print(f"Extracting transcript for video: {video_id}")
        print(f"URL: https://www.youtube.com/watch?v={video_id}")
        print(f"{'='*60}\n")

        # Extract transcript
        text, source = await extractor.extract(video_id)

        # Display results
        print(f"Source: {source.value}")
        print(f"Length: {len(text)} characters")
        print(f"Word count: {len(text.split())}")

        if text:
            print(f"\nFirst 200 characters:")
            print(text[:200])
            print("...")
        else:
            print("\n⚠️  No transcript available")

        # Check cache
        cache_file = cache_dir / f"{video_id}.txt"
        print(f"\nCached: {cache_file.exists()}")


if __name__ == '__main__':
    asyncio.run(main())
