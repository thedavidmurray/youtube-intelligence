"""
Channel fetcher using yt-dlp.

This module implements video fetching from configured YouTube channels using
the yt-dlp command-line tool. It handles date filtering, error recovery, and
metadata extraction.
"""

import asyncio
import json
import logging
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from ..config import Config, ChannelConfig
from ..models import VideoMetadata
from .base import BaseFetcher, ChannelFetchError, YtDlpNotFoundError, VideoParseError

logger = logging.getLogger(__name__)


class ChannelFetcher(BaseFetcher):
    """
    Fetcher for YouTube channel videos using yt-dlp.

    This fetcher:
    1. Uses yt-dlp subprocess to fetch video metadata
    2. Filters by date (lookback_days from config)
    3. Handles errors gracefully (continues on channel failure)
    4. Returns VideoMetadata objects with proper source attribution
    """

    def __init__(self, config: Config):
        """
        Initialize ChannelFetcher.

        Args:
            config: Configuration object containing channel list and settings
        """
        self.config = config
        self._yt_dlp_path: Optional[str] = None

    @property
    def source_name(self) -> str:
        """Return source name for channel fetcher."""
        return "channel"

    async def fetch(self, channels: Optional[list[ChannelConfig]] = None) -> list[VideoMetadata]:
        """
        Fetch videos from configured channels.

        Args:
            channels: Optional list of channels to fetch. If None, uses all enabled channels from config.

        Returns:
            list[VideoMetadata]: All fetched videos from all channels

        Raises:
            YtDlpNotFoundError: If yt-dlp executable is not found
        """
        # Verify yt-dlp is available
        self._verify_yt_dlp()

        # Get channels to process
        channels_to_fetch = channels if channels is not None else self.config.get_enabled_channels()

        if not channels_to_fetch:
            logger.warning("No channels configured or all channels disabled")
            return []

        logger.info(f"Fetching from {len(channels_to_fetch)} channels")

        # Fetch from all channels concurrently
        all_videos: list[VideoMetadata] = []
        results = await asyncio.gather(
            *[self._fetch_channel(channel) for channel in channels_to_fetch],
            return_exceptions=True
        )

        # Process results and handle errors
        for i, result in enumerate(results):
            channel = channels_to_fetch[i]

            if isinstance(result, Exception):
                if isinstance(result, ChannelFetchError) and result.recoverable:
                    logger.warning(f"Recoverable error for channel '{channel.name}': {result}")
                else:
                    logger.error(f"Failed to fetch channel '{channel.name}': {result}")
            elif isinstance(result, list):
                logger.info(f"Fetched {len(result)} videos from '{channel.name}'")
                all_videos.extend(result)

        logger.info(f"Total videos fetched: {len(all_videos)}")
        return all_videos

    async def _fetch_channel(self, channel: ChannelConfig) -> list[VideoMetadata]:
        """
        Fetch videos from a single channel.

        Args:
            channel: Channel configuration

        Returns:
            list[VideoMetadata]: Videos from this channel

        Raises:
            ChannelFetchError: If fetching fails
        """
        logger.info(f"Fetching channel: {channel.name} ({channel.url})")

        try:
            # Calculate date filter
            cutoff_date = datetime.now() - timedelta(days=self.config.settings.lookback_days)
            date_filter = cutoff_date.strftime("%Y%m%d")

            # Build yt-dlp command
            cmd = [
                self._yt_dlp_path,
                "--flat-playlist",
                "--print-json",
                f"--dateafter={date_filter}",
                "--playlist-end=20",  # Limit to 20 most recent videos
                "--no-warnings",
                channel.url
            ]

            # Run yt-dlp with proper environment (include homebrew path)
            env = os.environ.copy()
            env['PATH'] = f"/opt/homebrew/bin:{env.get('PATH', '')}"

            logger.debug(f"Running command: {' '.join(cmd)}")

            # Run subprocess
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,  # 2 minute timeout
                env=env
            )

            if result.returncode != 0:
                error_msg = result.stderr.strip() or result.stdout.strip()
                raise ChannelFetchError(
                    channel_name=channel.name,
                    reason=f"yt-dlp exited with code {result.returncode}: {error_msg}",
                    recoverable=result.returncode in [1, 2]  # Some errors are recoverable
                )

            # Parse JSON lines output
            videos = []
            for line in result.stdout.strip().split('\n'):
                if not line.strip():
                    continue

                try:
                    video_data = json.loads(line)
                    video = self._parse_video_metadata(video_data, channel)
                    if video:
                        videos.append(video)
                except json.JSONDecodeError as e:
                    logger.warning(f"Failed to parse JSON line from {channel.name}: {e}")
                    continue
                except VideoParseError as e:
                    logger.warning(f"Failed to parse video metadata from {channel.name}: {e}")
                    continue

            return videos

        except subprocess.TimeoutExpired:
            raise ChannelFetchError(
                channel_name=channel.name,
                reason="Fetch timeout after 120 seconds",
                recoverable=True
            )
        except Exception as e:
            if isinstance(e, ChannelFetchError):
                raise
            raise ChannelFetchError(
                channel_name=channel.name,
                reason=str(e),
                recoverable=False
            )

    def _parse_video_metadata(self, data: dict, channel: ChannelConfig) -> Optional[VideoMetadata]:
        """
        Parse yt-dlp JSON output into VideoMetadata.

        Args:
            data: Raw JSON data from yt-dlp
            channel: Channel configuration

        Returns:
            VideoMetadata or None if video should be skipped

        Raises:
            VideoParseError: If required fields are missing
        """
        try:
            # Extract video ID
            video_id = data.get('id') or data.get('url', '').split('=')[-1]
            if not video_id or len(video_id) != 11:
                raise VideoParseError(
                    source=f"channel:{channel.name}",
                    reason=f"Invalid or missing video ID: {video_id}"
                )

            # Extract required fields
            title = data.get('title')
            if not title:
                raise VideoParseError(
                    source=f"channel:{channel.name}",
                    reason=f"Missing title for video {video_id}"
                )

            # Parse published date
            published_str = data.get('upload_date')  # Format: YYYYMMDD
            if published_str:
                try:
                    published_at = datetime.strptime(published_str, "%Y%m%d")
                except ValueError:
                    # Try alternative formats
                    published_at = datetime.now()
                    logger.warning(f"Could not parse date '{published_str}' for {video_id}, using current time")
            else:
                published_at = datetime.now()
                logger.warning(f"Missing upload_date for {video_id}, using current time")

            # Extract duration (in seconds)
            duration_seconds = data.get('duration', 0)
            if not duration_seconds:
                logger.warning(f"Missing duration for {video_id}, defaulting to 0")
                duration_seconds = 0

            # Extract optional fields - ensure they're never None
            channel_id = data.get('channel_id') or data.get('uploader_id') or channel.name
            channel_name = data.get('channel') or data.get('uploader') or channel.name
            description = data.get('description')
            thumbnail_url = data.get('thumbnail')
            view_count = data.get('view_count')

            # Create source identifier
            source = self._create_video_source(channel.name)

            # Build VideoMetadata
            return VideoMetadata(
                video_id=video_id,
                title=title,
                channel_id=channel_id,
                channel_name=channel_name,
                published_at=published_at,
                duration_seconds=int(duration_seconds),
                description=description,
                thumbnail_url=thumbnail_url,
                view_count=view_count,
                sources=[source]
            )

        except KeyError as e:
            raise VideoParseError(
                source=f"channel:{channel.name}",
                reason=f"Missing required field: {e}"
            )

    def _verify_yt_dlp(self) -> None:
        """
        Verify that yt-dlp is available.

        Raises:
            YtDlpNotFoundError: If yt-dlp is not found
        """
        if self._yt_dlp_path:
            return  # Already verified

        # Check common locations
        possible_paths = [
            "yt-dlp",  # In PATH
            "/opt/homebrew/bin/yt-dlp",  # Homebrew on macOS
            "/usr/local/bin/yt-dlp",  # Homebrew on older macOS or Linux
            str(Path.home() / ".local" / "bin" / "yt-dlp"),  # User install
        ]

        for path in possible_paths:
            try:
                result = subprocess.run(
                    [path, "--version"],
                    capture_output=True,
                    timeout=5
                )
                if result.returncode == 0:
                    self._yt_dlp_path = path
                    logger.info(f"Found yt-dlp at: {path}")
                    return
            except (subprocess.TimeoutExpired, FileNotFoundError, PermissionError):
                continue

        raise YtDlpNotFoundError(source=self.source_name)
