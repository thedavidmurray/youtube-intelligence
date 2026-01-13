#!/usr/bin/env python3
"""
Test script for UnifiedFetcher.

This script demonstrates the unified fetcher's capabilities:
- Concurrent fetching from multiple sources
- Deduplication by video_id
- Source merging for videos appearing in multiple places
- Priority-based sorting (liked > channel priority > recency)
- SQLite registry integration
"""

import asyncio
import logging
from pathlib import Path

from ..config import Config
from ..registry import VideoRegistry
from .unified import UnifiedFetcher, fetch_all_videos


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def test_unified_fetcher():
    """Test the unified fetcher with channels and likes."""

    logger.info("=== Starting UnifiedFetcher Test ===")

    # Load configuration
    try:
        config = Config.load()
        logger.info(f"Loaded config with {len(config.channels)} channels")
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        return

    # Initialize registry
    registry = VideoRegistry()
    logger.info("Initialized video registry")

    # Test 1: Fetch from all sources
    logger.info("\n--- Test 1: Fetch from all sources ---")
    try:
        fetcher = UnifiedFetcher(config, registry)
        videos = await fetcher.fetch_all(
            include_channels=True,
            include_likes=True,
            max_videos=10
        )

        logger.info(f"Fetched {len(videos)} new videos")

        # Display results
        for i, video in enumerate(videos, 1):
            logger.info(
                f"{i}. [{', '.join(video.sources)}] {video.title} "
                f"({video.channel_name}, {video.duration_formatted})"
            )

    except Exception as e:
        logger.error(f"Fetch failed: {e}", exc_info=True)

    # Test 2: Fetch channels only
    logger.info("\n--- Test 2: Fetch channels only ---")
    try:
        videos = await fetcher.fetch_all(
            include_channels=True,
            include_likes=False,
            max_videos=5
        )
        logger.info(f"Fetched {len(videos)} videos from channels only")

    except Exception as e:
        logger.error(f"Channel-only fetch failed: {e}", exc_info=True)

    # Test 3: Fetch likes only
    logger.info("\n--- Test 3: Fetch likes only ---")
    try:
        videos = await fetcher.fetch_all(
            include_channels=False,
            include_likes=True,
            max_videos=5
        )
        logger.info(f"Fetched {len(videos)} videos from likes only")

    except Exception as e:
        logger.error(f"Likes-only fetch failed: {e}", exc_info=True)

    # Test 4: Convenience function
    logger.info("\n--- Test 4: Convenience function ---")
    try:
        videos = await fetch_all_videos(
            config,
            registry,
            max_videos=3
        )
        logger.info(f"Convenience function returned {len(videos)} videos")

    except Exception as e:
        logger.error(f"Convenience function failed: {e}", exc_info=True)

    # Show registry stats
    logger.info("\n--- Registry Statistics ---")
    stats = registry.get_stats()
    logger.info(f"Total videos in registry: {stats['total_videos']}")
    logger.info(f"Status counts: {stats['status_counts']}")
    logger.info(f"Recent completed: {stats['recent_completed']}")

    logger.info("\n=== UnifiedFetcher Test Complete ===")


async def test_deduplication():
    """Test deduplication and source merging."""

    logger.info("\n=== Testing Deduplication ===")

    config = Config.load()
    registry = VideoRegistry()
    fetcher = UnifiedFetcher(config, registry)

    # Fetch from all sources (should have duplicates)
    all_videos = {}

    # Simulate fetching from multiple sources
    channels = await fetcher._fetch_channels()
    likes = await fetcher._fetch_likes()

    logger.info(f"Channel videos: {len(channels)}")
    logger.info(f"Liked videos: {len(likes)}")

    # Merge manually to see deduplication
    for video in channels:
        fetcher._merge_video(all_videos, video)

    before_likes = len(all_videos)

    for video in likes:
        fetcher._merge_video(all_videos, video)

    after_likes = len(all_videos)
    duplicates = len(channels) + len(likes) - len(all_videos)

    logger.info(f"Total unique videos: {len(all_videos)}")
    logger.info(f"Videos before merging likes: {before_likes}")
    logger.info(f"Videos after merging likes: {after_likes}")
    logger.info(f"Duplicates found: {duplicates}")

    # Show videos with multiple sources
    multi_source = [v for v in all_videos.values() if len(v.sources) > 1]
    if multi_source:
        logger.info(f"\nVideos from multiple sources ({len(multi_source)}):")
        for video in multi_source[:5]:  # Show first 5
            logger.info(f"  - {video.title} [{', '.join(video.sources)}]")


async def test_priority_sorting():
    """Test priority-based sorting."""

    logger.info("\n=== Testing Priority Sorting ===")

    config = Config.load()
    registry = VideoRegistry()
    fetcher = UnifiedFetcher(config, registry)

    videos = await fetcher.fetch_all(max_videos=20)

    logger.info(f"Fetched {len(videos)} videos in priority order:")

    for i, video in enumerate(videos, 1):
        is_liked = "liked" in video.sources
        priority = fetcher._get_channel_priority(video.channel_name)

        logger.info(
            f"{i}. [{'LIKED' if is_liked else f'P{priority}'}] "
            f"{video.channel_name}: {video.title[:50]}..."
        )


if __name__ == '__main__':
    # Run all tests
    asyncio.run(test_unified_fetcher())
    asyncio.run(test_deduplication())
    asyncio.run(test_priority_sorting())
