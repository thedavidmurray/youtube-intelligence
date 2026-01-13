"""
Entity extraction stage for YouTube Intelligence Pipeline.

Extracts structured entities from video transcripts including:
- Tools: Software tools, libraries, frameworks
- Repos: GitHub repositories, packages
- Papers: Research papers, arXiv links
- People: Named individuals
- Concepts: Key technical concepts

Uses hybrid approach: regex patterns + Claude Haiku for comprehensive extraction.
"""

import os
import re
import json
import asyncio
import logging
from typing import Optional

from anthropic import AsyncAnthropic
from anthropic.types import Message

from ..retry import async_retry

logger = logging.getLogger(__name__)


class EntityExtractor:
    """
    Hybrid entity extraction using patterns + LLM.

    Combines fast regex pattern matching with Claude Haiku for comprehensive
    entity extraction. Deduplicates results and handles API errors gracefully.
    """

    # Model configuration
    HAIKU_MODEL = "claude-3-5-haiku-latest"
    MAX_TOKENS = 1024
    MAX_REQUESTS_PER_SECOND = 10

    # Pattern regex for common entity formats
    GITHUB_PATTERN = r'github\.com/([a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+)'
    ARXIV_PATTERN = r'arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})'
    NPM_PATTERN = r'npm (?:install|i)\s+(@?[a-z0-9-]+(?:/[a-z0-9-]+)?)'
    PIP_PATTERN = r'pip (?:install)\s+([a-z0-9_-]+)'
    PYPI_PATTERN = r'pypi\.org/project/([a-z0-9_-]+)'

    # Common tool/framework keywords (case-insensitive)
    TOOL_KEYWORDS = {
        'docker', 'kubernetes', 'postgres', 'postgresql', 'redis', 'mongodb', 'mysql',
        'react', 'vue', 'angular', 'svelte', 'nextjs', 'typescript',
        'python', 'javascript', 'rust', 'go', 'java', 'c++',
        'pytorch', 'tensorflow', 'scikit-learn', 'pandas', 'numpy',
        'chromadb', 'pinecone', 'weaviate', 'qdrant', 'milvus',
        'langchain', 'llamaindex', 'haystack', 'semantic-kernel',
        'claude', 'gpt-4', 'gpt-3', 'llama', 'mistral', 'gemini',
        'vscode', 'vim', 'emacs', 'jetbrains', 'cursor',
        'git', 'github', 'gitlab', 'bitbucket',
        'aws', 'gcp', 'azure', 'vercel', 'netlify',
        'fastapi', 'flask', 'django', 'express', 'nestjs',
    }

    def __init__(self, max_concurrent: int = 5):
        """
        Initialize entity extractor.

        Args:
            max_concurrent: Maximum concurrent API requests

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

        # Track statistics
        self.total_extractions = 0
        self.pattern_only_count = 0
        self.llm_used_count = 0
        self.total_input_tokens = 0
        self.total_output_tokens = 0

        logger.info(
            f"Initialized EntityExtractor with max_concurrent={max_concurrent}, "
            f"rate_limit={self.MAX_REQUESTS_PER_SECOND}/s"
        )

    async def extract(
        self,
        transcript: str,
        title: str,
        use_llm: bool = True
    ) -> dict[str, list[str]]:
        """
        Extract entities from transcript and title.

        Process:
        1. Extract entities using regex patterns (fast)
        2. If use_llm=True, extract additional entities using Claude Haiku
        3. Merge and deduplicate results

        Args:
            transcript: Full transcript text
            title: Video title
            use_llm: Whether to use LLM extraction (default: True)

        Returns:
            Dict with entity categories:
            {
                "tools": ["Claude Code", "yt-dlp", "ChromaDB"],
                "repos": ["anthropics/claude-code", "yt-dlp/yt-dlp"],
                "papers": ["arxiv.org/abs/2301.00234"],
                "people": ["Andrej Karpathy", "Dario Amodei"],
                "concepts": ["RAG", "agentic coding", "semantic chunking"]
            }
        """
        self.total_extractions += 1
        combined_text = f"{title}\n\n{transcript}"

        # Step 1: Pattern-based extraction (fast, deterministic)
        pattern_entities = self._extract_patterns(combined_text)

        # Step 2: LLM-based extraction (slower, more comprehensive)
        llm_entities = {}
        if use_llm:
            try:
                llm_entities = await self._extract_with_llm(combined_text, title)
                self.llm_used_count += 1
            except Exception as e:
                logger.warning(f"LLM extraction failed, using pattern-only results: {e}")
                self.pattern_only_count += 1
        else:
            self.pattern_only_count += 1

        # Step 3: Merge and deduplicate
        merged = self._merge_entities(pattern_entities, llm_entities)

        # Log extraction statistics
        entity_counts = {k: len(v) for k, v in merged.items()}
        logger.info(
            f"Extracted entities: {entity_counts} "
            f"(pattern={sum(len(v) for v in pattern_entities.values())}, "
            f"llm={sum(len(v) for v in llm_entities.values())})"
        )

        return merged

    def _extract_patterns(self, text: str) -> dict[str, list[str]]:
        """
        Extract entities using regex patterns.

        Fast extraction of well-structured entities like GitHub URLs,
        arXiv papers, and package manager commands.

        Args:
            text: Text to extract from

        Returns:
            Dict with extracted entities by category
        """
        entities = {
            "tools": [],
            "repos": [],
            "papers": [],
            "people": [],
            "concepts": []
        }

        # Extract GitHub repos
        github_matches = re.finditer(self.GITHUB_PATTERN, text, re.IGNORECASE)
        for match in github_matches:
            repo = match.group(1)
            if repo not in entities["repos"]:
                entities["repos"].append(repo)

        # Extract arXiv papers
        arxiv_matches = re.finditer(self.ARXIV_PATTERN, text, re.IGNORECASE)
        for match in arxiv_matches:
            paper_id = match.group(1)
            paper_url = f"arxiv.org/abs/{paper_id}"
            if paper_url not in entities["papers"]:
                entities["papers"].append(paper_url)

        # Extract npm packages
        npm_matches = re.finditer(self.NPM_PATTERN, text, re.IGNORECASE)
        for match in npm_matches:
            package = match.group(1)
            if package not in entities["tools"]:
                entities["tools"].append(package)

        # Extract pip packages
        pip_matches = re.finditer(self.PIP_PATTERN, text, re.IGNORECASE)
        for match in pip_matches:
            package = match.group(1)
            if package not in entities["tools"]:
                entities["tools"].append(package)

        # Extract PyPI packages
        pypi_matches = re.finditer(self.PYPI_PATTERN, text, re.IGNORECASE)
        for match in pypi_matches:
            package = match.group(1)
            if package not in entities["tools"]:
                entities["tools"].append(package)

        # Extract tool keywords (case-insensitive word boundary matching)
        text_lower = text.lower()
        words = re.findall(r'\b[a-z0-9_.-]+\b', text_lower)
        for word in words:
            if word in self.TOOL_KEYWORDS and word not in entities["tools"]:
                entities["tools"].append(word)

        return entities

    @async_retry(max_attempts=3, base_delay=1.0, exponential_backoff=True)
    async def _extract_with_llm(
        self,
        text: str,
        title: str
    ) -> dict[str, list[str]]:
        """
        Extract entities using Claude Haiku.

        Uses LLM to extract entities that patterns might miss, including:
        - Tools mentioned without explicit install commands
        - People names (authors, researchers, speakers)
        - Technical concepts and methodologies

        Args:
            text: Full text (title + transcript)
            title: Video title (for context)

        Returns:
            Dict with extracted entities by category

        Raises:
            Exception: If API call fails after retries
        """
        # Truncate text if too long (keep first 4000 words)
        words = text.split()
        if len(words) > 4000:
            text = ' '.join(words[:4000]) + "..."
            logger.debug(f"Truncated text from {len(words)} to 4000 words for LLM extraction")

        prompt = f"""Extract structured entities from this video transcript.

Video Title: {title}

Instructions:
1. Extract tools/technologies: software, libraries, frameworks, platforms
2. Extract repos: GitHub repositories or package names (format as "user/repo" or "package-name")
3. Extract papers: research papers or arXiv references (format as "arxiv.org/abs/XXXX.XXXXX")
4. Extract people: named individuals (authors, researchers, speakers mentioned by name)
5. Extract concepts: key technical concepts, methodologies, techniques

Return ONLY a valid JSON object with these exact keys: tools, repos, papers, people, concepts
Each value should be an array of strings. If none found for a category, use empty array.

Example format:
{{
  "tools": ["Docker", "PostgreSQL", "FastAPI"],
  "repos": ["anthropics/anthropic-sdk-python", "langchain"],
  "papers": ["arxiv.org/abs/2301.00234"],
  "people": ["Andrej Karpathy", "Dario Amodei"],
  "concepts": ["retrieval augmented generation", "prompt engineering", "zero-shot learning"]
}}

Transcript:
{text}"""

        async with self.semaphore:
            async with self.rate_limiter:
                message: Message = await self.client.messages.create(
                    model=self.HAIKU_MODEL,
                    max_tokens=self.MAX_TOKENS,
                    temperature=0.0,  # Deterministic for entity extraction
                    messages=[
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ]
                )

        # Track token usage
        self.total_input_tokens += message.usage.input_tokens
        self.total_output_tokens += message.usage.output_tokens

        # Parse JSON response
        try:
            response_text = message.content[0].text.strip()

            # Extract JSON from markdown code blocks if present
            if response_text.startswith("```"):
                lines = response_text.split('\n')
                response_text = '\n'.join(lines[1:-1])  # Remove ``` markers

            entities = json.loads(response_text)

            # Validate structure
            required_keys = {"tools", "repos", "papers", "people", "concepts"}
            if not all(k in entities for k in required_keys):
                logger.warning(f"LLM response missing keys: {required_keys - set(entities.keys())}")
                # Add missing keys with empty lists
                for key in required_keys:
                    if key not in entities:
                        entities[key] = []

            # Ensure all values are lists
            for key in entities:
                if not isinstance(entities[key], list):
                    entities[key] = []

            return entities

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.debug(f"Response was: {response_text[:200]}")
            raise ValueError(f"Invalid JSON response from LLM: {e}")

    def _merge_entities(
        self,
        pattern_entities: dict[str, list[str]],
        llm_entities: dict[str, list[str]]
    ) -> dict[str, list[str]]:
        """
        Merge and deduplicate entities from both sources.

        Handles case-insensitive deduplication while preserving
        the better-cased version (prefers LLM casing for readability).

        Args:
            pattern_entities: Entities from regex patterns
            llm_entities: Entities from LLM extraction

        Returns:
            Merged dict with deduplicated entities
        """
        merged = {
            "tools": [],
            "repos": [],
            "papers": [],
            "people": [],
            "concepts": []
        }

        for category in merged.keys():
            # Combine both sources
            pattern_items = pattern_entities.get(category, [])
            llm_items = llm_entities.get(category, [])

            # Deduplicate case-insensitively
            seen = {}  # lowercase -> best_cased_version

            # Process pattern matches first
            for item in pattern_items:
                item_lower = item.lower().strip()
                if item_lower and item_lower not in seen:
                    seen[item_lower] = item

            # Process LLM matches (prefer LLM casing)
            for item in llm_items:
                item_lower = item.lower().strip()
                if item_lower and item_lower not in seen:
                    seen[item_lower] = item
                elif item_lower and len(item) > len(seen[item_lower]):
                    # Prefer longer version (often more complete)
                    seen[item_lower] = item

            # Sort alphabetically for consistency
            merged[category] = sorted(seen.values())

        return merged

    def get_statistics(self) -> dict:
        """
        Get extraction statistics for monitoring.

        Returns:
            Dict with statistics:
            {
                "total_extractions": 42,
                "llm_used": 38,
                "pattern_only": 4,
                "total_input_tokens": 125000,
                "total_output_tokens": 8500,
                "avg_input_tokens": 3289,
                "avg_output_tokens": 223
            }
        """
        return {
            "total_extractions": self.total_extractions,
            "llm_used": self.llm_used_count,
            "pattern_only": self.pattern_only_count,
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "avg_input_tokens": (
                self.total_input_tokens // self.llm_used_count
                if self.llm_used_count > 0 else 0
            ),
            "avg_output_tokens": (
                self.total_output_tokens // self.llm_used_count
                if self.llm_used_count > 0 else 0
            )
        }
