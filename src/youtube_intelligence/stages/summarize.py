"""
Claude-based summarization stage for YouTube Intelligence Pipeline.

This module implements a multi-layer summarization approach:
1. Layer 1 (Haiku): Extract key facts from transcript chunks
2. Layer 2 (Sonnet): Generate comprehensive summary from facts

The approach balances cost (Haiku for bulk processing) with quality (Sonnet for synthesis).
"""

import os
import json
import asyncio
import logging
from datetime import datetime

from anthropic import AsyncAnthropic
from anthropic.types import Message

from ..models import TranscriptChunk, VideoSummary
from ..retry import async_retry
from ..prompts import get_prompt_template

logger = logging.getLogger(__name__)


class ClaudeSummarizer:
    """
    Multi-layer summarization using Claude models.

    Uses Haiku for fast fact extraction and Sonnet for high-quality synthesis.
    Implements rate limiting and retry logic for reliability.
    """

    # Model identifiers
    HAIKU_MODEL = "claude-3-5-haiku-latest"
    SONNET_MODEL = "claude-sonnet-4-20250514"

    # Rate limiting
    MAX_REQUESTS_PER_SECOND = 10

    # Token limits
    HAIKU_MAX_TOKENS = 1024
    SONNET_MAX_TOKENS = 2048

    def __init__(self, max_concurrent: int = 5, tenant_id: str = None):
        """
        Initialize Claude summarizer.

        Args:
            max_concurrent: Maximum concurrent API requests
            tenant_id: Optional tenant identifier for prompt customization

        Raises:
            ValueError: If ANTHROPIC_API_KEY environment variable is not set
        """
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY environment variable must be set. "
                "Get your API key from https://console.anthropic.com/"
            )

        self.client = AsyncAnthropic(api_key=api_key)
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.rate_limiter = asyncio.Semaphore(self.MAX_REQUESTS_PER_SECOND)

        # Initialize prompt template system
        self.tenant_id = tenant_id or os.getenv("TENANT_ID")
        self.prompt_template = get_prompt_template(tenant_id=self.tenant_id)

        # Track usage for cost monitoring
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.haiku_requests = 0
        self.sonnet_requests = 0

        logger.info(
            f"Initialized ClaudeSummarizer with max_concurrent={max_concurrent}, "
            f"rate_limit={self.MAX_REQUESTS_PER_SECOND}/s, tenant_id={self.tenant_id}"
        )

    async def summarize(
        self,
        video_id: str,
        title: str,
        channel: str,
        chunks: list[TranscriptChunk]
    ) -> VideoSummary:
        """
        Generate comprehensive summary from transcript chunks.

        Process:
        1. Extract key facts from each chunk using Haiku (parallel)
        2. Synthesize facts into summary using Sonnet (single call)

        Args:
            video_id: YouTube video ID
            title: Video title
            channel: Channel name
            chunks: List of transcript chunks

        Returns:
            VideoSummary with all fields populated

        Raises:
            ValueError: If chunks list is empty
            Exception: If API calls fail after retries
        """
        if not chunks:
            raise ValueError(f"Cannot summarize video {video_id}: no chunks provided")

        logger.info(
            f"Starting summarization for {video_id} ({title}) - {len(chunks)} chunks"
        )

        # Layer 1: Extract facts from chunks using Haiku (fast & cheap)
        facts = await self._extract_facts(chunks)
        logger.info(f"Extracted {len(facts)} facts from {len(chunks)} chunks")

        # Layer 2: Generate summary from facts using Sonnet (quality)
        summary_text, takeaways, topics = await self._generate_summary(
            title, channel, facts
        )

        # Build VideoSummary object
        video_summary = VideoSummary(
            video_id=video_id,
            summary=summary_text,
            takeaways=takeaways,
            topics=topics,
            key_facts=facts,
            generated_at=datetime.utcnow(),
            model_used=f"{self.HAIKU_MODEL},{self.SONNET_MODEL}"
        )

        logger.info(
            f"Completed summarization for {video_id}: "
            f"{len(takeaways)} takeaways, {len(topics)} topics"
        )

        return video_summary

    async def _extract_facts(self, chunks: list[TranscriptChunk]) -> list[str]:
        """
        Extract key facts from chunks using Haiku.

        Processes chunks in parallel for speed. Each chunk yields 3-5 facts.

        Args:
            chunks: List of transcript chunks

        Returns:
            Flat list of extracted facts
        """
        async def extract_from_chunk(chunk: TranscriptChunk) -> list[str]:
            """Extract facts from a single chunk."""
            prompt = self._build_fact_extraction_prompt(chunk.text)

            response = await self._call_claude(
                model=self.HAIKU_MODEL,
                prompt=prompt,
                max_tokens=self.HAIKU_MAX_TOKENS,
                temperature=0.3  # Lower temperature for factual extraction
            )

            # Parse bullet list into facts
            facts = []
            for line in response.split('\n'):
                line = line.strip()
                if line.startswith(('•', '-', '*', '—')):
                    fact = line.lstrip('•-*— ').strip()
                    if fact:
                        facts.append(fact)

            logger.debug(
                f"Extracted {len(facts)} facts from chunk {chunk.chunk_index}"
            )
            return facts

        # Process all chunks in parallel (with concurrency control)
        tasks = [extract_from_chunk(chunk) for chunk in chunks]
        fact_lists = await asyncio.gather(*tasks)

        # Flatten list of lists
        all_facts = [fact for facts in fact_lists for fact in facts]
        return all_facts

    async def _generate_summary(
        self,
        title: str,
        channel: str,
        facts: list[str]
    ) -> tuple[str, list[str], list[str]]:
        """
        Generate summary, takeaways, and topics using Sonnet.

        Args:
            title: Video title
            channel: Channel name
            facts: List of extracted facts

        Returns:
            Tuple of (summary_text, takeaways_list, topics_list)

        Raises:
            ValueError: If Sonnet returns invalid JSON
        """
        prompt = self._build_summary_prompt(title, channel, facts)

        response = await self._call_claude(
            model=self.SONNET_MODEL,
            prompt=prompt,
            max_tokens=self.SONNET_MAX_TOKENS,
            temperature=0.5  # Moderate temperature for creative synthesis
        )

        # Parse JSON response
        try:
            # Extract JSON from response (handle markdown code blocks)
            json_text = response.strip()
            if json_text.startswith('```'):
                # Remove markdown code block markers
                lines = json_text.split('\n')
                json_text = '\n'.join(lines[1:-1])

            data = json.loads(json_text)

            summary = data.get("summary", "")
            takeaways = data.get("takeaways", [])
            topics = data.get("topics", [])

            # Validate structure
            if not summary or not takeaways or not topics:
                raise ValueError("Missing required fields in response")

            logger.debug(
                f"Parsed summary: {len(summary)} chars, "
                f"{len(takeaways)} takeaways, {len(topics)} topics"
            )

            return summary, takeaways, topics

        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse Sonnet response: {e}")
            logger.error(f"Raw response: {response}")
            raise ValueError(f"Invalid JSON response from Sonnet: {e}")

    @async_retry(max_attempts=3, base_delay=1.0, exponential_backoff=True)
    async def _call_claude(
        self,
        model: str,
        prompt: str,
        max_tokens: int,
        temperature: float = 0.5
    ) -> str:
        """
        Make API call to Claude with rate limiting and retries.

        Args:
            model: Model identifier (Haiku or Sonnet)
            prompt: User prompt text
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Response text from Claude

        Raises:
            Exception: If API call fails after retries
        """
        # Apply rate limiting
        async with self.rate_limiter:
            # Small delay to smooth out request rate
            await asyncio.sleep(1.0 / self.MAX_REQUESTS_PER_SECOND)

        # Apply concurrency limit
        async with self.semaphore:
            try:
                message: Message = await self.client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    messages=[
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ]
                )

                # Track usage
                self.total_input_tokens += message.usage.input_tokens
                self.total_output_tokens += message.usage.output_tokens

                if model == self.HAIKU_MODEL:
                    self.haiku_requests += 1
                elif model == self.SONNET_MODEL:
                    self.sonnet_requests += 1

                # Extract text from response
                response_text = message.content[0].text

                logger.debug(
                    f"API call successful: model={model}, "
                    f"input_tokens={message.usage.input_tokens}, "
                    f"output_tokens={message.usage.output_tokens}"
                )

                return response_text

            except Exception as e:
                logger.error(f"Claude API call failed: {e}")
                raise

    def _build_fact_extraction_prompt(self, chunk_text: str) -> str:
        """
        Build prompt for extracting facts from a transcript chunk.

        Uses customizable prompt template from tenant configuration or defaults.

        Args:
            chunk_text: Transcript text

        Returns:
            Formatted prompt string
        """
        return self.prompt_template.get_prompt(
            "fact_extraction_prompt",
            variables={"chunk_text": chunk_text}
        )

    def _build_summary_prompt(
        self,
        title: str,
        channel: str,
        facts: list[str]
    ) -> str:
        """
        Build prompt for generating summary from facts.

        Uses customizable prompt template from tenant configuration or defaults.

        Args:
            title: Video title
            channel: Channel name
            facts: List of extracted facts

        Returns:
            Formatted prompt string
        """
        facts_text = '\n'.join(f"- {fact}" for fact in facts)

        return self.prompt_template.get_prompt(
            "summary_prompt",
            variables={
                "title": title,
                "channel": channel,
                "facts_text": facts_text
            }
        )

    def get_usage_stats(self) -> dict:
        """
        Get token usage statistics for cost tracking.

        Returns:
            Dictionary with usage metrics
        """
        # Anthropic pricing (as of January 2025)
        # Haiku: $0.25 per 1M input tokens, $1.25 per 1M output tokens
        # Sonnet: $3 per 1M input tokens, $15 per 1M output tokens

        haiku_cost = (
            (self.total_input_tokens * 0.25 / 1_000_000) +
            (self.total_output_tokens * 1.25 / 1_000_000)
        )

        sonnet_cost = (
            (self.total_input_tokens * 3.00 / 1_000_000) +
            (self.total_output_tokens * 15.00 / 1_000_000)
        )

        return {
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_tokens": self.total_input_tokens + self.total_output_tokens,
            "haiku_requests": self.haiku_requests,
            "sonnet_requests": self.sonnet_requests,
            "estimated_haiku_cost_usd": round(haiku_cost, 4),
            "estimated_sonnet_cost_usd": round(sonnet_cost, 4),
            "estimated_total_cost_usd": round(haiku_cost + sonnet_cost, 4)
        }

    def log_usage_stats(self):
        """Log current usage statistics."""
        stats = self.get_usage_stats()
        logger.info(
            f"Claude API Usage: "
            f"{stats['total_tokens']} tokens "
            f"({stats['total_input_tokens']} in, {stats['total_output_tokens']} out), "
            f"{stats['haiku_requests']} Haiku calls, "
            f"{stats['sonnet_requests']} Sonnet calls, "
            f"Est. cost: ${stats['estimated_total_cost_usd']:.4f}"
        )
