"""
Semantic chunking stage for YouTube Intelligence Pipeline.

This module splits long video transcripts into semantic chunks for LLM processing,
attempting to maintain coherence by breaking on sentence boundaries and estimating
timestamps based on character positions.
"""

import logging
import re
from typing import Optional

try:
    import tiktoken
    TIKTOKEN_AVAILABLE = True
except ImportError:
    TIKTOKEN_AVAILABLE = False

from ..models import TranscriptChunk

logger = logging.getLogger(__name__)


class SemanticChunker:
    """
    Chunks transcripts into semantic segments with estimated timestamps.

    Features:
    - Breaks on sentence boundaries when possible
    - Maintains overlap between chunks for context continuity
    - Estimates timestamps based on character position ratios
    - Uses tiktoken when available for accurate token counting

    Attributes:
        target_tokens: Target size for each chunk in tokens (default: 500)
        overlap_tokens: Number of overlapping tokens between chunks (default: 50)
        min_chunk_tokens: Minimum chunk size to avoid tiny fragments (default: 100)
    """

    # Sentence boundary patterns (in order of preference)
    SENTENCE_ENDINGS = [
        r'[.!?]\s+',     # Standard sentence endings with space
        r'[.!?]$',       # End of text
        r'\n\n+',        # Paragraph breaks
        r'\n',           # Line breaks
    ]

    # Character-to-token ratio for estimation (conservative estimate)
    CHARS_PER_TOKEN = 4.0

    def __init__(
        self,
        target_tokens: int = 500,
        overlap_tokens: int = 50,
        min_chunk_tokens: int = 100
    ):
        """
        Initialize the semantic chunker.

        Args:
            target_tokens: Target chunk size in tokens (default: 500)
            overlap_tokens: Overlap between chunks in tokens (default: 50)
            min_chunk_tokens: Minimum chunk size to avoid fragments (default: 100)

        Raises:
            ValueError: If parameters are invalid (overlap >= target, etc.)
        """
        if overlap_tokens >= target_tokens:
            raise ValueError(
                f"overlap_tokens ({overlap_tokens}) must be less than "
                f"target_tokens ({target_tokens})"
            )

        if min_chunk_tokens > target_tokens:
            raise ValueError(
                f"min_chunk_tokens ({min_chunk_tokens}) cannot exceed "
                f"target_tokens ({target_tokens})"
            )

        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens
        self.min_chunk_tokens = min_chunk_tokens

        # Initialize tiktoken encoder if available
        self._tokenizer: Optional[tiktoken.Encoding] = None
        if TIKTOKEN_AVAILABLE:
            try:
                self._tokenizer = tiktoken.get_encoding("cl100k_base")
                logger.debug("Using tiktoken for accurate token counting")
            except Exception as e:
                logger.warning(f"Failed to initialize tiktoken: {e}, falling back to heuristic")
        else:
            logger.debug("tiktoken not available, using character-based heuristic")

    def chunk(
        self,
        video_id: str,
        transcript: str,
        duration_seconds: int
    ) -> list[TranscriptChunk]:
        """
        Chunk transcript into semantic segments with estimated timestamps.

        Args:
            video_id: YouTube video ID
            transcript: Full transcript text
            duration_seconds: Video duration for timestamp estimation

        Returns:
            List of TranscriptChunk objects with estimated timestamps

        Raises:
            ValueError: If inputs are invalid (empty transcript, negative duration, etc.)
        """
        # Validate inputs
        if not video_id:
            raise ValueError("video_id cannot be empty")

        if not transcript or not transcript.strip():
            logger.warning(f"Empty transcript for video {video_id}")
            return []

        if duration_seconds <= 0:
            raise ValueError(f"duration_seconds must be positive, got {duration_seconds}")

        transcript = transcript.strip()
        total_chars = len(transcript)

        # Handle very short transcripts (single chunk)
        estimated_tokens = self._estimate_tokens(transcript)
        if estimated_tokens <= self.target_tokens:
            logger.info(
                f"Transcript for {video_id} fits in single chunk "
                f"({estimated_tokens} tokens)"
            )
            return [
                TranscriptChunk(
                    video_id=video_id,
                    chunk_index=0,
                    text=transcript,
                    token_count=estimated_tokens,
                    start_seconds=0.0,
                    end_seconds=float(duration_seconds)
                )
            ]

        # Perform chunking
        chunks = self._create_chunks(video_id, transcript, duration_seconds, total_chars)

        # Log statistics
        total_tokens = sum(c.token_count for c in chunks)
        avg_tokens = total_tokens / len(chunks) if chunks else 0
        logger.info(
            f"Chunked {video_id}: {len(chunks)} chunks, "
            f"avg {avg_tokens:.0f} tokens/chunk, "
            f"total {total_tokens} tokens"
        )

        return chunks

    def _create_chunks(
        self,
        video_id: str,
        transcript: str,
        duration_seconds: int,
        total_chars: int
    ) -> list[TranscriptChunk]:
        """
        Create overlapping chunks from transcript.

        Args:
            video_id: YouTube video ID
            transcript: Full transcript text
            duration_seconds: Video duration
            total_chars: Total character count (pre-calculated)

        Returns:
            List of TranscriptChunk objects
        """
        chunks: list[TranscriptChunk] = []
        chunk_index = 0
        current_pos = 0

        while current_pos < total_chars:
            # Calculate target end position for this chunk
            target_chars = int(self.target_tokens * self.CHARS_PER_TOKEN)
            target_end = min(current_pos + target_chars, total_chars)

            # Find best sentence boundary near target
            chunk_end = self._find_sentence_boundary(transcript, current_pos, target_end)

            # Extract chunk text
            chunk_text = transcript[current_pos:chunk_end].strip()

            # Skip empty chunks
            if not chunk_text:
                break

            # Calculate token count
            token_count = self._estimate_tokens(chunk_text)

            # Estimate timestamps
            start_time, end_time = self._estimate_timestamps(
                chunk_start=current_pos,
                chunk_end=chunk_end,
                total_chars=total_chars,
                duration=duration_seconds
            )

            # Create chunk
            chunks.append(
                TranscriptChunk(
                    video_id=video_id,
                    chunk_index=chunk_index,
                    text=chunk_text,
                    token_count=token_count,
                    start_seconds=start_time,
                    end_seconds=end_time
                )
            )

            # Move to next chunk with overlap
            overlap_chars = int(self.overlap_tokens * self.CHARS_PER_TOKEN)
            next_pos = chunk_end - overlap_chars

            # Ensure we're making meaningful progress (at least min_chunk size forward)
            min_progress = int(self.min_chunk_tokens * self.CHARS_PER_TOKEN)
            if next_pos < current_pos + min_progress:
                next_pos = chunk_end

            current_pos = next_pos
            chunk_index += 1

            # Safety check to prevent infinite loops
            if chunk_index > 1000:
                logger.error(
                    f"Chunking exceeded 1000 chunks for {video_id}, "
                    f"aborting at position {current_pos}/{total_chars}"
                )
                break

        return chunks

    def _find_sentence_boundary(
        self,
        text: str,
        start_pos: int,
        target_pos: int
    ) -> int:
        """
        Find the best sentence boundary near the target position.

        Searches for sentence endings in a window around the target position,
        preferring to break slightly before target rather than after.

        Args:
            text: Full text to search
            start_pos: Start position of current chunk
            target_pos: Ideal end position

        Returns:
            Best boundary position (or target_pos if no good boundary found)
        """
        if target_pos >= len(text):
            return len(text)

        # Define search window (prefer breaking slightly early)
        window_size = int(self.target_tokens * self.CHARS_PER_TOKEN * 0.2)  # 20% flexibility
        search_start = max(start_pos, target_pos - window_size)
        search_end = min(len(text), target_pos + window_size // 2)

        # Try each sentence ending pattern in order of preference
        for pattern in self.SENTENCE_ENDINGS:
            matches = list(re.finditer(pattern, text[search_start:search_end]))
            if matches:
                # Find match closest to target (prefer earlier if equidistant)
                best_match = min(
                    matches,
                    key=lambda m: (
                        abs((search_start + m.end()) - target_pos),
                        -(search_start + m.end())  # Tiebreaker: prefer earlier
                    )
                )
                boundary = search_start + best_match.end()

                # Ensure we're making progress
                if boundary > start_pos:
                    return boundary

        # No good boundary found - use target position
        # But ensure we're not breaking in the middle of a word
        while target_pos < len(text) and not text[target_pos].isspace():
            target_pos += 1

        return target_pos

    def _estimate_tokens(self, text: str) -> int:
        """
        Estimate token count for text.

        Uses tiktoken if available for accurate counting, otherwise falls
        back to character-based heuristic.

        Args:
            text: Text to count tokens for

        Returns:
            Estimated token count
        """
        if self._tokenizer is not None:
            try:
                return len(self._tokenizer.encode(text))
            except Exception as e:
                logger.warning(f"tiktoken encoding failed: {e}, using fallback")

        # Fallback: character-based heuristic
        return max(1, int(len(text) / self.CHARS_PER_TOKEN))

    def _estimate_timestamps(
        self,
        chunk_start: int,
        chunk_end: int,
        total_chars: int,
        duration: int
    ) -> tuple[float, float]:
        """
        Estimate start and end timestamps based on character positions.

        Assumes roughly uniform speech rate throughout the video. Note that
        because chunks overlap, consecutive chunks will have overlapping
        timestamp ranges (e.g., chunk 0: 0-60s, chunk 1: 50-110s).

        Args:
            chunk_start: Character position where chunk starts
            chunk_end: Character position where chunk ends
            total_chars: Total characters in transcript
            duration: Video duration in seconds

        Returns:
            Tuple of (start_seconds, end_seconds) as floats
        """
        if total_chars == 0:
            return (0.0, float(duration))

        # Calculate position ratios
        start_ratio = chunk_start / total_chars
        end_ratio = chunk_end / total_chars

        # Convert to timestamps
        start_seconds = start_ratio * duration
        end_seconds = end_ratio * duration

        # Clamp to valid range
        start_seconds = max(0.0, min(start_seconds, duration))
        end_seconds = max(start_seconds, min(end_seconds, duration))

        return (start_seconds, end_seconds)
