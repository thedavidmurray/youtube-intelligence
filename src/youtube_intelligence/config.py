"""
YAML Configuration Loader for YouTube Intelligence Pipeline

Provides type-safe configuration loading using Pydantic models.
Supports multi-tenant configuration via environment variables.
"""

import os
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings


def get_project_root() -> Path:
    """
    Get project root directory, preferring environment variable.

    Priority:
    1. PROJECT_ROOT environment variable
    2. DATA_ROOT parent directory (if set)
    3. Repository root (derived from this file location)
    """
    if os.environ.get("PROJECT_ROOT"):
        return Path(os.environ["PROJECT_ROOT"])
    if os.environ.get("DATA_ROOT"):
        return Path(os.environ["DATA_ROOT"]).parent
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return current.parents[2]


class ChannelConfig(BaseModel):
    """Configuration for a single YouTube channel."""

    name: str = Field(..., description="Channel display name")
    url: str = Field(..., description="YouTube channel URL")
    priority: int = Field(default=5, ge=1, le=10, description="Processing priority (1-10)")
    categories: list[str] = Field(default_factory=list, description="Content categories")
    enabled: bool = Field(default=True, description="Whether channel is active")

    @field_validator('url')
    @classmethod
    def validate_url(cls, v: str) -> str:
        """Ensure URL is a valid YouTube channel URL."""
        if not v.startswith(('https://www.youtube.com/', 'https://youtube.com/')):
            raise ValueError(f"Invalid YouTube URL: {v}")
        return v


class DigestSettings(BaseModel):
    """Configuration for digest email generation."""

    day: str = Field(default="sunday", description="Day of week for digest")
    time: str = Field(default="09:00", description="Time of day (HH:MM)")
    recipient: str = Field(
        default_factory=lambda: os.environ.get("EMAIL_RECIPIENT", ""),
        description="Email recipient"
    )

    @field_validator('day')
    @classmethod
    def validate_day(cls, v: str) -> str:
        """Ensure day is valid."""
        valid_days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
        v_lower = v.lower()
        if v_lower not in valid_days:
            raise ValueError(f"Invalid day: {v}. Must be one of {valid_days}")
        return v_lower

    @field_validator('time')
    @classmethod
    def validate_time(cls, v: str) -> str:
        """Ensure time is in HH:MM format."""
        parts = v.split(':')
        if len(parts) != 2:
            raise ValueError(f"Invalid time format: {v}. Expected HH:MM")
        try:
            hours, minutes = int(parts[0]), int(parts[1])
            if not (0 <= hours <= 23 and 0 <= minutes <= 59):
                raise ValueError(f"Invalid time values: {v}")
        except ValueError as e:
            raise ValueError(f"Invalid time format: {v}. Expected HH:MM") from e
        return v


class PipelineSettings(BaseModel):
    """Configuration for pipeline processing."""

    lookback_days: int = Field(default=14, ge=1, le=90, description="Days to look back for new videos")
    max_videos_per_run: int = Field(default=50, ge=1, le=500, description="Maximum videos to process per run")
    transcript_timeout_seconds: int = Field(default=120, ge=10, le=600, description="Timeout for transcript fetching")
    chunk_size_tokens: int = Field(default=500, ge=100, le=2000, description="Token size for text chunking")
    chunk_overlap_tokens: int = Field(default=50, ge=0, le=500, description="Overlap between chunks")

    @field_validator('chunk_overlap_tokens')
    @classmethod
    def validate_overlap(cls, v: int, info) -> int:
        """Ensure overlap is less than chunk size."""
        # Note: In Pydantic v2, we can't access other fields during validation
        # This will be validated in the Config class
        return v


class CategoryKeywords(BaseModel):
    """Keywords for automatic categorization."""

    keywords: list[str] = Field(..., description="List of keywords for category matching")


class Config(BaseSettings):
    """Main configuration container."""

    channels: list[ChannelConfig] = Field(default_factory=list, description="YouTube channels to monitor")
    settings: PipelineSettings = Field(default_factory=PipelineSettings, description="Pipeline settings")
    categories: dict[str, CategoryKeywords] = Field(default_factory=dict, description="Category keyword mapping")
    digest: DigestSettings = Field(default_factory=DigestSettings, description="Digest email settings")

    # Paths - use environment variables with fallback to defaults
    data_dir: Path = Field(
        default_factory=lambda: Path(os.environ.get("DATA_ROOT", str(get_project_root() / "data"))),
        description="Data storage directory"
    )
    vault_dir: Path = Field(
        default_factory=lambda: Path(os.environ.get("VAULT_ROOT", str(get_project_root() / "vault"))),
        description="Obsidian vault directory"
    )

    # Tenant configuration
    tenant_id: Optional[str] = Field(
        default_factory=lambda: os.environ.get("TENANT_ID"),
        description="Tenant identifier for multi-tenancy"
    )

    @property
    def db_path(self) -> Path:
        """Get the SQLite database path based on tenant configuration."""
        return self.data_dir / "youtube_intelligence.db"

    @property
    def chroma_path(self) -> Path:
        """Get the ChromaDB persistence path based on tenant configuration."""
        return self.data_dir / "youtube_chroma"

    @property
    def credentials_dir(self) -> Path:
        """Get the credentials directory path."""
        creds_env = os.environ.get("CREDENTIALS_DIR")
        if creds_env:
            return Path(creds_env)
        return get_project_root() / ".mcp" / "gmail"

    @field_validator('data_dir', 'vault_dir')
    @classmethod
    def validate_paths(cls, v: Path) -> Path:
        """Ensure paths are absolute."""
        return v.resolve()

    def model_post_init(self, __context) -> None:
        """Validate cross-field constraints after initialization."""
        # Validate chunk overlap vs chunk size
        if self.settings.chunk_overlap_tokens >= self.settings.chunk_size_tokens:
            raise ValueError(
                f"chunk_overlap_tokens ({self.settings.chunk_overlap_tokens}) "
                f"must be less than chunk_size_tokens ({self.settings.chunk_size_tokens})"
            )

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "Config":
        """
        Load configuration from YAML file.

        Args:
            config_path: Path to YAML config file. If None, uses default location.

        Returns:
            Config: Validated configuration object

        Raises:
            FileNotFoundError: If config file doesn't exist
            ValueError: If config validation fails
        """
        if config_path is None:
            # Check environment variable first, then fall back to default
            env_config = os.environ.get("CONFIG_PATH")
            if env_config:
                config_path = Path(env_config)
            else:
                config_path = get_project_root() / "config" / "youtube_channels.yaml"

        config_path = config_path.resolve()

        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")

        with open(config_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        if data is None:
            raise ValueError(f"Empty or invalid YAML file: {config_path}")

        return cls(**data)

    def get_enabled_channels(self) -> list[ChannelConfig]:
        """
        Get list of enabled channels sorted by priority (highest first).

        Returns:
            list[ChannelConfig]: Enabled channels sorted by priority
        """
        enabled = [c for c in self.channels if c.enabled]
        return sorted(enabled, key=lambda c: c.priority, reverse=True)

    def get_channels_by_category(self, category: str) -> list[ChannelConfig]:
        """
        Get enabled channels that match a specific category.

        Args:
            category: Category name to filter by

        Returns:
            list[ChannelConfig]: Enabled channels in the category, sorted by priority
        """
        matching = [
            c for c in self.get_enabled_channels()
            if category.lower() in [cat.lower() for cat in c.categories]
        ]
        return sorted(matching, key=lambda c: c.priority, reverse=True)

    def get_category_keywords(self, category: str) -> list[str]:
        """
        Get keywords for a specific category.

        Args:
            category: Category name

        Returns:
            list[str]: Keywords for the category, or empty list if not found
        """
        category_config = self.categories.get(category)
        return category_config.keywords if category_config else []

    def save(self, config_path: Optional[Path] = None) -> None:
        """
        Save configuration to YAML file.

        Args:
            config_path: Path to save config file. If None, uses default location.
        """
        if config_path is None:
            # Check environment variable first, then fall back to default
            env_config = os.environ.get("CONFIG_PATH")
            if env_config:
                config_path = Path(env_config)
            else:
                config_path = get_project_root() / "config" / "youtube_channels.yaml"

        config_path = config_path.resolve()
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Convert to dict and handle Path objects
        data = self.model_dump(mode='python')
        data['data_dir'] = str(data['data_dir'])
        data['vault_dir'] = str(data['vault_dir'])

        with open(config_path, 'w', encoding='utf-8') as f:
            yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False)
