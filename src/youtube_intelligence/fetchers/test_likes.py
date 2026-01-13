#!/usr/bin/env python3
"""
Test script for LikesFetcher.

Run with: python -m src.youtube_intelligence.fetchers.test_likes
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from src.youtube_intelligence.config import Config
from src.youtube_intelligence.fetchers import LikesFetcher


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


async def main():
    """Test LikesFetcher."""
    print("=" * 60)
    print("Testing LikesFetcher")
    print("=" * 60)

    # Load config
    try:
        config = Config.load()
        print(f"✓ Loaded config (lookback_days: {config.settings.lookback_days})")
    except Exception as e:
        print(f"✗ Failed to load config: {e}")
        return 1

    # Initialize fetcher
    fetcher = LikesFetcher(config)
    print("✓ Initialized LikesFetcher")

    # Fetch videos
    try:
        print("\nFetching up to 5 liked videos...")
        videos = await fetcher.fetch(max_results=5, since_days=30)
        print(f"✓ Fetched {len(videos)} videos")

        # Display results
        if videos:
            print("\nResults:")
            print("-" * 60)
            for i, video in enumerate(videos, 1):
                print(f"\n{i}. {video.title}")
                print(f"   Channel: {video.channel_name}")
                print(f"   Duration: {video.duration_formatted}")
                print(f"   Published: {video.published_at.date()}")
                print(f"   Views: {video.view_count:,}")
                print(f"   URL: {video.url}")
                print(f"   Sources: {', '.join(video.sources)}")
        else:
            print("\nNo videos fetched (may be filtered by date cutoff)")

        print("\n" + "=" * 60)
        print("Test completed successfully!")
        return 0

    except Exception as e:
        print(f"\n✗ Error fetching videos: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
