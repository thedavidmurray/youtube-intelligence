"""
Unified fetcher for YouTube Intelligence Pipeline.

Orchestrates multiple video fetchers (channels, likes, RSS) with deduplication,
priority-based sorting, and SQLite registry integration.
"""

import asyncio
import logging
from typing import Optional

from ..models import VideoMetadata as PydanticVideoMetadata
from ..registry import VideoMetadata as RegistryVideoMetadata
from ..config import Config
from ..registry import VideoRegistry
from .base import BaseFetcher
from .channel import ChannelFetcher
from .likes import LikesFetcher

logger = logging.getLogger(__name__)


class UnifiedFetcher:
    """
    Orchestrates multiple video fetchers and handles deduplication.

    Key responsibilities:
    1. Fetch from all sources (channels + likes + future RSS)
    2. Deduplicate by video_id
    3. Merge sources when same video appears multiple times
    4. Register videos in the SQLite registry
    5. Return only NEW videos (not already completed in registry)
    """

    def __init__(self, config: Config, registry: VideoRegistry):
        """
        Initialize UnifiedFetcher.

        Args:
            config: Pipeline configuration
            registry: SQLite video registry
        """
        self.config = config
        self.registry = registry
        self.channel_fetcher = ChannelFetcher(config)
        self.likes_fetcher = LikesFetcher(config)

    async def fetch_all(
        self,
        include_channels: bool = True,
        include_likes: bool = True,
        max_videos: Optional[int] = None
    ) -> list[PydanticVideoMetadata]:
        """
        Fetch from all enabled sources, deduplicate, and register.

        Returns only NEW videos that need processing (not already completed).

        Args:
            include_channels: Fetch from channel subscriptions
            include_likes: Fetch from liked videos
            max_videos: Maximum videos to return (None for all)

        Returns:
            List of VideoMetadata objects that need processing
        """
        all_videos: dict[str, PydanticVideoMetadata] = {}  # video_id -> VideoMetadata

        # Fetch from all sources concurrently
        tasks = []
        if include_channels:
            tasks.append(self._fetch_channels())
        if include_likes:
            tasks.append(self._fetch_likes())

        if not tasks:
            logger.warning("No sources enabled for fetching")
            return []

        logger.info(f"Fetching from {len(tasks)} source(s)")
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Merge results with source tracking
        for i, result in enumerate(results):
            source_name = "channels" if i == 0 and include_channels else "likes"

            if isinstance(result, Exception):
                logger.error(f"Fetcher '{source_name}' failed: {result}")
                continue

            if not isinstance(result, list):
                logger.warning(f"Unexpected result type from '{source_name}': {type(result)}")
                continue

            logger.info(f"Source '{source_name}' returned {len(result)} videos")
            for video in result:
                self._merge_video(all_videos, video)

        logger.info(f"Total unique videos after deduplication: {len(all_videos)}")

        # Register all videos in registry (handles existing + new)
        new_videos = []
        for video in all_videos.values():
            # Convert Pydantic model to registry dataclass
            registry_video = self._convert_to_registry_metadata(video)
            is_new = self.registry.register_video(registry_video)

            if is_new:
                new_videos.append(video)

        logger.info(
            f"Registry update complete: {len(all_videos)} total, "
            f"{len(new_videos)} new, "
            f"{len(all_videos) - len(new_videos)} existing"
        )

        # Sort by priority (channel priority + liked bonus)
        new_videos = self._sort_by_priority(new_videos)

        if max_videos:
            new_videos = new_videos[:max_videos]
            logger.info(f"Limited to {max_videos} videos")

        logger.info(f"Returning {len(new_videos)} new videos for processing")
        return new_videos

    def _merge_video(self, all_videos: dict, video: PydanticVideoMetadata):
        """
        Merge video sources if already exists.

        Args:
            all_videos: Dictionary of video_id -> VideoMetadata
            video: New video to merge
        """
        if video.video_id in all_videos:
            existing = all_videos[video.video_id]
            # Merge sources (avoid duplicates)
            for source in video.sources:
                if source not in existing.sources:
                    existing.sources.append(source)

            logger.debug(
                f"Merged sources for {video.video_id}: {existing.sources}"
            )
        else:
            all_videos[video.video_id] = video

    def _sort_by_priority(self, videos: list[PydanticVideoMetadata]) -> list[PydanticVideoMetadata]:
        """
        Sort videos by priority: liked > channel priority > recency.

        Priority rules:
        1. Videos from liked videos get highest priority
        2. Then sort by channel priority (from config)
        3. Finally sort by published date (most recent first)

        Args:
            videos: List of videos to sort

        Returns:
            Sorted list of videos
        """
        def priority_score(v: PydanticVideoMetadata) -> tuple:
            # Check if video is liked
            is_liked = any(s == "liked" for s in v.sources)

            # Get channel priority from config
            channel_priority = self._get_channel_priority(v.channel_name)

            return (
                -int(is_liked),  # liked first (negative for descending)
                -channel_priority,  # higher priority first
                -v.published_at.timestamp()  # more recent first
            )

        sorted_videos = sorted(videos, key=priority_score)

        logger.debug(
            f"Priority breakdown: "
            f"{sum(1 for v in sorted_videos if 'liked' in v.sources)} liked, "
            f"{len(sorted_videos)} total"
        )

        return sorted_videos

    def _get_channel_priority(self, channel_name: str) -> int:
        """
        Get priority for a channel from config.

        Args:
            channel_name: Channel display name

        Returns:
            Priority value (1-10, default 5)
        """
        for ch in self.config.channels:
            if ch.name.lower() == channel_name.lower():
                return ch.priority
        return 5  # default priority

    def _convert_to_registry_metadata(self, video: PydanticVideoMetadata) -> RegistryVideoMetadata:
        """
        Convert Pydantic VideoMetadata to registry dataclass.

        Args:
            video: Pydantic VideoMetadata object

        Returns:
            Registry VideoMetadata dataclass
        """
        return RegistryVideoMetadata(
            video_id=video.video_id,
            title=video.title,
            channel_id=video.channel_id,
            channel_name=video.channel_name,
            published_at=video.published_at,
            duration_seconds=video.duration_seconds,
            thumbnail_url=video.thumbnail_url,
            sources=video.sources
        )

    async def _fetch_channels(self) -> list[PydanticVideoMetadata]:
        """
        Fetch from all enabled channels.

        Returns:
            List of VideoMetadata objects from channels
        """
        try:
            videos = await self.channel_fetcher.fetch()
            logger.info(f"Channel fetcher returned {len(videos)} videos")
            return videos
        except Exception as e:
            logger.error(f"Channel fetch failed: {e}", exc_info=True)
            return []

    async def _fetch_likes(self) -> list[PydanticVideoMetadata]:
        """
        Fetch liked videos.

        Returns:
            List of VideoMetadata objects from liked videos
        """
        try:
            # Use max_results from config
            max_results = self.config.settings.max_videos_per_run
            videos = await self.likes_fetcher.fetch(max_results=max_results)
            logger.info(f"Likes fetcher returned {len(videos)} videos")
            return videos
        except Exception as e:
            logger.error(f"Likes fetch failed: {e}", exc_info=True)
            return []


# Convenience function
async def fetch_all_videos(
    config: Config,
    registry: VideoRegistry,
    **kwargs
) -> list[PydanticVideoMetadata]:
    """
    Convenience function to fetch all videos.

    Args:
        config: Pipeline configuration
        registry: Video registry
        **kwargs: Additional arguments passed to UnifiedFetcher.fetch_all()

    Returns:
        List of new VideoMetadata objects ready for processing

    Example:
        >>> config = Config.load()
        >>> registry = VideoRegistry()
        >>> videos = await fetch_all_videos(config, registry, max_videos=10)
        >>> print(f"Found {len(videos)} new videos to process")
    """
    fetcher = UnifiedFetcher(config, registry)
    return await fetcher.fetch_all(**kwargs)
