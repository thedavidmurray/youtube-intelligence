"""
Abstract base class for video fetchers.

This module defines the interface that all fetcher implementations must follow,
ensuring consistent behavior across different video sources (channels, likes, RSS).
"""

from abc import ABC, abstractmethod
from typing import Optional

from ..models import VideoMetadata


class BaseFetcher(ABC):
    """
    Abstract base class for video fetchers.

    All fetcher implementations must inherit from this class and implement
    the required abstract methods. This ensures a consistent interface for
    fetching videos from different sources.
    """

    @property
    @abstractmethod
    def source_name(self) -> str:
        """
        Return the source name for this fetcher.

        Returns:
            str: Source identifier (e.g., 'channel', 'liked', 'rss')
        """
        pass

    @abstractmethod
    async def fetch(self, **kwargs) -> list[VideoMetadata]:
        """
        Fetch videos from this source.

        Args:
            **kwargs: Fetcher-specific arguments

        Returns:
            list[VideoMetadata]: List of fetched videos with metadata

        Raises:
            FetcherError: If fetching fails with non-recoverable error
        """
        pass

    def _create_video_source(self, identifier: Optional[str] = None) -> str:
        """
        Create a standardized source string.

        Args:
            identifier: Optional identifier to append to source name

        Returns:
            str: Source string (e.g., 'channel:ThePrimeagen' or 'liked')
        """
        if identifier:
            return f"{self.source_name}:{identifier}"
        return self.source_name


class FetcherError(Exception):
    """Base exception for fetcher-related errors."""

    def __init__(self, message: str, source: str, recoverable: bool = False):
        """
        Initialize FetcherError.

        Args:
            message: Error description
            source: Source name where error occurred
            recoverable: Whether the error is transient and retry might succeed
        """
        super().__init__(message)
        self.source = source
        self.recoverable = recoverable


class YtDlpNotFoundError(FetcherError):
    """Raised when yt-dlp executable is not found."""

    def __init__(self, source: str):
        super().__init__(
            message="yt-dlp not found. Install with: pip install yt-dlp",
            source=source,
            recoverable=False
        )


class ChannelFetchError(FetcherError):
    """Raised when fetching from a specific channel fails."""

    def __init__(self, channel_name: str, reason: str, recoverable: bool = True):
        super().__init__(
            message=f"Failed to fetch channel '{channel_name}': {reason}",
            source=f"channel:{channel_name}",
            recoverable=recoverable
        )
        self.channel_name = channel_name


class VideoParseError(FetcherError):
    """Raised when parsing video metadata fails."""

    def __init__(self, source: str, reason: str):
        super().__init__(
            message=f"Failed to parse video metadata: {reason}",
            source=source,
            recoverable=False
        )
