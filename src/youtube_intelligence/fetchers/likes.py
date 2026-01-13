"""
Liked videos fetcher using YouTube Data API v3.

Fetches videos from the user's liked videos playlist using OAuth2 authentication.
"""

import re
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime, timedelta, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .base import BaseFetcher, FetcherError
from ..models import VideoMetadata
from ..config import Config


logger = logging.getLogger(__name__)


class LikesFetcher(BaseFetcher):
    """
    Fetch liked videos using YouTube Data API v3.

    Uses OAuth2 authentication with token stored at token_path.
    Falls back to OAuth flow if token is missing or expired.
    """

    SCOPES = ['https://www.googleapis.com/auth/youtube.readonly']

    def __init__(self, config: Config, token_path: Optional[Path] = None):
        """
        Initialize LikesFetcher.

        Args:
            config: Pipeline configuration
            token_path: Path to OAuth token file (defaults to credentials_dir/youtube_token.json)
        """
        self.config = config
        # Use config's credentials_dir (which supports environment variables)
        credentials_dir = config.credentials_dir
        self.token_path = token_path or credentials_dir / "youtube_token.json"
        self.credentials_path = credentials_dir / "credentials.json"
        self._service = None
        self.logger = logging.getLogger(__name__)

    @property
    def source_name(self) -> str:
        """Return source identifier."""
        return "liked"

    def _authenticate(self) -> Credentials:
        """
        Authenticate with YouTube API using OAuth2.

        Returns:
            Credentials: Valid OAuth2 credentials

        Raises:
            FetcherError: If authentication fails
        """
        creds = None

        try:
            # Load existing token
            if self.token_path.exists():
                creds = Credentials.from_authorized_user_file(
                    str(self.token_path), self.SCOPES
                )
                self.logger.debug(f"Loaded token from {self.token_path}")

            # Refresh or create new token
            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    self.logger.info("Refreshing expired YouTube token...")
                    creds.refresh(Request())
                elif self.credentials_path.exists():
                    self.logger.info("Starting YouTube OAuth flow...")
                    flow = InstalledAppFlow.from_client_secrets_file(
                        str(self.credentials_path), self.SCOPES
                    )
                    creds = flow.run_local_server(port=0)
                else:
                    raise FetcherError(
                        message=f"No credentials file found at {self.credentials_path}",
                        source=self.source_name,
                        recoverable=False
                    )

                # Save token for future use
                self.token_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.token_path, 'w') as f:
                    f.write(creds.to_json())
                self.logger.info(f"Saved token to {self.token_path}")

            return creds

        except Exception as e:
            raise FetcherError(
                message=f"YouTube authentication failed: {str(e)}",
                source=self.source_name,
                recoverable=False
            ) from e

    def _get_service(self):
        """
        Get or create YouTube API service.

        Returns:
            YouTube API service object
        """
        if self._service is None:
            creds = self._authenticate()
            self._service = build('youtube', 'v3', credentials=creds)
            self.logger.info("YouTube API service initialized")
        return self._service

    def _parse_duration(self, duration_str: str) -> int:
        """
        Parse ISO 8601 duration to seconds.

        Args:
            duration_str: ISO 8601 duration (e.g., "PT1H2M30S")

        Returns:
            Duration in seconds

        Examples:
            PT1H2M30S -> 3750 (1h 2m 30s)
            PT15M -> 900 (15m)
            PT45S -> 45 (45s)
        """
        if not duration_str:
            return 0

        # Parse PT format: PT[hours]H[minutes]M[seconds]S
        pattern = r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?'
        match = re.match(pattern, duration_str)
        if not match:
            self.logger.warning(f"Could not parse duration: {duration_str}")
            return 0

        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        seconds = int(match.group(3) or 0)

        return hours * 3600 + minutes * 60 + seconds

    async def fetch(self, max_results: int = 50, since_days: Optional[int] = None) -> list[VideoMetadata]:
        """
        Fetch liked videos from YouTube.

        Args:
            max_results: Maximum number of videos to fetch (default: 50)
            since_days: Only include videos published in last N days (default: uses config.settings.lookback_days)

        Returns:
            List of VideoMetadata objects with source set to "liked"

        Raises:
            FetcherError: If fetching fails with non-recoverable error
        """
        # Use config lookback_days if since_days not provided
        if since_days is None:
            since_days = self.config.settings.lookback_days

        cutoff_date = None
        if since_days:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=since_days)
            self.logger.info(f"Filtering videos published after {cutoff_date.date()}")

        videos: list[VideoMetadata] = []
        next_page_token = None

        try:
            service = self._get_service()

            # Fetch liked videos (paginated)
            while len(videos) < max_results:
                self.logger.debug(f"Fetching liked videos (page token: {next_page_token})")

                request = service.videos().list(
                    part="snippet,contentDetails,statistics",
                    myRating="like",
                    maxResults=min(50, max_results - len(videos)),
                    pageToken=next_page_token
                )
                response = request.execute()

                for item in response.get('items', []):
                    video_id = item['id']
                    snippet = item.get('snippet', {})
                    content = item.get('contentDetails', {})
                    stats = item.get('statistics', {})

                    # Parse published date
                    published_str = snippet.get('publishedAt', '')
                    try:
                        published_at = datetime.fromisoformat(
                            published_str.replace('Z', '+00:00')
                        )
                    except (ValueError, AttributeError) as e:
                        self.logger.warning(f"Could not parse date '{published_str}' for {video_id}: {e}")
                        published_at = datetime.now(timezone.utc)

                    # Apply date filter (by publish date, not like date)
                    # Note: YouTube API doesn't provide like timestamp
                    if cutoff_date and published_at < cutoff_date:
                        self.logger.debug(f"Skipping {video_id}: published {published_at.date()} before cutoff")
                        continue

                    # Create VideoMetadata object
                    video = VideoMetadata(
                        video_id=video_id,
                        title=snippet.get('title', 'Untitled'),
                        channel_name=snippet.get('channelTitle', 'Unknown'),
                        channel_id=snippet.get('channelId', ''),
                        published_at=published_at,
                        duration_seconds=self._parse_duration(content.get('duration', '')),
                        description=snippet.get('description', '')[:1000],  # Limit to 1000 chars
                        thumbnail_url=snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
                        view_count=int(stats.get('viewCount', 0)),
                        sources=[self.source_name]
                    )

                    videos.append(video)
                    self.logger.debug(f"Fetched: {video.title} ({video.duration_formatted})")

                # Check for more pages
                next_page_token = response.get('nextPageToken')
                if not next_page_token:
                    self.logger.debug("No more pages available")
                    break

            self.logger.info(f"Fetched {len(videos)} liked videos")
            return videos

        except HttpError as e:
            # YouTube API HTTP errors
            error_content = str(e.content) if hasattr(e, 'content') else str(e)

            # Check if error is recoverable (rate limit, temporary failure)
            recoverable = e.resp.status in (429, 500, 503) if hasattr(e, 'resp') else False

            raise FetcherError(
                message=f"YouTube API error: {error_content}",
                source=self.source_name,
                recoverable=recoverable
            ) from e

        except Exception as e:
            # Unexpected errors
            self.logger.error(f"Unexpected error fetching liked videos: {e}", exc_info=True)
            raise FetcherError(
                message=f"Unexpected error: {str(e)}",
                source=self.source_name,
                recoverable=False
            ) from e


# Convenience function for standalone usage
async def fetch_liked_videos(
    config: Config,
    max_results: int = 50,
    since_days: Optional[int] = None,
    token_path: Optional[Path] = None
) -> list[VideoMetadata]:
    """
    Fetch liked videos (convenience function).

    Args:
        config: Pipeline configuration
        max_results: Maximum videos to fetch
        since_days: Only fetch videos from last N days
        token_path: Optional custom token path

    Returns:
        List of VideoMetadata objects
    """
    fetcher = LikesFetcher(config, token_path=token_path)
    return await fetcher.fetch(max_results=max_results, since_days=since_days)
