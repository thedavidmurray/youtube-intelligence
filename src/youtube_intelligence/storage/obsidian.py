"""
Obsidian vault writer for YouTube Intelligence Pipeline.

This module handles writing video notes and weekly digests to the Obsidian vault.
Individual video notes are organized by channel, and weekly digests aggregate
all processed videos.
"""

import os
from pathlib import Path
from datetime import datetime
from typing import Optional
import re

from ..models import VideoMetadata, VideoSummary
from ..config import get_project_root


def get_default_vault_path() -> str:
    """
    Get default vault path from environment or fallback.

    Priority:
    1. VAULT_ROOT environment variable
    2. PROJECT_ROOT/vault (if PROJECT_ROOT set)
    3. Default fallback path
    """
    if os.environ.get("VAULT_ROOT"):
        return os.environ["VAULT_ROOT"]
    if os.environ.get("PROJECT_ROOT"):
        return str(Path(os.environ["PROJECT_ROOT"]) / "vault")
    return str(get_project_root() / "vault")


class ObsidianWriter:
    """
    Writer for Obsidian vault integration.

    Creates structured notes in the vault with proper YAML frontmatter,
    wikilinks, and tags for seamless integration with Obsidian workflows.
    """

    def __init__(self, vault_path: Optional[Path | str] = None):
        """
        Initialize Obsidian writer.

        Args:
            vault_path: Path to the Obsidian vault root directory. If None, uses environment-based default.
        """
        self.vault_path = Path(vault_path) if vault_path is not None else Path(get_default_vault_path())
        self.knowledge_path = self.vault_path / "03-Knowledge" / "youtube"
        self.inbox_path = self.vault_path / "00-Inbox" / "youtube"

        # Ensure base directories exist
        self.knowledge_path.mkdir(parents=True, exist_ok=True)
        self.inbox_path.mkdir(parents=True, exist_ok=True)

    def write_video_note(
        self,
        video: VideoMetadata,
        summary: VideoSummary,
        entities: Optional[dict] = None
    ) -> Path:
        """
        Write individual video note to the vault.

        Args:
            video: Video metadata
            summary: AI-generated video summary
            entities: Optional entities dict (defaults to summary.entities if not provided)

        Returns:
            Path to the created note file
        """
        # Use entities from summary if not explicitly provided
        if entities is None:
            entities = summary.entities

        # Ensure channel folder exists
        channel_path = self._ensure_channel_folder(video.channel_name)

        # Create sanitized filename
        safe_title = self._sanitize_filename(video.title)
        note_path = channel_path / f"{safe_title}.md"

        # Build frontmatter
        frontmatter = self._build_frontmatter(video, summary)

        # Build note content
        content = self._build_video_content(video, summary, entities)

        # Write complete note
        full_content = f"{frontmatter}\n{content}"
        note_path.write_text(full_content, encoding="utf-8")

        return note_path

    def write_weekly_digest(
        self,
        results: list[tuple[VideoMetadata, VideoSummary]]
    ) -> Path:
        """
        Write weekly digest note with all processed videos.

        Args:
            results: List of (video, summary) tuples to include in digest

        Returns:
            Path to the created digest note file
        """
        # Generate digest filename with current date
        today = datetime.now()
        digest_filename = f"weekly-digest-{today.strftime('%Y-%m-%d')}.md"
        digest_path = self.inbox_path / digest_filename

        # Build digest content
        content = self._build_digest_content(results, today)

        # Write digest
        digest_path.write_text(content, encoding="utf-8")

        return digest_path

    def _build_frontmatter(self, video: VideoMetadata, summary: VideoSummary) -> str:
        """
        Build YAML frontmatter for a video note.

        Args:
            video: Video metadata
            summary: Video summary

        Returns:
            YAML frontmatter string with --- delimiters
        """
        # Format sources
        sources_yaml = "\n".join(f"  - {source}" for source in video.sources)

        # Format topics as tags (lowercase, no spaces)
        topics_yaml = "\n".join(
            f"  - {self._format_tag(topic)}" for topic in summary.topics
        )

        frontmatter = f"""---
video_id: {video.video_id}
title: "{self._escape_yaml_string(video.title)}"
channel: {self._escape_yaml_string(video.channel_name)}
published: {video.published_at.strftime('%Y-%m-%d')}
duration: {self._format_duration(video.duration_seconds)}
sources:
{sources_yaml}
topics:
{topics_yaml}
url: {video.url}
processed: {datetime.now().strftime('%Y-%m-%d')}
---"""
        return frontmatter

    def _build_video_content(
        self,
        video: VideoMetadata,
        summary: VideoSummary,
        entities: dict
    ) -> str:
        """
        Build main content body for a video note.

        Args:
            video: Video metadata
            summary: Video summary
            entities: Extracted entities

        Returns:
            Markdown content string
        """
        # Header section
        content = [
            f"\n# {video.title}\n",
            f"**Channel**: [[{video.channel_name}]]",
            f"**Duration**: {self._format_duration(video.duration_seconds)}",
            f"**Published**: {video.published_at.strftime('%Y-%m-%d')}\n",
        ]

        # Summary section
        content.append("## Summary\n")
        content.append(f"{summary.summary}\n")

        # Key takeaways section
        if summary.takeaways:
            content.append("## Key Takeaways\n")
            for takeaway in summary.takeaways:
                content.append(f"- {takeaway}")
            content.append("")

        # Topics section with hashtags
        if summary.topics:
            content.append("## Topics\n")
            tags = " ".join(f"#{self._format_tag(topic)}" for topic in summary.topics)
            content.append(f"{tags}\n")

        # Entities section
        if entities and any(entities.values()):
            content.append("## Entities\n")

            # Tools mentioned
            if entities.get("tools"):
                content.append("### Tools Mentioned")
                for tool in entities["tools"]:
                    content.append(f"- {tool}")
                content.append("")

            # Repositories
            if entities.get("repos"):
                content.append("### Repos")
                for repo in entities["repos"]:
                    # Format as markdown link if it looks like a GitHub URL or owner/repo format
                    if "/" in repo and not repo.startswith("http"):
                        content.append(f"- [{repo}](https://github.com/{repo})")
                    elif repo.startswith("http"):
                        content.append(f"- [{self._extract_repo_name(repo)}]({repo})")
                    else:
                        content.append(f"- {repo}")
                content.append("")

            # Papers
            if entities.get("papers"):
                content.append("### Papers")
                for paper in entities["papers"]:
                    content.append(f"- {paper}")
                content.append("")

            # People
            if entities.get("people"):
                content.append("### People")
                for person in entities["people"]:
                    content.append(f"- {person}")
                content.append("")

        # Footer
        content.append("---")
        content.append("*Processed by YouTube Intelligence Pipeline*")

        return "\n".join(content)

    def _build_digest_content(
        self,
        results: list[tuple[VideoMetadata, VideoSummary]],
        date: datetime
    ) -> str:
        """
        Build weekly digest content.

        Args:
            results: List of (video, summary) tuples
            date: Date for the digest

        Returns:
            Complete digest markdown content
        """
        content = [
            "---",
            f"date: {date.strftime('%Y-%m-%d')}",
            "type: youtube-digest",
            f"video_count: {len(results)}",
            "---\n",
            f"# YouTube Weekly Digest - {date.strftime('%B %d, %Y')}\n",
            f"**Videos Processed**: {len(results)}",
            f"**Generated**: {date.strftime('%Y-%m-%d %H:%M')}\n",
            "---\n"
        ]

        # Group videos by channel
        by_channel = {}
        for video, summary in results:
            channel = video.channel_name
            if channel not in by_channel:
                by_channel[channel] = []
            by_channel[channel].append((video, summary))

        # Write grouped content
        for channel, videos in sorted(by_channel.items()):
            content.append(f"## [[{channel}]]\n")

            for video, summary in videos:
                # Video title as link to individual note
                safe_title = self._sanitize_filename(video.title)
                content.append(f"### [{video.title}]([[{safe_title}]])")
                content.append(f"**Duration**: {self._format_duration(video.duration_seconds)} | **Published**: {video.published_at.strftime('%Y-%m-%d')}\n")

                # Summary
                content.append(summary.summary)
                content.append("")

                # Key takeaways (first 3 max)
                if summary.takeaways:
                    takeaways = summary.takeaways[:3]
                    for takeaway in takeaways:
                        content.append(f"- {takeaway}")
                    content.append("")

                # Topics
                if summary.topics:
                    tags = " ".join(f"#{self._format_tag(topic)}" for topic in summary.topics[:5])
                    content.append(tags)
                    content.append("")

                content.append("---\n")

        # Footer
        content.append("*Generated by YouTube Intelligence Pipeline*")

        return "\n".join(content)

    def _sanitize_filename(self, title: str) -> str:
        """
        Make title safe for filesystem.

        Args:
            title: Original video title

        Returns:
            Sanitized filename (without extension)
        """
        # Remove or replace problematic characters
        safe = re.sub(r'[<>:"/\\|?*]', '', title)

        # Replace multiple spaces with single space
        safe = re.sub(r'\s+', ' ', safe)

        # Trim whitespace
        safe = safe.strip()

        # Limit length to reasonable filesystem limit (200 chars)
        if len(safe) > 200:
            safe = safe[:200].rsplit(' ', 1)[0]  # Cut at last word boundary

        return safe

    def _format_duration(self, seconds: int) -> str:
        """
        Format seconds as MM:SS or HH:MM:SS.

        Args:
            seconds: Duration in seconds

        Returns:
            Formatted duration string
        """
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60

        if hours > 0:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes}:{secs:02d}"

    def _ensure_channel_folder(self, channel: str) -> Path:
        """
        Create channel folder if it doesn't exist.

        Args:
            channel: Channel name

        Returns:
            Path to the channel folder
        """
        # Sanitize channel name for folder
        safe_channel = self._sanitize_filename(channel)
        channel_path = self.knowledge_path / safe_channel
        channel_path.mkdir(parents=True, exist_ok=True)
        return channel_path

    def _format_tag(self, topic: str) -> str:
        """
        Format a topic as an Obsidian tag.

        Args:
            topic: Topic string

        Returns:
            Tag-safe string (no spaces, lowercase)
        """
        # Remove special characters, convert to lowercase
        tag = re.sub(r'[^\w\s-]', '', topic.lower())
        # Replace spaces with hyphens
        tag = re.sub(r'\s+', '-', tag)
        return tag

    def _escape_yaml_string(self, text: str) -> str:
        """
        Escape string for safe YAML usage.

        Args:
            text: String to escape

        Returns:
            YAML-safe string
        """
        # Escape quotes
        escaped = text.replace('"', '\\"')
        return escaped

    def _extract_repo_name(self, url: str) -> str:
        """
        Extract repository name from GitHub URL.

        Args:
            url: GitHub repository URL

        Returns:
            Repository name in owner/repo format
        """
        # Extract owner/repo from GitHub URL
        match = re.search(r'github\.com/([^/]+/[^/]+)', url)
        if match:
            return match.group(1).rstrip('/')
        return url
