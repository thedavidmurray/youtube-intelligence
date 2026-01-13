"""
Tenant Management for YouTube Intelligence Pipeline.

Handles tenant lifecycle: creation, initialization, validation, and deletion.
Each tenant gets an isolated directory structure with their own:
- Configuration
- Credentials
- Database
- ChromaDB storage
- Transcript cache
- Logs
"""

import os
import shutil
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime
import json

logger = logging.getLogger(__name__)


class TenantManager:
    """
    Manages tenant lifecycle and directory structure.

    Directory structure per tenant:
        {data_root}/tenants/{tenant_id}/
        ├── config/
        │   ├── settings.yaml          # Channel subscriptions
        │   └── prompts.yaml           # Custom prompts (optional)
        ├── credentials/
        │   ├── youtube_token.json     # OAuth token
        │   └── credentials.json       # GCP client secrets
        ├── storage/
        │   ├── registry.db            # SQLite database
        │   └── chroma/                # ChromaDB directory
        ├── transcripts/               # Cached transcripts
        └── logs/                      # Pipeline logs
    """

    # Subdirectories to create for each tenant
    TENANT_SUBDIRS = [
        "config",
        "credentials",
        "storage",
        "storage/chroma",
        "transcripts",
        "logs"
    ]

    def __init__(self, data_root: Optional[Path] = None):
        """
        Initialize TenantManager.

        Args:
            data_root: Root directory for all tenant data.
                      Defaults to DATA_ROOT env var or /data
        """
        if data_root:
            self.data_root = Path(data_root)
        elif os.environ.get("DATA_ROOT"):
            self.data_root = Path(os.environ["DATA_ROOT"])
        else:
            self.data_root = Path("/data")

        self.tenants_dir = self.data_root / "tenants"

        # Ensure tenants directory exists
        self.tenants_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"TenantManager initialized with data_root={self.data_root}")

    def create_tenant(self, tenant_id: str) -> Path:
        """
        Create a new tenant with full directory structure.

        Args:
            tenant_id: Unique identifier for the tenant (alphanumeric + hyphens)

        Returns:
            Path to the tenant's root directory

        Raises:
            ValueError: If tenant_id is invalid or already exists
        """
        # Validate tenant_id
        if not self._is_valid_tenant_id(tenant_id):
            raise ValueError(
                f"Invalid tenant_id '{tenant_id}'. "
                "Must be alphanumeric with hyphens only, 3-50 chars."
            )

        tenant_path = self.tenants_dir / tenant_id

        if tenant_path.exists():
            raise ValueError(f"Tenant '{tenant_id}' already exists")

        # Create directory structure
        for subdir in self.TENANT_SUBDIRS:
            (tenant_path / subdir).mkdir(parents=True, exist_ok=True)

        # Create metadata file
        metadata = {
            "tenant_id": tenant_id,
            "created_at": datetime.utcnow().isoformat(),
            "status": "active",
            "version": "1.0"
        }

        metadata_path = tenant_path / "metadata.json"
        metadata_path.write_text(json.dumps(metadata, indent=2))

        # Create default settings.yaml
        default_settings = """# YouTube Intelligence Pipeline Configuration
# Tenant: {tenant_id}

# Channel subscriptions (RSS feeds)
channels: []
  # - name: "Channel Name"
  #   url: "https://www.youtube.com/@ChannelHandle"
  #   priority: 5
  #   enabled: true

# Liked videos processing
liked_videos:
  enabled: false  # Requires credentials to be configured

# Processing settings
processing:
  max_videos_per_run: 10
  transcript_timeout: 120
  summary_model: "claude-sonnet-4-20250514"

# Digest settings
digest:
  enabled: false
  recipient: ""  # Email address for digests
"""
        settings_path = tenant_path / "config" / "settings.yaml"
        settings_path.write_text(default_settings.format(tenant_id=tenant_id))

        logger.info(f"Created tenant '{tenant_id}' at {tenant_path}")

        return tenant_path

    def delete_tenant(self, tenant_id: str, force: bool = False) -> bool:
        """
        Delete a tenant and all their data.

        Args:
            tenant_id: Tenant to delete
            force: If True, skip confirmation checks

        Returns:
            True if deleted successfully

        Raises:
            ValueError: If tenant doesn't exist
        """
        tenant_path = self.tenants_dir / tenant_id

        if not tenant_path.exists():
            raise ValueError(f"Tenant '{tenant_id}' does not exist")

        if not force:
            # Check if tenant has data
            db_path = tenant_path / "storage" / "registry.db"
            if db_path.exists():
                logger.warning(
                    f"Tenant '{tenant_id}' has database. "
                    "Use force=True to delete anyway."
                )
                return False

        # Remove entire directory tree
        shutil.rmtree(tenant_path)
        logger.info(f"Deleted tenant '{tenant_id}'")

        return True

    def get_tenant(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        """
        Get tenant information.

        Args:
            tenant_id: Tenant identifier

        Returns:
            Tenant metadata dict, or None if not found
        """
        tenant_path = self.tenants_dir / tenant_id

        if not tenant_path.exists():
            return None

        metadata_path = tenant_path / "metadata.json"

        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text())
        else:
            metadata = {"tenant_id": tenant_id}

        # Add computed fields
        metadata["path"] = str(tenant_path)
        metadata["has_credentials"] = (tenant_path / "credentials" / "credentials.json").exists()
        metadata["has_token"] = (tenant_path / "credentials" / "youtube_token.json").exists()

        # Count videos if DB exists
        db_path = tenant_path / "storage" / "registry.db"
        if db_path.exists():
            metadata["has_database"] = True
        else:
            metadata["has_database"] = False

        return metadata

    def list_tenants(self) -> List[Dict[str, Any]]:
        """
        List all tenants.

        Returns:
            List of tenant metadata dicts
        """
        tenants = []

        if not self.tenants_dir.exists():
            return tenants

        for item in self.tenants_dir.iterdir():
            if item.is_dir() and self._is_valid_tenant_id(item.name):
                tenant_info = self.get_tenant(item.name)
                if tenant_info:
                    tenants.append(tenant_info)

        # Sort by creation date
        tenants.sort(key=lambda t: t.get("created_at", ""), reverse=True)

        return tenants

    def get_tenant_paths(self, tenant_id: str) -> Dict[str, Path]:
        """
        Get all relevant paths for a tenant.

        Args:
            tenant_id: Tenant identifier

        Returns:
            Dict with keys: root, config, credentials, storage, db, chroma, transcripts, logs

        Raises:
            ValueError: If tenant doesn't exist
        """
        tenant_path = self.tenants_dir / tenant_id

        if not tenant_path.exists():
            raise ValueError(f"Tenant '{tenant_id}' does not exist")

        return {
            "root": tenant_path,
            "config": tenant_path / "config",
            "credentials": tenant_path / "credentials",
            "storage": tenant_path / "storage",
            "db": tenant_path / "storage" / "registry.db",
            "chroma": tenant_path / "storage" / "chroma",
            "transcripts": tenant_path / "transcripts",
            "logs": tenant_path / "logs"
        }

    def tenant_exists(self, tenant_id: str) -> bool:
        """Check if a tenant exists."""
        return (self.tenants_dir / tenant_id).exists()

    def set_tenant_environment(self, tenant_id: str) -> Dict[str, str]:
        """
        Set environment variables for tenant isolation.

        This configures the environment so all pipeline components
        automatically use the tenant's isolated directories.

        Args:
            tenant_id: Tenant to configure

        Returns:
            Dict of environment variables that were set

        Raises:
            ValueError: If tenant doesn't exist
        """
        paths = self.get_tenant_paths(tenant_id)

        env_vars = {
            "TENANT_ID": tenant_id,
            "DATA_ROOT": str(self.data_root),
            "DB_PATH": str(paths["db"]),
            "CHROMA_PATH": str(paths["chroma"]),
            "CREDENTIALS_DIR": str(paths["credentials"]),
            "TRANSCRIPT_CACHE_DIR": str(paths["transcripts"]),
            "CONFIG_PATH": str(paths["config"] / "settings.yaml")
        }

        # Set all environment variables
        for key, value in env_vars.items():
            os.environ[key] = value

        logger.info(f"Environment configured for tenant '{tenant_id}'")

        return env_vars

    @staticmethod
    def _is_valid_tenant_id(tenant_id: str) -> bool:
        """
        Validate tenant ID format.

        Rules:
        - 3-50 characters
        - Alphanumeric and hyphens only
        - Must start with letter
        - No consecutive hyphens
        """
        if not tenant_id or len(tenant_id) < 3 or len(tenant_id) > 50:
            return False

        if not tenant_id[0].isalpha():
            return False

        if "--" in tenant_id:
            return False

        return all(c.isalnum() or c == "-" for c in tenant_id)


def get_current_tenant() -> Optional[str]:
    """
    Get the current tenant ID from environment.

    Returns:
        Tenant ID if set, None otherwise
    """
    return os.environ.get("TENANT_ID")


def require_tenant() -> str:
    """
    Get the current tenant ID, raising if not set.

    Returns:
        Tenant ID

    Raises:
        RuntimeError: If TENANT_ID not set
    """
    tenant_id = get_current_tenant()

    if not tenant_id:
        raise RuntimeError(
            "No tenant configured. Set TENANT_ID environment variable "
            "or use TenantManager.set_tenant_environment()"
        )

    return tenant_id
