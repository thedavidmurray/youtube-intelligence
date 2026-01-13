"""
Pydantic models for YouTube Intelligence Pipeline.

This module defines the core data structures used throughout the pipeline for
video metadata, transcripts, summaries, and digest generation.
"""

from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from enum import Enum
from typing import Optional


class VideoSource(str, Enum):
    """Source where the video was discovered."""
    LIKED = "liked"
    CHANNEL = "channel"
    RSS = "rss"
    MANUAL = "manual"


class ProcessingStatus(str, Enum):
    """Current processing status of a video."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class TranscriptSource(str, Enum):
    """Source of the transcript text."""
    MANUAL = "manual"          # Manual/official captions
    AUTO = "auto"              # Auto-generated captions
    WHISPER = "whisper"        # Whisper API transcription
    DESCRIPTION = "description"  # Fallback to video description
    CACHED = "cached"          # Previously fetched transcript
    FAILED = "failed"          # All transcript sources failed


class VideoMetadata(BaseModel):
    """
    Core metadata for a YouTube video.

    Attributes:
        video_id: YouTube video ID (11 characters)
        title: Video title
        channel_id: YouTube channel ID
        channel_name: Display name of the channel
        published_at: When the video was published
        duration_seconds: Video length in seconds
        description: Video description text (optional)
        thumbnail_url: URL to video thumbnail (optional)
        view_count: Number of views (optional)
        sources: List of sources where this video was found (e.g., ["liked", "channel"])
    """
    video_id: str
    title: str
    channel_id: str
    channel_name: str
    published_at: datetime
    duration_seconds: int
    description: Optional[str] = None
    thumbnail_url: Optional[str] = None
    view_count: Optional[int] = None
    sources: list[str] = Field(default_factory=list)

    @field_validator('video_id')
    @classmethod
    def validate_video_id(cls, v: str) -> str:
        """Ensure video_id is valid YouTube format."""
        if len(v) != 11:
            raise ValueError(f"Invalid YouTube video ID length: {len(v)} (expected 11)")
        return v

    @property
    def url(self) -> str:
        """Full YouTube watch URL."""
        return f"https://www.youtube.com/watch?v={self.video_id}"

    @property
    def duration_formatted(self) -> str:
        """
        Convert duration to human-readable format.

        Returns:
            Duration as "HH:MM:SS" or "MM:SS" for videos under 1 hour
        """
        hours = self.duration_seconds // 3600
        minutes = (self.duration_seconds % 3600) // 60
        seconds = self.duration_seconds % 60

        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes}:{seconds:02d}"

    @property
    def is_short_form(self) -> bool:
        """True if video is < 5 minutes (likely tutorial/quick tip)."""
        return self.duration_seconds < 300

    @property
    def is_long_form(self) -> bool:
        """True if video is > 30 minutes (likely deep dive/lecture)."""
        return self.duration_seconds > 1800


class TranscriptResult(BaseModel):
    """
    Complete transcript for a video.

    Attributes:
        video_id: YouTube video ID
        text: Full transcript text
        source: Where the transcript came from
        language: Language code (default: "en")
        word_count: Number of words in transcript
    """
    video_id: str
    text: str
    source: TranscriptSource
    language: str = "en"
    word_count: int

    @field_validator('word_count', mode='before')
    @classmethod
    def calculate_word_count(cls, v, info):
        """Auto-calculate word count if not provided."""
        if v is None and 'text' in info.data:
            return len(info.data['text'].split())
        return v

    @property
    def is_auto_generated(self) -> bool:
        """True if transcript is auto-generated (lower quality)."""
        return self.source in (TranscriptSource.AUTO, TranscriptSource.WHISPER)

    @property
    def has_transcript(self) -> bool:
        """True if actual transcript exists (not description fallback)."""
        return self.source not in (TranscriptSource.DESCRIPTION, TranscriptSource.FAILED)


class TranscriptChunk(BaseModel):
    """
    Chunked transcript segment for processing.

    Used to split long transcripts into manageable pieces for LLM processing.

    Attributes:
        video_id: YouTube video ID
        chunk_index: 0-based index of this chunk
        text: Transcript text for this chunk
        token_count: Approximate token count (for LLM context management)
        start_seconds: Starting timestamp in video
        end_seconds: Ending timestamp in video
    """
    video_id: str
    chunk_index: int
    text: str
    token_count: int
    start_seconds: float
    end_seconds: float

    @property
    def chunk_id(self) -> str:
        """Unique identifier for this chunk (for ChromaDB)."""
        return f"yt_{self.video_id}_{self.chunk_index}"

    @property
    def duration_seconds(self) -> float:
        """Duration of this chunk in seconds."""
        return self.end_seconds - self.start_seconds

    @property
    def timestamp_formatted(self) -> str:
        """Human-readable timestamp range (MM:SS - MM:SS)."""
        def format_time(seconds: float) -> str:
            mins = int(seconds // 60)
            secs = int(seconds % 60)
            return f"{mins}:{secs:02d}"
        return f"{format_time(self.start_seconds)} - {format_time(self.end_seconds)}"


class VideoSummary(BaseModel):
    """
    AI-generated summary and analysis of a video.

    Attributes:
        video_id: YouTube video ID
        summary: High-level summary (2-3 sentences)
        takeaways: Key actionable takeaways
        topics: Main topics covered
        key_facts: Important facts/claims mentioned
        entities: Extracted entities (tools, repos, papers, people)
        generated_at: When this summary was created
        model_used: LLM model that generated this summary
    """
    video_id: str
    summary: str
    takeaways: list[str]
    topics: list[str]
    key_facts: list[str]
    entities: dict = Field(
        default_factory=lambda: {
            "tools": [],
            "repos": [],
            "papers": [],
            "people": []
        }
    )
    generated_at: datetime
    model_used: str

    @field_validator('summary')
    @classmethod
    def validate_summary_length(cls, v: str) -> str:
        """Ensure summary is not empty."""
        if not v or len(v.strip()) < 10:
            raise ValueError("Summary must be at least 10 characters")
        return v

    @property
    def has_entities(self) -> bool:
        """True if any entities were extracted."""
        return any(len(entities) > 0 for entities in self.entities.values())

    @property
    def entity_count(self) -> int:
        """Total number of extracted entities."""
        return sum(len(entities) for entities in self.entities.values())


class CrossVideoInsight(BaseModel):
    """
    Insight discovered across multiple videos.

    Used for digest generation to find patterns and connections.

    Attributes:
        theme: The common theme or pattern
        description: Detailed description of the insight
        video_ids: List of video IDs contributing to this insight
        insight_type: Type of insight (common_theme, complementary, contradiction)
        confidence: Confidence score (0.0 - 1.0)
    """
    theme: str
    description: str
    video_ids: list[str]
    insight_type: str  # "common_theme", "complementary", "contradiction"
    confidence: float

    @field_validator('confidence')
    @classmethod
    def validate_confidence(cls, v: float) -> float:
        """Ensure confidence is between 0 and 1."""
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"Confidence must be between 0 and 1, got {v}")
        return v

    @field_validator('insight_type')
    @classmethod
    def validate_insight_type(cls, v: str) -> str:
        """Validate insight type is one of allowed values."""
        allowed = {"common_theme", "complementary", "contradiction"}
        if v not in allowed:
            raise ValueError(f"insight_type must be one of {allowed}, got {v}")
        return v

    @property
    def video_count(self) -> int:
        """Number of videos contributing to this insight."""
        return len(self.video_ids)


class DigestEntry(BaseModel):
    """
    Single entry in a digest report.

    Attributes:
        video: Video metadata
        summary: AI-generated summary
        category: Content category (e.g., "AI/ML", "DevOps")
        source_badges: Visual badges showing where video came from
    """
    video: VideoMetadata
    summary: VideoSummary
    category: str
    source_badges: list[str]  # ["LIKED"], ["SUBSCRIBED"], ["BOTH"]

    @property
    def is_high_priority(self) -> bool:
        """True if video came from multiple sources (higher relevance)."""
        return "BOTH" in self.source_badges or len(self.source_badges) > 1


class ChannelConfig(BaseModel):
    """
    Configuration for a monitored YouTube channel.

    Attributes:
        name: Display name for the channel
        url: Channel URL (handle or channel ID URL)
        priority: Priority level (1-10, default 5)
        categories: Content categories for this channel
        enabled: Whether to actively monitor this channel
    """
    name: str
    url: str
    priority: int = 5
    categories: list[str] = Field(default_factory=list)
    enabled: bool = True

    @field_validator('priority')
    @classmethod
    def validate_priority(cls, v: int) -> int:
        """Ensure priority is between 1 and 10."""
        if not 1 <= v <= 10:
            raise ValueError(f"Priority must be between 1 and 10, got {v}")
        return v

    @field_validator('url')
    @classmethod
    def validate_url(cls, v: str) -> str:
        """Ensure URL is a valid YouTube channel URL."""
        if not any(pattern in v for pattern in ['youtube.com/channel/', 'youtube.com/@', 'youtube.com/c/']):
            raise ValueError(f"Invalid YouTube channel URL: {v}")
        return v

    @property
    def channel_identifier(self) -> str:
        """Extract channel handle or ID from URL."""
        if '/@' in self.url:
            return self.url.split('/@')[1].split('/')[0]
        elif '/channel/' in self.url:
            return self.url.split('/channel/')[1].split('/')[0]
        elif '/c/' in self.url:
            return self.url.split('/c/')[1].split('/')[0]
        return self.url
