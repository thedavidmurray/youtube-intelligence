"""
Transcript extraction stage for YouTube Intelligence Pipeline.

Extracts video transcripts using yt-dlp with fallback strategies:
1. Manual captions (en, en-US)
2. Auto-generated captions
3. Video description fallback

Handles VTT parsing, deduplication, and caching.
"""

import asyncio
import html
import logging
import os
import re
from pathlib import Path
from typing import Optional
from ..config import get_project_root


def get_default_cache_dir() -> Path:
    """
    Get default transcript cache directory from environment or fallback.

    Priority:
    1. TRANSCRIPT_CACHE_DIR environment variable
    2. DATA_ROOT/transcripts
    3. PROJECT_ROOT/data/transcripts
    4. Default fallback path
    """
    if os.environ.get("TRANSCRIPT_CACHE_DIR"):
        return Path(os.environ["TRANSCRIPT_CACHE_DIR"])
    if os.environ.get("DATA_ROOT"):
        return Path(os.environ["DATA_ROOT"]) / "transcripts"
    if os.environ.get("PROJECT_ROOT"):
        return Path(os.environ["PROJECT_ROOT"]) / "data" / "transcripts"
    return get_project_root() / "data" / "transcripts"

from ..models import TranscriptSource

logger = logging.getLogger(__name__)


class TranscriptExtractor:
    """
    Extract transcripts from YouTube videos using yt-dlp.

    Implements priority-based caption extraction with caching and
    comprehensive error handling.

    Attributes:
        cache_dir: Directory for storing transcript cache files
        timeout: Maximum seconds to wait for yt-dlp extraction
    """

    def __init__(self, cache_dir: Path, timeout: int = 120):
        """
        Initialize TranscriptExtractor.

        Args:
            cache_dir: Path to cache directory for transcripts
            timeout: Timeout in seconds for yt-dlp operations
        """
        self.cache_dir = Path(cache_dir)
        self.timeout = timeout

        # Create cache directory if it doesn't exist
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        logger.info(
            f"TranscriptExtractor initialized with cache_dir={cache_dir}, timeout={timeout}s"
        )

    async def extract(self, video_id: str) -> tuple[str, TranscriptSource]:
        """
        Extract transcript for a video.

        Implements the following priority chain:
        1. Check cache first
        2. Try manual captions (en, en-US)
        3. Try auto-generated captions
        4. Fall back to video description
        5. Return empty string with FAILED source

        Args:
            video_id: YouTube video ID (11 characters)

        Returns:
            Tuple of (transcript_text, source_type)
        """
        # Check cache first
        cache_file = self.cache_dir / f"{video_id}.txt"
        if cache_file.exists():
            try:
                text = cache_file.read_text(encoding='utf-8')
                if text.strip():
                    logger.info(f"Loaded transcript from cache: {video_id}")
                    return text, TranscriptSource.CACHED
            except Exception as e:
                logger.warning(f"Failed to load cached transcript for {video_id}: {e}")

        # Try extracting transcript with priority chain
        logger.info(f"Extracting transcript for video: {video_id}")

        # Step 1: Try manual captions
        text, source = await self._extract_manual_captions(video_id)
        if text:
            await self._save_to_cache(video_id, text)
            return text, source

        # Step 2: Try auto-generated captions
        text, source = await self._extract_auto_captions(video_id)
        if text:
            await self._save_to_cache(video_id, text)
            return text, source

        # Step 3: Fall back to video description
        text, source = await self._extract_description(video_id)
        if text:
            await self._save_to_cache(video_id, text)
            return text, source

        # Step 4: All sources failed
        logger.warning(f"All transcript sources failed for video: {video_id}")
        return "", TranscriptSource.FAILED

    async def _extract_manual_captions(self, video_id: str) -> tuple[str, TranscriptSource]:
        """
        Extract manual/official captions.

        Args:
            video_id: YouTube video ID

        Returns:
            Tuple of (transcript_text, source_type)
        """
        # Try en first, then en-US
        for lang in ['en', 'en-US']:
            cmd = [
                'yt-dlp',
                '--skip-download',
                '--write-subs',
                '--sub-lang', lang,
                '--sub-format', 'vtt',
                '--output', '-',
                '--print', '%(subtitles)s',
                f'https://www.youtube.com/watch?v={video_id}'
            ]

            try:
                result = await self._run_command(cmd)
                if result and 'None' not in result:
                    # Download the actual subtitle file
                    vtt_content = await self._download_subtitles(video_id, lang, auto=False)
                    if vtt_content:
                        text = self._parse_vtt(vtt_content)
                        text = self._clean_transcript(text)
                        if text:
                            logger.info(f"Extracted manual captions ({lang}) for {video_id}")
                            return text, TranscriptSource.MANUAL
            except Exception as e:
                logger.debug(f"Failed to extract manual captions ({lang}) for {video_id}: {e}")
                continue

        return "", TranscriptSource.FAILED

    async def _extract_auto_captions(self, video_id: str) -> tuple[str, TranscriptSource]:
        """
        Extract auto-generated captions.

        Args:
            video_id: YouTube video ID

        Returns:
            Tuple of (transcript_text, source_type)
        """
        # Try en first, then en-US
        for lang in ['en', 'en-US']:
            try:
                vtt_content = await self._download_subtitles(video_id, lang, auto=True)
                if vtt_content:
                    text = self._parse_vtt(vtt_content)
                    text = self._clean_transcript(text)
                    if text:
                        logger.info(f"Extracted auto-generated captions ({lang}) for {video_id}")
                        return text, TranscriptSource.AUTO
            except Exception as e:
                logger.debug(f"Failed to extract auto captions ({lang}) for {video_id}: {e}")
                continue

        return "", TranscriptSource.FAILED

    async def _extract_description(self, video_id: str) -> tuple[str, TranscriptSource]:
        """
        Extract video description as fallback.

        Args:
            video_id: YouTube video ID

        Returns:
            Tuple of (description_text, source_type)
        """
        cmd = [
            'yt-dlp',
            '--skip-download',
            '--print', '%(description)s',
            f'https://www.youtube.com/watch?v={video_id}'
        ]

        try:
            description = await self._run_command(cmd)
            if description and description.strip():
                text = self._clean_transcript(description)
                logger.info(f"Using video description as fallback for {video_id}")
                return text, TranscriptSource.DESCRIPTION
        except Exception as e:
            logger.warning(f"Failed to extract description for {video_id}: {e}")

        return "", TranscriptSource.FAILED

    async def _download_subtitles(
        self,
        video_id: str,
        lang: str,
        auto: bool = False
    ) -> Optional[str]:
        """
        Download subtitle file content.

        Args:
            video_id: YouTube video ID
            lang: Language code (e.g., 'en', 'en-US')
            auto: Whether to try auto-generated captions

        Returns:
            VTT content as string, or None if failed
        """
        cmd = [
            'yt-dlp',
            '--skip-download',
            '--write-subs',
            '--sub-lang', lang,
            '--sub-format', 'vtt',
            '--output', f'/tmp/{video_id}.%(ext)s',
            f'https://www.youtube.com/watch?v={video_id}'
        ]

        if auto:
            cmd.insert(3, '--write-auto-subs')

        try:
            await self._run_command(cmd)

            # Read the generated VTT file
            vtt_file = Path(f'/tmp/{video_id}.en.vtt')
            if not vtt_file.exists():
                vtt_file = Path(f'/tmp/{video_id}.{lang}.vtt')

            if vtt_file.exists():
                content = vtt_file.read_text(encoding='utf-8')
                # Clean up temp file
                vtt_file.unlink(missing_ok=True)
                return content
        except Exception as e:
            logger.debug(f"Failed to download subtitles ({lang}, auto={auto}) for {video_id}: {e}")

        return None

    async def _run_command(self, cmd: list[str]) -> Optional[str]:
        """
        Run yt-dlp command asynchronously with timeout.

        Args:
            cmd: Command and arguments as list

        Returns:
            Command stdout as string, or None if failed
        """
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=self.timeout
            )

            if process.returncode == 0:
                return stdout.decode('utf-8').strip()
            else:
                logger.debug(f"Command failed with return code {process.returncode}: {stderr.decode('utf-8')}")
                return None

        except asyncio.TimeoutError:
            logger.warning(f"Command timed out after {self.timeout}s: {' '.join(cmd)}")
            try:
                process.kill()
                await process.wait()
            except:
                pass
            return None

        except Exception as e:
            logger.debug(f"Command execution failed: {e}")
            return None

    def _parse_vtt(self, vtt_content: str) -> str:
        """
        Parse VTT format to plain text.

        Removes:
        - VTT headers
        - Timestamps
        - Caption positioning tags
        - Duplicate lines

        Args:
            vtt_content: Raw VTT file content

        Returns:
            Plain text transcript
        """
        lines = []
        seen_lines = set()

        for line in vtt_content.split('\n'):
            line = line.strip()

            # Skip empty lines
            if not line:
                continue

            # Skip VTT headers
            if line.startswith('WEBVTT') or line.startswith('Kind:') or line.startswith('Language:'):
                continue

            # Skip timestamp lines (format: 00:00:00.000 --> 00:00:05.000)
            if '-->' in line:
                continue

            # Skip cue identifiers (just numbers)
            if line.isdigit():
                continue

            # Remove VTT positioning tags (e.g., <c>, </c>, <v Speaker>, align:start)
            line = re.sub(r'<[^>]+>', '', line)
            line = re.sub(r'\balign:\w+\b', '', line)
            line = line.strip()

            # Skip duplicate consecutive lines (common in auto-captions)
            if line and line not in seen_lines:
                lines.append(line)
                seen_lines.add(line)

        return ' '.join(lines)

    def _clean_transcript(self, text: str) -> str:
        """
        Clean and normalize transcript text.

        Removes:
        - HTML entities
        - Extra whitespace
        - Special characters that may cause issues

        Args:
            text: Raw transcript text

        Returns:
            Cleaned transcript text
        """
        # Decode HTML entities
        text = html.unescape(text)

        # Remove multiple consecutive spaces
        text = re.sub(r'\s+', ' ', text)

        # Remove leading/trailing whitespace
        text = text.strip()

        # Remove any remaining control characters
        text = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', text)

        return text

    async def _save_to_cache(self, video_id: str, text: str) -> None:
        """
        Save transcript to cache file.

        Args:
            video_id: YouTube video ID
            text: Transcript text to cache
        """
        try:
            cache_file = self.cache_dir / f"{video_id}.txt"
            cache_file.write_text(text, encoding='utf-8')
            logger.debug(f"Cached transcript for {video_id}")
        except Exception as e:
            logger.warning(f"Failed to cache transcript for {video_id}: {e}")


# Convenience function for quick extraction
async def extract_transcript(video_id: str, cache_dir: Optional[Path] = None) -> tuple[str, TranscriptSource]:
    """
    Extract transcript for a single video.

    Convenience function that creates a TranscriptExtractor instance
    and extracts the transcript.

    Args:
        video_id: YouTube video ID
        cache_dir: Optional cache directory (defaults to environment-based path)

    Returns:
        Tuple of (transcript_text, source_type)
    """
    if cache_dir is None:
        cache_dir = get_default_cache_dir()

    extractor = TranscriptExtractor(cache_dir)
    return await extractor.extract(video_id)
