"""
Fetchers module for YouTube Intelligence Pipeline.

This module provides video fetchers for different sources:
- ChannelFetcher: Fetch from configured YouTube channels
- LikesFetcher: Fetch from liked videos (requires authentication)
- UnifiedFetcher: Orchestrates all fetchers

All fetchers inherit from BaseFetcher and return VideoMetadata objects.
"""

from .base import (
    BaseFetcher,
    FetcherError,
    YtDlpNotFoundError,
    ChannelFetchError,
    VideoParseError
)
from .channel import ChannelFetcher
from .likes import LikesFetcher, fetch_liked_videos
from .unified import UnifiedFetcher, fetch_all_videos

__all__ = [
    # Base classes
    'BaseFetcher',
    'FetcherError',
    'YtDlpNotFoundError',
    'ChannelFetchError',
    'VideoParseError',
    # Implementations
    'ChannelFetcher',
    'LikesFetcher',
    'UnifiedFetcher',
    # Convenience functions
    'fetch_liked_videos',
    'fetch_all_videos',
]
