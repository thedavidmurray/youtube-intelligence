"""
Main pipeline orchestrator for YouTube Intelligence Pipeline.

Orchestrates the full video processing pipeline:
1. Fetch videos from all sources (channels, likes)
2. Register in SQLite database (deduplication)
3. Extract transcripts (yt-dlp with fallback strategies)
4. Chunk transcripts (semantic chunking)
5. Summarize with Claude (Haiku + Sonnet)
6. Extract entities (optional, if available)
7. Update registry status and store results

The pipeline handles errors gracefully, continues processing after failures,
and provides detailed results and timing metrics.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import Config
from .registry import VideoRegistry
from .fetchers.unified import UnifiedFetcher
from .stages.transcript import TranscriptExtractor
from .stages.chunk import SemanticChunker
from .stages.summarize import ClaudeSummarizer
from .storage.chromadb import ChromaDBStorage
from .storage.obsidian import ObsidianWriter
from .models import VideoMetadata, VideoSummary, TranscriptSource, TranscriptChunk

logger = logging.getLogger(__name__)


@dataclass
class VideoProcessingResult:
    """Result of processing a single video."""

    video_id: str
    title: str
    status: str  # "completed", "failed"
    transcript_source: str
    chunk_count: int
    summary: Optional[VideoSummary] = None
    entities: Optional[dict] = None
    chunks: Optional[list[TranscriptChunk]] = None
    obsidian_path: Optional[str] = None
    error: Optional[str] = None
    processing_time_seconds: float = 0.0


@dataclass
class PipelineResult:
    """Complete results from a pipeline run."""

    videos_fetched: int
    videos_new: int
    videos_processed: int
    videos_failed: int
    processing_time_seconds: float
    results: list[VideoProcessingResult] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        """Calculate success rate as percentage."""
        total = self.videos_processed + self.videos_failed
        if total == 0:
            return 0.0
        return (self.videos_processed / total) * 100.0

    def summary_dict(self) -> dict:
        """Get summary statistics as dictionary."""
        return {
            "videos_fetched": self.videos_fetched,
            "videos_new": self.videos_new,
            "videos_processed": self.videos_processed,
            "videos_failed": self.videos_failed,
            "success_rate_percent": round(self.success_rate, 1),
            "processing_time_seconds": round(self.processing_time_seconds, 2),
            "avg_time_per_video": (
                round(self.processing_time_seconds / self.videos_processed, 2)
                if self.videos_processed > 0 else 0
            )
        }


class YouTubeIntelligencePipeline:
    """
    Main orchestrator for YouTube Intelligence Pipeline.

    Coordinates all stages of video processing from fetch to storage,
    with comprehensive error handling, logging, and metrics.

    Attributes:
        config: Pipeline configuration
        registry: SQLite video registry
        fetcher: Unified video fetcher
        transcript_extractor: Transcript extraction stage
        chunker: Semantic chunking stage
        summarizer: Claude summarization stage
    """

    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize pipeline with all components.

        Args:
            config_path: Optional path to config file (uses default if None)

        Raises:
            FileNotFoundError: If config file doesn't exist
            ValueError: If configuration is invalid
        """
        # Load configuration
        self.config = Config.load(config_path)
        logger.info(f"Loaded configuration from {config_path or 'default location'}")

        # Initialize database registry
        db_path = self.config.data_dir / "youtube_intelligence.db"
        self.registry = VideoRegistry(str(db_path))
        logger.info(f"Initialized registry at {db_path}")

        # Initialize fetcher
        self.fetcher = UnifiedFetcher(self.config, self.registry)

        # Initialize processing stages
        cache_dir = self.config.data_dir / "transcripts"
        self.transcript_extractor = TranscriptExtractor(
            cache_dir=cache_dir,
            timeout=self.config.settings.transcript_timeout_seconds
        )

        self.chunker = SemanticChunker(
            target_tokens=self.config.settings.chunk_size_tokens,
            overlap_tokens=self.config.settings.chunk_overlap_tokens
        )

        self.summarizer = ClaudeSummarizer(max_concurrent=5)

        # Entity extraction (optional - may not be available yet)
        self.entity_extractor = None
        try:
            from .stages.entities import EntityExtractor
            self.entity_extractor = EntityExtractor()
            logger.info("Entity extraction enabled")
        except ImportError:
            logger.info("Entity extraction not available (module not found)")

        # Initialize storage backends (with graceful degradation)
        # Use separate ChromaDB directory to avoid conflicts with main chroma-data
        self.chromadb = None
        try:
            self.chromadb = ChromaDBStorage(
                persist_path=str(self.config.data_dir / "youtube_chroma")
            )
            logger.info("ChromaDB storage initialized")
        except BaseException as e:
            # Catch BaseException to handle Rust panics (pyo3_runtime.PanicException)
            logger.warning(f"ChromaDB initialization failed (will skip storage): {e}")

        self.obsidian = None
        try:
            self.obsidian = ObsidianWriter(
                vault_path=self.config.vault_dir
            )
            logger.info("Obsidian writer initialized")
        except Exception as e:
            logger.warning(f"Obsidian writer initialization failed (will skip notes): {e}")

        logger.info("Pipeline initialization complete")

    async def run(
        self,
        max_videos: Optional[int] = None,
        skip_fetch: bool = False
    ) -> PipelineResult:
        """
        Run the full pipeline.

        Process:
        1. Fetch new videos (unless skip_fetch=True)
        2. Get pending videos from registry
        3. Process each video through all stages
        4. Update registry with results
        5. Return comprehensive metrics

        Args:
            max_videos: Maximum videos to process (None for config default)
            skip_fetch: If True, skip fetching and only process pending videos

        Returns:
            PipelineResult with comprehensive metrics and results
        """
        start_time = time.time()

        logger.info("=" * 80)
        logger.info("Starting YouTube Intelligence Pipeline")
        logger.info("=" * 80)

        # Step 1: Fetch and register videos
        if skip_fetch:
            logger.info("Skipping fetch (skip_fetch=True)")
            videos_fetched = 0
            videos_new = 0
        else:
            videos_fetched, videos_new = await self._fetch_and_register(max_videos)

        # Step 2: Get pending videos from registry
        limit = max_videos or self.config.settings.max_videos_per_run
        pending_videos = self.registry.get_pending_videos(limit=limit)

        logger.info(f"Found {len(pending_videos)} pending videos to process")

        if not pending_videos:
            elapsed = time.time() - start_time
            logger.info("No pending videos to process")
            logger.info(f"Pipeline completed in {elapsed:.2f}s")

            return PipelineResult(
                videos_fetched=videos_fetched,
                videos_new=videos_new,
                videos_processed=0,
                videos_failed=0,
                processing_time_seconds=elapsed,
                results=[]
            )

        # Step 3: Process each video
        results = []
        videos_processed = 0
        videos_failed = 0

        for i, video_dict in enumerate(pending_videos, 1):
            video_id = video_dict['video_id']
            title = video_dict['title']

            logger.info(f"\n[{i}/{len(pending_videos)}] Processing: {title}")
            logger.info(f"Video ID: {video_id}")

            # Convert registry dict to VideoMetadata
            video = self._dict_to_metadata(video_dict)

            # Process video through all stages
            result = await self._process_video(video)
            results.append(result)

            if result.status == "completed":
                videos_processed += 1
            else:
                videos_failed += 1

            # Log progress
            logger.info(
                f"Status: {result.status.upper()} "
                f"({result.processing_time_seconds:.1f}s)"
            )

        # Step 4: Log final statistics
        elapsed = time.time() - start_time

        logger.info("\n" + "=" * 80)
        logger.info("Pipeline Complete - Summary")
        logger.info("=" * 80)
        logger.info(f"Videos fetched: {videos_fetched}")
        logger.info(f"Videos new: {videos_new}")
        logger.info(f"Videos processed: {videos_processed}")
        logger.info(f"Videos failed: {videos_failed}")
        logger.info(f"Success rate: {(videos_processed / len(pending_videos) * 100):.1f}%")
        logger.info(f"Total time: {elapsed:.2f}s")
        logger.info(f"Avg time per video: {(elapsed / len(pending_videos)):.2f}s")

        # Log Claude usage stats
        if hasattr(self.summarizer, 'log_usage_stats'):
            logger.info("\nClaude API Usage:")
            self.summarizer.log_usage_stats()

        logger.info("=" * 80)

        return PipelineResult(
            videos_fetched=videos_fetched,
            videos_new=videos_new,
            videos_processed=videos_processed,
            videos_failed=videos_failed,
            processing_time_seconds=elapsed,
            results=results
        )

    async def _fetch_and_register(
        self,
        max_videos: Optional[int] = None
    ) -> tuple[int, int]:
        """
        Fetch videos from all sources and register in database.

        Args:
            max_videos: Maximum videos to fetch (None for config default)

        Returns:
            Tuple of (total_fetched, new_videos)
        """
        logger.info("Fetching videos from all sources...")

        try:
            limit = max_videos or self.config.settings.max_videos_per_run
            videos = await self.fetcher.fetch_all(
                include_channels=True,
                include_likes=True,
                max_videos=limit
            )

            # Note: UnifiedFetcher already registers videos internally
            # and returns only NEW videos that need processing
            total_fetched = len(videos)
            new_videos = len(videos)  # All returned videos are new

            logger.info(
                f"Fetch complete: {total_fetched} total, {new_videos} new"
            )

            return total_fetched, new_videos

        except Exception as e:
            logger.error(f"Fetch failed: {e}", exc_info=True)
            return 0, 0

    async def _process_video(self, video: VideoMetadata) -> VideoProcessingResult:
        """
        Process a single video through all pipeline stages.

        Stages:
        1. Mark as in_progress
        2. Extract transcript
        3. Chunk transcript
        4. Summarize with Claude
        5. Extract entities (optional)
        6. Update registry with results

        Errors at any stage will mark video as failed and return error details.

        Args:
            video: VideoMetadata for the video to process

        Returns:
            VideoProcessingResult with status and details
        """
        start_time = time.time()
        stage_times = {}

        try:
            # Mark as in_progress
            self.registry.mark_processing_started(video.video_id)

            # Stage 1: Extract transcript
            logger.info("  [1/4] Extracting transcript...")
            stage_start = time.time()

            transcript_text, transcript_source = await self.transcript_extractor.extract(
                video.video_id
            )

            stage_times['transcript'] = time.time() - stage_start

            if not transcript_text or transcript_source == TranscriptSource.FAILED:
                raise ValueError(
                    f"Failed to extract transcript (source: {transcript_source})"
                )

            word_count = len(transcript_text.split())
            logger.info(
                f"  ✓ Transcript extracted: {word_count} words "
                f"(source: {transcript_source}, {stage_times['transcript']:.1f}s)"
            )

            # Log processing stage
            self.registry.log_processing(
                video_id=video.video_id,
                stage='transcript',
                status='success',
                duration_ms=int(stage_times['transcript'] * 1000),
                metadata={
                    'source': transcript_source,
                    'word_count': word_count
                }
            )

            # Stage 2: Chunk transcript
            logger.info("  [2/4] Chunking transcript...")
            stage_start = time.time()

            chunks = self.chunker.chunk(
                video_id=video.video_id,
                transcript=transcript_text,
                duration_seconds=video.duration_seconds
            )

            stage_times['chunk'] = time.time() - stage_start

            if not chunks:
                raise ValueError("Chunking produced no chunks")

            logger.info(
                f"  ✓ Chunked: {len(chunks)} chunks "
                f"({stage_times['chunk']:.1f}s)"
            )

            # Log processing stage
            self.registry.log_processing(
                video_id=video.video_id,
                stage='chunk',
                status='success',
                duration_ms=int(stage_times['chunk'] * 1000),
                metadata={'chunk_count': len(chunks)}
            )

            # Stage 3: Summarize with Claude
            logger.info("  [3/4] Generating summary...")
            stage_start = time.time()

            summary = await self.summarizer.summarize(
                video_id=video.video_id,
                title=video.title,
                channel=video.channel_name,
                chunks=chunks
            )

            stage_times['summarize'] = time.time() - stage_start

            logger.info(
                f"  ✓ Summary generated: {len(summary.takeaways)} takeaways, "
                f"{len(summary.topics)} topics ({stage_times['summarize']:.1f}s)"
            )

            # Log processing stage
            self.registry.log_processing(
                video_id=video.video_id,
                stage='summarize',
                status='success',
                duration_ms=int(stage_times['summarize'] * 1000),
                metadata={
                    'takeaway_count': len(summary.takeaways),
                    'topic_count': len(summary.topics),
                    'summary_words': len(summary.summary.split())
                }
            )

            # Stage 4: Extract entities (optional)
            entities = None
            if self.entity_extractor:
                logger.info("  [4/4] Extracting entities...")
                stage_start = time.time()

                try:
                    # Entity extraction implementation will vary
                    # For now, use summary entities if available
                    entities = summary.entities
                    stage_times['entities'] = time.time() - stage_start

                    logger.info(
                        f"  ✓ Entities extracted: {summary.entity_count} total "
                        f"({stage_times['entities']:.1f}s)"
                    )

                    # Log processing stage
                    self.registry.log_processing(
                        video_id=video.video_id,
                        stage='entities',
                        status='success',
                        duration_ms=int(stage_times['entities'] * 1000),
                        metadata={'entity_count': summary.entity_count}
                    )
                except Exception as e:
                    logger.warning(f"  Entity extraction failed: {e}")
                    stage_times['entities'] = time.time() - stage_start

                    # Log processing stage failure
                    self.registry.log_processing(
                        video_id=video.video_id,
                        stage='entities',
                        status='failure',
                        duration_ms=int(stage_times['entities'] * 1000),
                        metadata={'error': str(e)}
                    )
            else:
                logger.info("  [4/4] Entity extraction skipped (not available)")

            # Stage 5: Store to ChromaDB (if available)
            if self.chromadb:
                logger.info("  [5/6] Storing to ChromaDB...")
                stage_start = time.time()

                try:
                    chunks_stored = await self.chromadb.store_chunks(video, chunks)
                    await self.chromadb.store_summary(video, summary)
                    stage_times['storage'] = time.time() - stage_start
                    logger.info(
                        f"  ✓ Stored {chunks_stored} chunks + summary to ChromaDB "
                        f"({stage_times['storage']:.1f}s)"
                    )

                    # Log processing stage
                    self.registry.log_processing(
                        video_id=video.video_id,
                        stage='storage',
                        status='success',
                        duration_ms=int(stage_times['storage'] * 1000),
                        metadata={'chunks_stored': chunks_stored}
                    )
                except Exception as e:
                    logger.warning(f"  ChromaDB storage failed: {e}")
                    stage_times['storage'] = time.time() - stage_start
            else:
                logger.info("  [5/6] ChromaDB storage skipped (not available)")

            # Stage 6: Write Obsidian note (if available)
            obsidian_path = None
            if self.obsidian:
                logger.info("  [6/6] Writing Obsidian note...")
                stage_start = time.time()

                try:
                    # Convert summary entities dict to the expected format
                    entities_dict = entities or summary.entities or {}
                    note_path = self.obsidian.write_video_note(video, summary, entities_dict)
                    obsidian_path = str(note_path)
                    stage_times['obsidian'] = time.time() - stage_start
                    logger.info(
                        f"  ✓ Obsidian note written: {note_path.name} "
                        f"({stage_times['obsidian']:.1f}s)"
                    )

                    # Log processing stage
                    self.registry.log_processing(
                        video_id=video.video_id,
                        stage='obsidian',
                        status='success',
                        duration_ms=int(stage_times['obsidian'] * 1000),
                        metadata={'path': obsidian_path}
                    )
                except Exception as e:
                    logger.warning(f"  Obsidian write failed: {e}")
                    stage_times['obsidian'] = time.time() - stage_start
            else:
                logger.info("  [6/6] Obsidian note skipped (not available)")

            # Mark as completed in registry
            summary_word_count = len(summary.summary.split())
            self.registry.mark_processing_completed(
                video_id=video.video_id,
                transcript_source=transcript_source,
                transcript_words=word_count,
                summary_words=summary_word_count
            )

            elapsed = time.time() - start_time

            return VideoProcessingResult(
                video_id=video.video_id,
                title=video.title,
                status="completed",
                transcript_source=transcript_source,
                chunk_count=len(chunks),
                summary=summary,
                entities=entities,
                chunks=chunks,
                obsidian_path=obsidian_path,
                processing_time_seconds=elapsed
            )

        except Exception as e:
            # Log error and mark as failed
            error_msg = str(e)
            elapsed = time.time() - start_time

            logger.error(f"  ✗ Processing failed: {error_msg}")

            # Update registry
            self.registry.update_status(
                video_id=video.video_id,
                status='failed',
                error_message=error_msg
            )

            return VideoProcessingResult(
                video_id=video.video_id,
                title=video.title,
                status="failed",
                transcript_source="unknown",
                chunk_count=0,
                error=error_msg,
                processing_time_seconds=elapsed
            )

    def _dict_to_metadata(self, video_dict: dict) -> VideoMetadata:
        """
        Convert registry dict to VideoMetadata object.

        Args:
            video_dict: Dictionary from registry query

        Returns:
            VideoMetadata object
        """
        # Parse sources JSON
        import json
        sources = json.loads(video_dict['sources']) if video_dict.get('sources') else []

        # Parse datetime
        published_at = None
        if video_dict.get('published_at'):
            try:
                published_at = datetime.fromisoformat(video_dict['published_at'])
            except Exception:
                logger.warning(
                    f"Failed to parse published_at: {video_dict['published_at']}"
                )

        return VideoMetadata(
            video_id=video_dict['video_id'],
            title=video_dict['title'],
            channel_id=video_dict.get('channel_id', ''),
            channel_name=video_dict.get('channel_name', ''),
            published_at=published_at or datetime.now(),
            duration_seconds=video_dict.get('duration_seconds', 0),
            thumbnail_url=video_dict.get('thumbnail_url'),
            sources=sources
        )

    def get_registry_stats(self) -> dict:
        """
        Get statistics from the video registry.

        Returns:
            Dictionary with registry statistics
        """
        return self.registry.get_stats()

    def reset_stale_videos(self, timeout_minutes: int = 60) -> int:
        """
        Reset videos stuck in 'in_progress' state.

        Useful for recovery after crashes or timeouts.

        Args:
            timeout_minutes: How long to wait before considering a video stale

        Returns:
            Number of videos reset
        """
        count = self.registry.reset_stale_processing(timeout_minutes)
        logger.info(f"Reset {count} stale videos to pending status")
        return count


# Convenience function for quick pipeline runs
async def run_pipeline(
    config_path: Optional[Path] = None,
    max_videos: Optional[int] = None,
    skip_fetch: bool = False
) -> PipelineResult:
    """
    Convenience function to run the pipeline.

    Args:
        config_path: Optional path to config file
        max_videos: Maximum videos to process (None for config default)
        skip_fetch: If True, skip fetching and only process pending videos

    Returns:
        PipelineResult with comprehensive metrics

    Example:
        >>> import asyncio
        >>> from .pipeline import run_pipeline
        >>> result = asyncio.run(run_pipeline(max_videos=5))
        >>> print(f"Processed {result.videos_processed} videos")
        >>> print(f"Success rate: {result.success_rate:.1f}%")
    """
    pipeline = YouTubeIntelligencePipeline(config_path)
    return await pipeline.run(max_videos=max_videos, skip_fetch=skip_fetch)
