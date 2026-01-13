"""
Structured logging for YouTube Intelligence Pipeline.

Provides JSON-formatted logs with correlation IDs for distributed tracing.
Uses structlog for structured logging with timestamps, log levels, and context.
"""

import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import structlog
from structlog.types import EventDict, Processor


def add_timestamp(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
    """Add ISO 8601 timestamp to log events."""
    event_dict["timestamp"] = datetime.now(timezone.utc).isoformat()
    return event_dict


def add_log_level(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
    """Add log level to event dict."""
    event_dict["level"] = method_name
    return event_dict


def add_module_name(logger: Any, method_name: str, event_dict: EventDict) -> EventDict:
    """Add module name from logger name."""
    if hasattr(logger, "name"):
        event_dict["module"] = logger.name
    return event_dict


def setup_logging(
    log_level: str = "INFO",
    json_output: bool = True,
    log_file: Optional[Path] = None,
) -> None:
    """
    Configure structured logging for the YouTube Intelligence Pipeline.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        json_output: If True, output logs as JSON. If False, use human-readable format.
        log_file: Optional path to log file. If None, logs only to console.

    Example:
        >>> setup_logging(log_level="INFO", json_output=True)
        >>> logger = get_logger("pipeline")
        >>> logger.info("Video processed", video_id="xyz123", duration_ms=1234)
    """
    # Convert string log level to logging constant
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # Configure stdlib logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=numeric_level,
    )

    # Build processor chain
    processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        add_timestamp,
        add_log_level,
        add_module_name,
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.dev.set_exc_info,
    ]

    # Add appropriate renderer based on output format
    if json_output:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Configure file logging if specified
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(numeric_level)
        logging.root.addHandler(file_handler)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Get a structured logger instance.

    Args:
        name: Logger name (typically module name)

    Returns:
        Configured structlog logger

    Example:
        >>> logger = get_logger("fetchers.channel")
        >>> logger.info("Channel fetched", channel_id="UCxyz", video_count=10)
    """
    return structlog.get_logger(name)


def bind_correlation_id(correlation_id: str) -> None:
    """
    Bind a correlation ID to the current context.

    This allows tracing a single video through all pipeline stages.

    Args:
        correlation_id: Unique identifier (typically video_id)

    Example:
        >>> bind_correlation_id("xyz123")
        >>> logger.info("Processing video")  # Will include correlation_id in logs
    """
    structlog.contextvars.bind_contextvars(correlation_id=correlation_id)


def unbind_correlation_id() -> None:
    """Remove correlation ID from current context."""
    structlog.contextvars.unbind_contextvars("correlation_id")


def bind_video_context(video_id: str, **kwargs: Any) -> None:
    """
    Bind video-specific context to logs.

    Args:
        video_id: YouTube video ID
        **kwargs: Additional context (title, channel_id, etc.)

    Example:
        >>> bind_video_context(
        ...     video_id="xyz123",
        ...     title="ML Tutorial",
        ...     channel_id="UCabc"
        ... )
    """
    structlog.contextvars.bind_contextvars(
        video_id=video_id,
        **kwargs,
    )


def unbind_video_context() -> None:
    """Clear video context from logs."""
    structlog.contextvars.clear_contextvars()


class LogContext:
    """
    Context manager for temporary log context.

    Example:
        >>> with LogContext(video_id="xyz123", stage="transcript"):
        ...     logger.info("Processing")  # Includes video_id and stage
        ... # Context automatically cleared
    """

    def __init__(self, **context: Any):
        """Initialize with context to bind."""
        self.context = context

    def __enter__(self) -> "LogContext":
        """Bind context when entering."""
        structlog.contextvars.bind_contextvars(**self.context)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Unbind context when exiting."""
        for key in self.context:
            structlog.contextvars.unbind_contextvars(key)


# Module-level logger for internal use
_logger = structlog.get_logger(__name__)
