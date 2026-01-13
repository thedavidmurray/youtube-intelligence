"""
SQLite Video Registry for YouTube Intelligence Pipeline

Manages video metadata, processing state, and digest tracking for the YouTube Intelligence system.
"""

import os
import sqlite3
import json
from datetime import datetime
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
from contextlib import contextmanager
from pathlib import Path
from .config import get_project_root


def get_default_db_path() -> str:
    """
    Get default database path from environment or fallback.

    Priority:
    1. DB_PATH environment variable
    2. DATA_ROOT/youtube_intelligence.db
    3. PROJECT_ROOT/data/youtube_intelligence.db
    4. Default fallback path
    """
    if os.environ.get("DB_PATH"):
        return os.environ["DB_PATH"]
    if os.environ.get("DATA_ROOT"):
        return str(Path(os.environ["DATA_ROOT"]) / "youtube_intelligence.db")
    if os.environ.get("PROJECT_ROOT"):
        return str(Path(os.environ["PROJECT_ROOT"]) / "data" / "youtube_intelligence.db")
    return str(get_project_root() / "data" / "youtube_intelligence.db")


@dataclass
class VideoMetadata:
    """Video metadata structure for registry operations."""
    video_id: str
    title: str
    channel_id: Optional[str] = None
    channel_name: Optional[str] = None
    published_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    thumbnail_url: Optional[str] = None
    sources: Optional[List[str]] = None

    def __post_init__(self):
        if self.sources is None:
            self.sources = []


class VideoRegistry:
    """
    SQLite-backed registry for YouTube video tracking and processing state management.

    Responsibilities:
    - Track video metadata and sources
    - Manage processing lifecycle (pending -> in_progress -> completed/failed)
    - Log processing stages for observability
    - Support weekly digest generation
    - Handle channel subscription management
    """

    def __init__(self, db_path: Optional[str] = None):
        """
        Initialize video registry with SQLite backend.

        Args:
            db_path: Path to SQLite database file. If None, uses environment-based default.
        """
        self.db_path = db_path if db_path is not None else get_default_db_path()
        self._ensure_database_exists()
        self._initialize_schema()

    def _ensure_database_exists(self):
        """Ensure data directory and database file exist."""
        db_file = Path(self.db_path)
        db_file.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _get_connection(self):
        """
        Context manager for database connections.

        Yields:
            sqlite3.Connection: Database connection with row factory enabled
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize_schema(self):
        """Create database schema if it doesn't exist."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Videos table - core video tracking
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS videos (
                    video_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    channel_id TEXT,
                    channel_name TEXT,
                    published_at TIMESTAMP,
                    duration_seconds INTEGER,
                    thumbnail_url TEXT,
                    sources TEXT NOT NULL DEFAULT '[]',
                    processing_status TEXT DEFAULT 'pending',
                    processing_started_at TIMESTAMP,
                    processing_completed_at TIMESTAMP,
                    error_message TEXT,
                    retry_count INTEGER DEFAULT 0,
                    first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    transcript_source TEXT,
                    transcript_word_count INTEGER,
                    summary_word_count INTEGER
                )
            """)

            # Channel subscriptions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS channel_subscriptions (
                    channel_id TEXT PRIMARY KEY,
                    channel_name TEXT NOT NULL,
                    channel_url TEXT NOT NULL,
                    priority INTEGER DEFAULT 5,
                    enabled BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Processing log table - for observability
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS processing_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    video_id TEXT REFERENCES videos(video_id),
                    stage TEXT NOT NULL,
                    status TEXT NOT NULL,
                    duration_ms INTEGER,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Digests table - weekly digest tracking
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS digests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    week_start DATE NOT NULL,
                    week_end DATE NOT NULL,
                    videos_processed INTEGER,
                    email_sent_at TIMESTAMP,
                    email_message_id TEXT,
                    html_content TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Create indices for common queries
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_videos_status
                ON videos(processing_status)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_videos_completed
                ON videos(processing_completed_at)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_processing_log_video
                ON processing_log(video_id, created_at)
            """)

    def register_video(self, video: VideoMetadata) -> bool:
        """
        Add or update video in registry, merging sources if video already exists.

        Args:
            video: VideoMetadata object containing video information

        Returns:
            bool: True if new video was inserted, False if existing video was updated
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Check if video exists
            cursor.execute("SELECT sources FROM videos WHERE video_id = ?", (video.video_id,))
            existing = cursor.fetchone()

            if existing:
                # Merge sources
                existing_sources = json.loads(existing['sources'])
                merged_sources = list(set(existing_sources + (video.sources or [])))

                cursor.execute("""
                    UPDATE videos
                    SET title = ?,
                        channel_id = COALESCE(?, channel_id),
                        channel_name = COALESCE(?, channel_name),
                        published_at = COALESCE(?, published_at),
                        duration_seconds = COALESCE(?, duration_seconds),
                        thumbnail_url = COALESCE(?, thumbnail_url),
                        sources = ?,
                        last_seen_at = CURRENT_TIMESTAMP
                    WHERE video_id = ?
                """, (
                    video.title,
                    video.channel_id,
                    video.channel_name,
                    video.published_at.isoformat() if video.published_at else None,
                    video.duration_seconds,
                    video.thumbnail_url,
                    json.dumps(merged_sources),
                    video.video_id
                ))
                return False
            else:
                # Insert new video
                cursor.execute("""
                    INSERT INTO videos (
                        video_id, title, channel_id, channel_name,
                        published_at, duration_seconds, thumbnail_url, sources
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    video.video_id,
                    video.title,
                    video.channel_id,
                    video.channel_name,
                    video.published_at.isoformat() if video.published_at else None,
                    video.duration_seconds,
                    video.thumbnail_url,
                    json.dumps(video.sources or [])
                ))
                return True

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve video by ID.

        Args:
            video_id: YouTube video ID

        Returns:
            Optional[Dict]: Video data as dictionary, or None if not found
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM videos WHERE video_id = ?", (video_id,))
            row = cursor.fetchone()

            if row:
                return dict(row)
            return None

    def get_pending_videos(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get videos pending processing, ordered by priority.

        Priority order:
        1. Retry count (lower is higher priority)
        2. First seen (older is higher priority)

        Args:
            limit: Maximum number of videos to return

        Returns:
            List[Dict]: List of video dictionaries
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM videos
                WHERE processing_status = 'pending'
                ORDER BY retry_count ASC, first_seen_at ASC
                LIMIT ?
            """, (limit,))

            return [dict(row) for row in cursor.fetchall()]

    def update_status(
        self,
        video_id: str,
        status: str,
        error_message: Optional[str] = None
    ):
        """
        Update processing status of a video.

        Args:
            video_id: YouTube video ID
            status: New status ('pending', 'in_progress', 'completed', 'failed')
            error_message: Optional error message for failed status
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            if status == 'failed':
                cursor.execute("""
                    UPDATE videos
                    SET processing_status = ?,
                        error_message = ?,
                        retry_count = retry_count + 1
                    WHERE video_id = ?
                """, (status, error_message, video_id))
            else:
                cursor.execute("""
                    UPDATE videos
                    SET processing_status = ?,
                        error_message = NULL
                    WHERE video_id = ?
                """, (status, video_id))

    def mark_processing_started(self, video_id: str):
        """
        Mark video as processing started.

        Args:
            video_id: YouTube video ID
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE videos
                SET processing_status = 'in_progress',
                    processing_started_at = CURRENT_TIMESTAMP
                WHERE video_id = ?
            """, (video_id,))

    def mark_processing_completed(
        self,
        video_id: str,
        transcript_source: str,
        transcript_words: int,
        summary_words: int
    ):
        """
        Mark video as processing completed with results.

        Args:
            video_id: YouTube video ID
            transcript_source: Source of transcript ('youtube', 'whisper', etc.)
            transcript_words: Word count of transcript
            summary_words: Word count of summary
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE videos
                SET processing_status = 'completed',
                    processing_completed_at = CURRENT_TIMESTAMP,
                    transcript_source = ?,
                    transcript_word_count = ?,
                    summary_word_count = ?,
                    error_message = NULL
                WHERE video_id = ?
            """, (transcript_source, transcript_words, summary_words, video_id))

    def log_processing(
        self,
        video_id: str,
        stage: str,
        status: str,
        duration_ms: int,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Log processing stage for observability.

        Args:
            video_id: YouTube video ID
            stage: Processing stage name ('fetch', 'transcript', 'summarize', etc.)
            status: Stage status ('success', 'failure', 'skipped')
            duration_ms: Duration in milliseconds
            metadata: Optional metadata dictionary for additional context
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO processing_log (
                    video_id, stage, status, duration_ms, metadata
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                video_id,
                stage,
                status,
                duration_ms,
                json.dumps(metadata) if metadata else None
            ))

    def get_videos_for_digest(self, since_date: datetime) -> List[Dict[str, Any]]:
        """
        Get videos completed since a given date for digest generation.

        Args:
            since_date: Earliest completion date to include

        Returns:
            List[Dict]: List of completed video dictionaries
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM videos
                WHERE processing_status = 'completed'
                  AND processing_completed_at >= ?
                ORDER BY processing_completed_at DESC
            """, (since_date.isoformat(),))

            return [dict(row) for row in cursor.fetchall()]

    def record_digest(
        self,
        week_start: datetime,
        week_end: datetime,
        videos_processed: int,
        email_message_id: str,
        html_content: str
    ) -> int:
        """
        Record a sent digest.

        Args:
            week_start: Start date of digest period
            week_end: End date of digest period
            videos_processed: Number of videos included
            email_message_id: Gmail API message ID
            html_content: HTML content of digest

        Returns:
            int: Digest ID
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO digests (
                    week_start, week_end, videos_processed,
                    email_sent_at, email_message_id, html_content
                ) VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            """, (
                week_start.date().isoformat(),
                week_end.date().isoformat(),
                videos_processed,
                email_message_id,
                html_content
            ))
            return cursor.lastrowid

    # Channel subscription management methods

    def add_subscription(
        self,
        channel_id: str,
        channel_name: str,
        channel_url: str,
        priority: int = 5,
        enabled: bool = True
    ):
        """
        Add or update a channel subscription.

        Args:
            channel_id: YouTube channel ID
            channel_name: Channel display name
            channel_url: Channel URL or RSS feed URL
            priority: Processing priority (1=highest, 10=lowest)
            enabled: Whether subscription is active
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO channel_subscriptions (
                    channel_id, channel_name, channel_url, priority, enabled
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(channel_id) DO UPDATE SET
                    channel_name = excluded.channel_name,
                    channel_url = excluded.channel_url,
                    priority = excluded.priority,
                    enabled = excluded.enabled
            """, (channel_id, channel_name, channel_url, priority, enabled))

    def get_active_subscriptions(self) -> List[Dict[str, Any]]:
        """
        Get all active channel subscriptions.

        Returns:
            List[Dict]: List of active subscription dictionaries
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM channel_subscriptions
                WHERE enabled = TRUE
                ORDER BY priority ASC, channel_name ASC
            """)

            return [dict(row) for row in cursor.fetchall()]

    # Utility methods for stats and monitoring

    def get_stats(self) -> Dict[str, Any]:
        """
        Get registry statistics.

        Returns:
            Dict: Statistics including counts by status, processing times, etc.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # Status counts
            cursor.execute("""
                SELECT processing_status, COUNT(*) as count
                FROM videos
                GROUP BY processing_status
            """)
            status_counts = {row['processing_status']: row['count'] for row in cursor.fetchall()}

            # Total videos
            cursor.execute("SELECT COUNT(*) as total FROM videos")
            total = cursor.fetchone()['total']

            # Average processing time
            cursor.execute("""
                SELECT AVG(
                    CAST((julianday(processing_completed_at) - julianday(processing_started_at)) * 86400000 AS INTEGER)
                ) as avg_duration_ms
                FROM videos
                WHERE processing_completed_at IS NOT NULL
                  AND processing_started_at IS NOT NULL
            """)
            avg_duration = cursor.fetchone()['avg_duration_ms']

            # Recent activity
            cursor.execute("""
                SELECT COUNT(*) as recent_completed
                FROM videos
                WHERE processing_completed_at >= datetime('now', '-7 days')
            """)
            recent_completed = cursor.fetchone()['recent_completed']

            return {
                'total_videos': total,
                'status_counts': status_counts,
                'avg_processing_duration_ms': avg_duration,
                'recent_completed': recent_completed
            }

    def get_all_videos(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Get all videos from the registry.

        Args:
            limit: Maximum number of videos to return
            offset: Number of videos to skip

        Returns:
            List[Dict]: List of video dictionaries
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM videos
                ORDER BY first_seen_at DESC
                LIMIT ? OFFSET ?
            """, (limit, offset))

            return [dict(row) for row in cursor.fetchall()]

    def reset_stale_processing(self, timeout_minutes: int = 60):
        """
        Reset videos stuck in 'in_progress' state back to 'pending'.

        Useful for recovery after crashes or timeouts.

        Args:
            timeout_minutes: How long to wait before considering a video stale

        Returns:
            int: Number of videos reset
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            if timeout_minutes == 0:
                # Reset all in_progress videos
                cursor.execute("""
                    UPDATE videos
                    SET processing_status = 'pending',
                        error_message = 'Reset from stale in_progress state'
                    WHERE processing_status = 'in_progress'
                """)
            else:
                cursor.execute("""
                    UPDATE videos
                    SET processing_status = 'pending',
                        error_message = 'Reset from stale in_progress state'
                    WHERE processing_status = 'in_progress'
                      AND processing_started_at < datetime('now', '-' || ? || ' minutes')
                """, (timeout_minutes,))

            return cursor.rowcount
