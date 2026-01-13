"""
Metrics collection and export for YouTube Intelligence Pipeline.

Tracks counters, timings, API usage, and errors across all pipeline stages.
Supports Prometheus export format for monitoring integration.
"""

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import wraps
from typing import Any, Callable, Dict, Optional, TypeVar

from .logging import get_logger

logger = get_logger(__name__)

# Type variable for decorated functions
F = TypeVar("F", bound=Callable[..., Any])


@dataclass
class PipelineMetrics:
    """
    Comprehensive metrics for the YouTube Intelligence Pipeline.

    All fields are thread-safe through MetricsCollector's locking mechanism.
    """

    # Counters - total counts
    videos_fetched: int = 0
    videos_processed: int = 0
    videos_failed: int = 0
    transcripts_extracted: int = 0
    chunks_created: int = 0
    summaries_generated: int = 0

    # Timing - total seconds spent in each stage
    total_fetch_time: float = 0.0
    total_transcript_time: float = 0.0
    total_chunk_time: float = 0.0
    total_summarize_time: float = 0.0
    total_storage_time: float = 0.0

    # API usage - Claude API token consumption
    claude_input_tokens: int = 0
    claude_output_tokens: int = 0
    estimated_cost_usd: float = 0.0

    # Errors - failure tracking by type
    transcript_failures: int = 0
    api_errors: int = 0
    network_errors: int = 0
    parsing_errors: int = 0
    storage_errors: int = 0

    # Session metadata
    session_start: Optional[datetime] = None
    session_end: Optional[datetime] = None


class MetricsCollector:
    """
    Thread-safe metrics collector for pipeline operations.

    Provides increment, timing, and API usage tracking with
    automatic aggregation and export capabilities.

    Example:
        >>> collector = MetricsCollector()
        >>> collector.increment("videos_fetched")
        >>> collector.add_timing("fetch", 1.234)
        >>> collector.record_api_usage(1000, 500)
        >>> summary = collector.get_summary()
    """

    # Claude API pricing (per 1M tokens) - Sonnet 4.5
    CLAUDE_INPUT_COST_PER_1M = 3.00  # $3 per 1M input tokens
    CLAUDE_OUTPUT_COST_PER_1M = 15.00  # $15 per 1M output tokens

    def __init__(self):
        """Initialize metrics collector with thread-safe lock."""
        self._metrics = PipelineMetrics()
        self._lock = threading.RLock()
        self._metrics.session_start = datetime.now(timezone.utc)
        logger.info("Metrics collector initialized")

    def increment(self, metric: str, value: int = 1) -> None:
        """
        Increment a counter metric.

        Args:
            metric: Name of the metric to increment
            value: Amount to increment by (default: 1)

        Example:
            >>> collector.increment("videos_fetched")
            >>> collector.increment("chunks_created", 10)
        """
        with self._lock:
            if hasattr(self._metrics, metric):
                current = getattr(self._metrics, metric)
                setattr(self._metrics, metric, current + value)
                logger.debug("Metric incremented", metric=metric, value=value, new_total=current + value)
            else:
                logger.warning("Unknown metric", metric=metric)

    def add_timing(self, stage: str, duration_seconds: float) -> None:
        """
        Add timing measurement for a pipeline stage.

        Args:
            stage: Stage name (fetch, transcript, chunk, summarize, storage)
            duration_seconds: Duration in seconds

        Example:
            >>> start = time.time()
            >>> # ... do work ...
            >>> collector.add_timing("transcript", time.time() - start)
        """
        timing_map = {
            "fetch": "total_fetch_time",
            "transcript": "total_transcript_time",
            "chunk": "total_chunk_time",
            "summarize": "total_summarize_time",
            "storage": "total_storage_time",
        }

        metric = timing_map.get(stage)
        if not metric:
            logger.warning("Unknown stage for timing", stage=stage)
            return

        with self._lock:
            current = getattr(self._metrics, metric)
            setattr(self._metrics, metric, current + duration_seconds)
            logger.debug(
                "Timing recorded",
                stage=stage,
                duration_seconds=duration_seconds,
                total_seconds=current + duration_seconds,
            )

    def record_api_usage(self, input_tokens: int, output_tokens: int) -> None:
        """
        Record Claude API token usage and calculate cost.

        Args:
            input_tokens: Number of input tokens consumed
            output_tokens: Number of output tokens generated

        Example:
            >>> collector.record_api_usage(1500, 800)
        """
        with self._lock:
            self._metrics.claude_input_tokens += input_tokens
            self._metrics.claude_output_tokens += output_tokens

            # Calculate incremental cost
            input_cost = (input_tokens / 1_000_000) * self.CLAUDE_INPUT_COST_PER_1M
            output_cost = (output_tokens / 1_000_000) * self.CLAUDE_OUTPUT_COST_PER_1M
            self._metrics.estimated_cost_usd += input_cost + output_cost

            logger.debug(
                "API usage recorded",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=input_cost + output_cost,
                total_cost_usd=self._metrics.estimated_cost_usd,
            )

    def record_error(self, error_type: str) -> None:
        """
        Record an error occurrence.

        Args:
            error_type: Type of error (transcript, api, network, parsing, storage)

        Example:
            >>> collector.record_error("transcript")
        """
        error_map = {
            "transcript": "transcript_failures",
            "api": "api_errors",
            "network": "network_errors",
            "parsing": "parsing_errors",
            "storage": "storage_errors",
        }

        metric = error_map.get(error_type)
        if not metric:
            logger.warning("Unknown error type", error_type=error_type)
            return

        self.increment(metric)
        logger.warning("Error recorded", error_type=error_type)

    def get_summary(self) -> Dict[str, Any]:
        """
        Get current metrics as a dictionary.

        Returns:
            Dictionary containing all current metrics

        Example:
            >>> summary = collector.get_summary()
            >>> print(f"Processed {summary['videos_processed']} videos")
        """
        with self._lock:
            # Calculate session duration
            session_duration = None
            if self._metrics.session_start:
                end_time = self._metrics.session_end or datetime.now(timezone.utc)
                session_duration = (end_time - self._metrics.session_start).total_seconds()

            # Calculate average times
            avg_time_per_video = 0.0
            if self._metrics.videos_processed > 0:
                total_time = (
                    self._metrics.total_fetch_time
                    + self._metrics.total_transcript_time
                    + self._metrics.total_chunk_time
                    + self._metrics.total_summarize_time
                    + self._metrics.total_storage_time
                )
                avg_time_per_video = total_time / self._metrics.videos_processed

            return {
                # Counters
                "videos_fetched": self._metrics.videos_fetched,
                "videos_processed": self._metrics.videos_processed,
                "videos_failed": self._metrics.videos_failed,
                "transcripts_extracted": self._metrics.transcripts_extracted,
                "chunks_created": self._metrics.chunks_created,
                "summaries_generated": self._metrics.summaries_generated,
                # Timings
                "total_fetch_time": self._metrics.total_fetch_time,
                "total_transcript_time": self._metrics.total_transcript_time,
                "total_chunk_time": self._metrics.total_chunk_time,
                "total_summarize_time": self._metrics.total_summarize_time,
                "total_storage_time": self._metrics.total_storage_time,
                "avg_time_per_video": avg_time_per_video,
                # API usage
                "claude_input_tokens": self._metrics.claude_input_tokens,
                "claude_output_tokens": self._metrics.claude_output_tokens,
                "estimated_cost_usd": round(self._metrics.estimated_cost_usd, 4),
                # Errors
                "transcript_failures": self._metrics.transcript_failures,
                "api_errors": self._metrics.api_errors,
                "network_errors": self._metrics.network_errors,
                "parsing_errors": self._metrics.parsing_errors,
                "storage_errors": self._metrics.storage_errors,
                # Session
                "session_start": self._metrics.session_start.isoformat() if self._metrics.session_start else None,
                "session_end": self._metrics.session_end.isoformat() if self._metrics.session_end else None,
                "session_duration_seconds": session_duration,
            }

    def export_prometheus(self) -> str:
        """
        Export metrics in Prometheus text exposition format.

        Returns:
            Prometheus-formatted metrics string

        Example:
            >>> prometheus_text = collector.export_prometheus()
            >>> with open("/var/lib/prometheus/youtube_pipeline.prom", "w") as f:
            ...     f.write(prometheus_text)
        """
        with self._lock:
            lines = [
                "# HELP youtube_videos_fetched Total number of videos fetched",
                "# TYPE youtube_videos_fetched counter",
                f"youtube_videos_fetched {self._metrics.videos_fetched}",
                "",
                "# HELP youtube_videos_processed Total number of videos successfully processed",
                "# TYPE youtube_videos_processed counter",
                f"youtube_videos_processed {self._metrics.videos_processed}",
                "",
                "# HELP youtube_videos_failed Total number of videos that failed processing",
                "# TYPE youtube_videos_failed counter",
                f"youtube_videos_failed {self._metrics.videos_failed}",
                "",
                "# HELP youtube_transcripts_extracted Total number of transcripts extracted",
                "# TYPE youtube_transcripts_extracted counter",
                f"youtube_transcripts_extracted {self._metrics.transcripts_extracted}",
                "",
                "# HELP youtube_chunks_created Total number of chunks created",
                "# TYPE youtube_chunks_created counter",
                f"youtube_chunks_created {self._metrics.chunks_created}",
                "",
                "# HELP youtube_summaries_generated Total number of summaries generated",
                "# TYPE youtube_summaries_generated counter",
                f"youtube_summaries_generated {self._metrics.summaries_generated}",
                "",
                "# HELP youtube_processing_seconds Time spent in pipeline stages",
                "# TYPE youtube_processing_seconds gauge",
                f'youtube_processing_seconds{{stage="fetch"}} {self._metrics.total_fetch_time:.2f}',
                f'youtube_processing_seconds{{stage="transcript"}} {self._metrics.total_transcript_time:.2f}',
                f'youtube_processing_seconds{{stage="chunk"}} {self._metrics.total_chunk_time:.2f}',
                f'youtube_processing_seconds{{stage="summarize"}} {self._metrics.total_summarize_time:.2f}',
                f'youtube_processing_seconds{{stage="storage"}} {self._metrics.total_storage_time:.2f}',
                "",
                "# HELP youtube_claude_tokens Claude API token usage",
                "# TYPE youtube_claude_tokens counter",
                f'youtube_claude_tokens{{type="input"}} {self._metrics.claude_input_tokens}',
                f'youtube_claude_tokens{{type="output"}} {self._metrics.claude_output_tokens}',
                "",
                "# HELP youtube_claude_cost_usd Estimated Claude API cost in USD",
                "# TYPE youtube_claude_cost_usd gauge",
                f"youtube_claude_cost_usd {self._metrics.estimated_cost_usd:.4f}",
                "",
                "# HELP youtube_errors_total Total errors by type",
                "# TYPE youtube_errors_total counter",
                f'youtube_errors_total{{type="transcript"}} {self._metrics.transcript_failures}',
                f'youtube_errors_total{{type="api"}} {self._metrics.api_errors}',
                f'youtube_errors_total{{type="network"}} {self._metrics.network_errors}',
                f'youtube_errors_total{{type="parsing"}} {self._metrics.parsing_errors}',
                f'youtube_errors_total{{type="storage"}} {self._metrics.storage_errors}',
                "",
            ]
            return "\n".join(lines)

    def reset(self) -> None:
        """
        Reset all metrics to initial state.

        Example:
            >>> collector.reset()  # Start fresh metrics collection
        """
        with self._lock:
            self._metrics.session_end = datetime.now(timezone.utc)
            self._metrics = PipelineMetrics()
            self._metrics.session_start = datetime.now(timezone.utc)
            logger.info("Metrics reset")

    def get_metrics_snapshot(self) -> PipelineMetrics:
        """
        Get a snapshot of current metrics as a dataclass instance.

        Returns:
            Copy of current PipelineMetrics

        Example:
            >>> snapshot = collector.get_metrics_snapshot()
            >>> print(snapshot.videos_processed)
        """
        with self._lock:
            # Create a copy to avoid external modifications
            import copy
            return copy.deepcopy(self._metrics)


def timed(stage: str) -> Callable[[F], F]:
    """
    Decorator to automatically time function execution and record metrics.

    Args:
        stage: Pipeline stage name (fetch, transcript, chunk, summarize, storage)

    Returns:
        Decorated function with timing

    Example:
        >>> @timed("transcript")
        ... def extract_transcript(video_id: str) -> str:
        ...     # ... extraction logic ...
        ...     return transcript
    """

    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Find collector in args/kwargs or use global
            collector = kwargs.get("metrics_collector")
            if not collector:
                # Try to find in self (for instance methods)
                if args and hasattr(args[0], "metrics_collector"):
                    collector = args[0].metrics_collector

            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                duration = time.time() - start_time
                if collector:
                    collector.add_timing(stage, duration)
                logger.debug(
                    "Function timed",
                    function=func.__name__,
                    stage=stage,
                    duration_seconds=duration,
                )

        return wrapper  # type: ignore

    return decorator


# Global metrics collector instance
_global_collector: Optional[MetricsCollector] = None
_collector_lock = threading.Lock()


def get_global_collector() -> MetricsCollector:
    """
    Get or create the global metrics collector instance.

    Returns:
        Global MetricsCollector singleton

    Example:
        >>> collector = get_global_collector()
        >>> collector.increment("videos_processed")
    """
    global _global_collector
    if _global_collector is None:
        with _collector_lock:
            if _global_collector is None:
                _global_collector = MetricsCollector()
    return _global_collector
