"""
YouTube Intelligence Pipeline - Digest Generator.

Generates comprehensive HTML email digests from processed video data.
Handles categorization, templating, and email delivery.
"""

import os
import sys
import importlib
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Callable
from collections import defaultdict

# Add email API path using environment-based root
_project_root = (
    Path(os.environ["PROJECT_ROOT"])
    if os.environ.get("PROJECT_ROOT")
    else Path(__file__).resolve().parents[3]
)
_email_path = _project_root / "src" / "tools" / "email"

# Import models from the pipeline
from ..models import (
    VideoMetadata,
    VideoSummary,
    DigestEntry,
    CrossVideoInsight
)

logger = logging.getLogger(__name__)


def _load_email_sender() -> Optional[Callable[..., str]]:
    """Resolve the email sender callable, if configured."""
    backend = os.environ.get("EMAIL_BACKEND", "").strip()
    if backend:
        module_path, _, func_name = backend.partition(":")
        func_name = func_name or "send_email"
        module = importlib.import_module(module_path)
        return getattr(module, func_name)

    if _email_path.exists() and str(_email_path) not in sys.path:
        sys.path.append(str(_email_path))

    try:
        from consolidated_email_api import send_email_to_david
        return send_email_to_david
    except Exception as exc:
        logger.debug("Email backend not available: %s", exc)
        return None


class DigestGenerator:
    """
    Generates HTML email digests from processed YouTube videos.

    Features:
    - Automatic categorization based on topics and content
    - Source badge generation (LIKED, SUBSCRIBED, BOTH)
    - Professional HTML email template
    - Cross-video insights (optional)
    - Statistics calculation and formatting
    """

    # Category mapping based on common topics/keywords
    CATEGORY_KEYWORDS = {
        "AI/ML": [
            "ai", "ml", "machine learning", "deep learning", "neural", "llm",
            "gpt", "transformer", "diffusion", "reinforcement learning", "rag",
            "embeddings", "fine-tuning", "prompt engineering", "langchain"
        ],
        "Programming": [
            "programming", "coding", "software", "python", "javascript", "rust",
            "golang", "typescript", "backend", "frontend", "api", "debug",
            "refactor", "code review", "testing", "ci/cd"
        ],
        "DevOps/Infrastructure": [
            "devops", "kubernetes", "docker", "aws", "cloud", "terraform",
            "deployment", "infrastructure", "monitoring", "observability",
            "sre", "reliability", "scaling", "microservices"
        ],
        "Web Development": [
            "react", "vue", "angular", "nextjs", "html", "css", "tailwind",
            "web design", "ui/ux", "responsive", "sass", "webpack", "vite"
        ],
        "Data Engineering": [
            "data engineering", "etl", "pipeline", "kafka", "spark", "airflow",
            "postgres", "mongodb", "database", "sql", "nosql", "dataflow"
        ],
        "Mathematics": [
            "math", "mathematics", "calculus", "algebra", "statistics",
            "probability", "linear algebra", "optimization", "theorem"
        ],
        "Physics": [
            "physics", "quantum", "mechanics", "relativity", "thermodynamics",
            "electromagnetism", "particle", "cosmology", "astronomy"
        ],
        "Productivity": [
            "productivity", "workflow", "automation", "efficiency", "tools",
            "organization", "time management", "focus", "habits"
        ],
        "Career/Business": [
            "career", "business", "startup", "entrepreneurship", "management",
            "leadership", "interview", "job", "salary", "negotiation"
        ],
    }

    # Default category for videos that don't match any category
    DEFAULT_CATEGORY = "General"

    def __init__(self):
        """Initialize the digest generator."""
        self.template_path = Path(__file__).parent / "templates" / "weekly_digest.html"
        if not self.template_path.exists():
            raise FileNotFoundError(f"Template not found: {self.template_path}")

        self.template = self.template_path.read_text()
        logger.info("DigestGenerator initialized with template: %s", self.template_path)

    def generate(
        self,
        entries: list[DigestEntry],
        insights: Optional[list[CrossVideoInsight]] = None
    ) -> str:
        """
        Generate HTML email content from digest entries.

        Args:
            entries: List of digest entries to include
            insights: Optional cross-video insights

        Returns:
            Complete HTML email content
        """
        if not entries:
            logger.warning("No entries provided for digest generation")
            return self._generate_empty_digest()

        logger.info("Generating digest for %d entries", len(entries))

        # Calculate statistics
        stats = self._calculate_stats(entries)

        # Group entries by category
        categories = self._group_by_category(entries)

        # Render categories content
        categories_html = self._render_categories(categories)

        # Render insights section if available
        insights_html = self._render_insights(insights) if insights else ""

        # Render final template
        html = self._render_template(stats, categories_html, insights_html)

        logger.info("Digest generated successfully (%d chars)", len(html))
        return html

    def send(
        self,
        entries: list[DigestEntry],
        insights: Optional[list[CrossVideoInsight]] = None,
        subject: Optional[str] = None
    ) -> str:
        """
        Generate and send email digest.

        Args:
            entries: List of digest entries to include
            insights: Optional cross-video insights
            subject: Custom email subject (defaults to auto-generated)

        Returns:
            Message ID from sent email

        Raises:
            Exception: If email sending fails
        """
        # Generate HTML content
        html = self.generate(entries, insights)

        # Generate subject if not provided
        if subject is None:
            video_count = len(entries)
            channels = {e.video.channel_name for e in entries}
            channel_count = len(channels)

            date_end = datetime.now().strftime("%b %d")
            date_start = (datetime.now() - timedelta(days=7)).strftime("%b %d")

            subject = (
                f"🎬 YouTube Digest: {video_count} videos from "
                f"{channel_count} channels ({date_start} - {date_end})"
            )

        logger.info("Sending digest email: %s", subject)

        # Send email using configured backend
        try:
            sender = _load_email_sender()
            if sender is None:
                raise RuntimeError(
                    "Email backend not configured. Set EMAIL_BACKEND or install a supported backend."
                )
            message_id = sender(subject, html, use_html=True)
            logger.info("Digest email sent successfully: %s", message_id)
            return message_id
        except Exception as e:
            logger.error("Failed to send digest email: %s", e)
            raise

    def _calculate_stats(self, entries: list[DigestEntry]) -> dict:
        """Calculate statistics for the digest."""
        total_duration = sum(e.video.duration_seconds for e in entries)
        total_hours = total_duration / 3600

        channels = {e.video.channel_name for e in entries}

        # Calculate date range (last 7 days by default)
        date_end = datetime.now().strftime("%B %d, %Y")
        date_start = (datetime.now() - timedelta(days=7)).strftime("%B %d")

        return {
            "videos": len(entries),
            "channels": len(channels),
            "total_duration_hours": f"{total_hours:.1f}",
            "date_range": f"{date_start} - {date_end}",
        }

    def _group_by_category(self, entries: list[DigestEntry]) -> dict[str, list[DigestEntry]]:
        """Group entries by their category."""
        categories = defaultdict(list)

        for entry in entries:
            # Category should already be set in DigestEntry
            # But we can recalculate if needed
            if not entry.category or entry.category == "Unknown":
                entry.category = self._categorize(entry)

            categories[entry.category].append(entry)

        # Sort categories by priority (most videos first)
        sorted_categories = dict(
            sorted(categories.items(), key=lambda x: len(x[1]), reverse=True)
        )

        return sorted_categories

    def _categorize(self, entry: DigestEntry) -> str:
        """
        Determine video category from topics and content.

        Uses keyword matching against predefined categories.
        Falls back to DEFAULT_CATEGORY if no match found.
        """
        # Combine all text sources for matching
        text_to_match = " ".join([
            entry.video.title.lower(),
            entry.video.description.lower() if entry.video.description else "",
            " ".join(entry.summary.topics).lower(),
            entry.summary.summary.lower()
        ])

        # Score each category
        category_scores = {}
        for category, keywords in self.CATEGORY_KEYWORDS.items():
            score = sum(1 for keyword in keywords if keyword in text_to_match)
            if score > 0:
                category_scores[category] = score

        if not category_scores:
            return self.DEFAULT_CATEGORY

        # Return category with highest score
        best_category = max(category_scores.items(), key=lambda x: x[1])[0]
        logger.debug("Categorized '%s' as '%s'", entry.video.title, best_category)
        return best_category

    def _get_source_badges(self, sources: list[str]) -> list[str]:
        """
        Convert sources to display badges.

        Args:
            sources: List of source identifiers (e.g., ["liked", "channel"])

        Returns:
            List of badge names (e.g., ["BOTH"] or ["LIKED"])
        """
        has_liked = "liked" in sources
        has_channel = "channel" in sources or "rss" in sources

        if has_liked and has_channel:
            return ["BOTH"]
        elif has_liked:
            return ["LIKED"]
        elif has_channel:
            return ["SUBSCRIBED"]

        return []

    def _render_categories(self, categories: dict[str, list[DigestEntry]]) -> str:
        """Render all category sections."""
        if not categories:
            return '<div class="empty-category">No videos to display</div>'

        sections = []

        # Category icons mapping
        icons = {
            "AI/ML": "🤖",
            "Programming": "💻",
            "DevOps/Infrastructure": "🔧",
            "Web Development": "🌐",
            "Data Engineering": "📊",
            "Mathematics": "📐",
            "Physics": "🔬",
            "Productivity": "⚡",
            "Career/Business": "💼",
            "General": "📺",
        }

        for category, entries in categories.items():
            icon = icons.get(category, "📺")

            category_html = f"""
            <div class="category">
                <div class="category-header">
                    <span class="category-icon">{icon}</span>
                    <h2 class="category-title">{category}</h2>
                    <span class="category-count">{len(entries)} videos</span>
                </div>
            """

            for entry in entries:
                category_html += self._render_video(entry)

            category_html += "</div>"
            sections.append(category_html)

        return "\n".join(sections)

    def _render_video(self, entry: DigestEntry) -> str:
        """Render a single video entry."""
        video = entry.video
        summary = entry.summary

        # Generate badges HTML
        badges_html = ""
        for badge in entry.source_badges:
            badge_class = f"badge-{badge.lower()}"
            badges_html += f'<span class="badge {badge_class}">{badge}</span>'

        # Generate entities HTML
        entities_html = ""
        if summary.has_entities:
            entities_parts = []
            for entity_type, items in summary.entities.items():
                if items:
                    items_html = "".join(
                        f'<span class="entity-item">{item}</span>'
                        for item in items[:5]  # Limit to 5 items per type
                    )
                    entities_parts.append(
                        f'<div class="entity-group">'
                        f'<span class="entity-label">{entity_type}:</span>'
                        f'{items_html}'
                        f'</div>'
                    )

            if entities_parts:
                entities_html = (
                    '<div class="entities">'
                    + "".join(entities_parts)
                    + '</div>'
                )

        # Generate takeaways HTML
        takeaways_html = ""
        if summary.takeaways:
            takeaways_items = "\n".join(
                f'<div class="takeaway">• {takeaway}</div>'
                for takeaway in summary.takeaways[:5]  # Limit to 5 takeaways
            )
            takeaways_html = f"""
            <div class="takeaways">
                <div class="takeaways-title">Key Takeaways</div>
                {takeaways_items}
            </div>
            """

        return f"""
        <div class="video">
            <div class="video-header">
                <div style="flex: 1;">
                    <div class="video-title">
                        <a href="{video.url}" target="_blank">{self._escape_html(video.title)}</a>
                    </div>
                    <div class="video-meta">
                        <span class="video-channel">{self._escape_html(video.channel_name)}</span>
                        <span class="video-duration">{video.duration_formatted}</span>
                        <div class="badges">{badges_html}</div>
                    </div>
                </div>
            </div>
            <div class="video-summary">{self._escape_html(summary.summary)}</div>
            {takeaways_html}
            {entities_html}
        </div>
        """

    def _render_insights(self, insights: list[CrossVideoInsight]) -> str:
        """Render cross-video insights section."""
        if not insights:
            return ""

        insights_items = []
        for insight in insights[:5]:  # Limit to 5 insights
            video_count = len(insight.video_ids)
            insights_items.append(f"""
            <div class="insight-item">
                <div class="insight-theme">{self._escape_html(insight.theme)}</div>
                <div class="insight-description">{self._escape_html(insight.description)}</div>
                <div class="insight-videos">
                    {video_count} video{"s" if video_count > 1 else ""} •
                    {insight.insight_type.replace("_", " ").title()}
                </div>
            </div>
            """)

        return f"""
        <div class="insights">
            <div class="insights-title">
                <span>💡</span>
                <span>Cross-Video Insights</span>
            </div>
            {"".join(insights_items)}
        </div>
        """

    def _render_template(
        self,
        stats: dict,
        categories_html: str,
        insights_html: str
    ) -> str:
        """Render the final HTML template with data."""
        html = self.template

        # Replace statistics
        html = html.replace("{videos_count}", str(stats["videos"]))
        html = html.replace("{channels_count}", str(stats["channels"]))
        html = html.replace("{total_duration}", stats["total_duration_hours"])
        html = html.replace("{date_range}", stats["date_range"])

        # Replace content sections
        html = html.replace("{categories_content}", categories_html)
        html = html.replace("{insights_section}", insights_html)

        return html

    def _generate_empty_digest(self) -> str:
        """Generate a digest for when there are no entries."""
        return self._render_template(
            stats={
                "videos": 0,
                "channels": 0,
                "total_duration_hours": "0.0",
                "date_range": datetime.now().strftime("%B %d, %Y"),
            },
            categories_html='<div class="empty-category">No new videos this period</div>',
            insights_html=""
        )

    @staticmethod
    def _escape_html(text: str) -> str:
        """Escape HTML special characters to prevent injection."""
        if not text:
            return ""

        replacements = {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
        }

        for old, new in replacements.items():
            text = text.replace(old, new)

        return text


def create_digest_entry(
    video: VideoMetadata,
    summary: VideoSummary
) -> DigestEntry:
    """
    Helper function to create a DigestEntry from video and summary.

    This handles categorization and badge generation automatically.
    """
    generator = DigestGenerator()

    # Create temporary entry for categorization
    temp_entry = DigestEntry(
        video=video,
        summary=summary,
        category="Unknown",
        source_badges=[]
    )

    # Categorize and generate badges
    category = generator._categorize(temp_entry)
    badges = generator._get_source_badges(video.sources)

    # Return complete entry
    return DigestEntry(
        video=video,
        summary=summary,
        category=category,
        source_badges=badges
    )
