#!/usr/bin/env python3
"""
Simple example demonstrating UnifiedFetcher usage.

This script shows the most common usage pattern for the unified fetcher.
"""

import asyncio
import logging
from ..config import Config
from ..registry import VideoRegistry
from . import fetch_all_videos

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    """Fetch and display new videos from all sources."""

    # Load configuration
    config = Config.load()
    logger.info(f"Loaded config with {len(config.channels)} channels")

    # Initialize registry
    registry = VideoRegistry()

    # Fetch all new videos (deduped, sorted, registered)
    logger.info("Fetching videos from all sources...")
    videos = await fetch_all_videos(
        config,
        registry,
        include_channels=True,
        include_likes=True,
        max_videos=20  # Limit to 20 videos
    )

    # Display results
    if not videos:
        logger.info("No new videos found")
        return

    logger.info(f"\nFound {len(videos)} new videos:\n")

    for i, video in enumerate(videos, 1):
        # Show source badges
        sources_str = ', '.join(video.sources)

        # Format output
        print(f"{i:2d}. [{sources_str}]")
        print(f"    {video.title}")
        print(f"    {video.channel_name} • {video.duration_formatted} • {video.published_at.date()}")
        print()

    # Show registry stats
    stats = registry.get_stats()
    logger.info(f"Registry stats:")
    logger.info(f"  Total videos: {stats['total_videos']}")
    logger.info(f"  Pending: {stats['status_counts'].get('pending', 0)}")
    logger.info(f"  Completed: {stats['status_counts'].get('completed', 0)}")


if __name__ == '__main__':
    asyncio.run(main())
