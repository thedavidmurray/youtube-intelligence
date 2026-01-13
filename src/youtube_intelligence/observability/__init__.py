"""
Observability module for YouTube Intelligence Pipeline.

Provides structured logging and comprehensive metrics collection
for monitoring pipeline performance, API usage, and errors.

Components:
    - logging: Structured JSON logging with correlation IDs
    - metrics: Counter, timing, and cost tracking with Prometheus export

Example Usage:
    >>> from .observability import (
    ...     setup_logging,
    ...     get_logger,
    ...     MetricsCollector,
    ...     timed,
    ... )
    >>>
    >>> # Configure logging
    >>> setup_logging(log_level="INFO", json_output=True)
    >>>
    >>> # Get logger
    >>> logger = get_logger("pipeline")
    >>> logger.info("Starting pipeline", video_count=10)
    >>>
    >>> # Track metrics
    >>> collector = MetricsCollector()
    >>> collector.increment("videos_processed")
    >>> collector.add_timing("transcript", 1.234)
    >>> collector.record_api_usage(1500, 800)
    >>>
    >>> # Export metrics
    >>> summary = collector.get_summary()
    >>> prometheus_text = collector.export_prometheus()
"""

from .logging import (
    LogContext,
    bind_correlation_id,
    bind_video_context,
    get_logger,
    setup_logging,
    unbind_correlation_id,
    unbind_video_context,
)
from .metrics import (
    MetricsCollector,
    PipelineMetrics,
    get_global_collector,
    timed,
)

__all__ = [
    # Logging exports
    "setup_logging",
    "get_logger",
    "bind_correlation_id",
    "unbind_correlation_id",
    "bind_video_context",
    "unbind_video_context",
    "LogContext",
    # Metrics exports
    "MetricsCollector",
    "PipelineMetrics",
    "get_global_collector",
    "timed",
]
