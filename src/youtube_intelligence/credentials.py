"""
Secure Credential Management for YouTube Intelligence Pipeline.

Handles storage and retrieval of YouTube API credentials with security best practices:
- Credentials stored with restrictive file permissions (0o600)
- Credentials never logged or returned in API responses
- File path validation to prevent directory traversal
- Supports both client secrets and OAuth tokens
"""

import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


def should_expose_credential_paths() -> bool:
    """Return True if credential file paths should be exposed in responses."""
    value = os.environ.get("EXPOSE_CREDENTIAL_PATHS", "")
    return value.strip().lower() in {"1", "true", "yes", "on"}


class CredentialManager:
    """
    Manages secure storage and retrieval of YouTube API credentials.

    Credentials are stored in tenant-specific directories with restrictive
    permissions (0o600) to prevent unauthorized access.
    """

    CLIENT_SECRETS_FILE = "credentials.json"
    OAUTH_TOKEN_FILE = "youtube_token.json"

    def __init__(self, credentials_dir: Path):
        """
        Initialize CredentialManager.

        Args:
            credentials_dir: Path to tenant's credentials directory

        Raises:
            ValueError: If credentials_dir is invalid or doesn't exist
        """
        self.credentials_dir = Path(credentials_dir)

        # Validate directory exists
        if not self.credentials_dir.exists():
            raise ValueError(f"Credentials directory does not exist: {credentials_dir}")

        if not self.credentials_dir.is_dir():
            raise ValueError(f"Credentials path is not a directory: {credentials_dir}")

        logger.debug(f"CredentialManager initialized for {credentials_dir}")

    def save_client_secrets(self, secrets_data: Dict[str, Any]) -> Path:
        """
        Save GCP client secrets JSON file.

        The client secrets file contains OAuth 2.0 credentials from Google Cloud Platform.
        It should have structure like:
        {
            "installed": {
                "client_id": "...",
                "client_secret": "...",
                "project_id": "...",
                ...
            }
        }

        Args:
            secrets_data: Client secrets dictionary (GCP format)

        Returns:
            Path to the saved credentials file

        Raises:
            ValueError: If secrets_data is invalid
        """
        # Validate basic structure
        if not isinstance(secrets_data, dict):
            raise ValueError("Client secrets must be a JSON object")

        # Check for common GCP OAuth structure
        if "installed" not in secrets_data and "web" not in secrets_data:
            # Support both full GCP format and simplified format
            # Wrap in "installed" if needed
            secrets_data = {"installed": secrets_data}

        credentials_file = self.credentials_dir / self.CLIENT_SECRETS_FILE

        # Write file
        with open(credentials_file, 'w') as f:
            json.dump(secrets_data, f, indent=2)

        # Set restrictive permissions (owner read/write only)
        os.chmod(credentials_file, 0o600)

        logger.info(f"Saved client secrets to {credentials_file} with 0o600 permissions")

        return credentials_file

    def save_oauth_token(self, token_data: Dict[str, Any]) -> Path:
        """
        Save OAuth token JSON file.

        The OAuth token file contains the access token and refresh token
        obtained after user authorization. Structure typically:
        {
            "token": "...",
            "refresh_token": "...",
            "token_uri": "...",
            "client_id": "...",
            "client_secret": "...",
            "scopes": [...]
        }

        Args:
            token_data: OAuth token dictionary

        Returns:
            Path to the saved token file

        Raises:
            ValueError: If token_data is invalid
        """
        # Validate basic structure
        if not isinstance(token_data, dict):
            raise ValueError("OAuth token must be a JSON object")

        # Check for required fields (at minimum should have token or refresh_token)
        if "token" not in token_data and "refresh_token" not in token_data:
            raise ValueError("OAuth token must contain 'token' or 'refresh_token'")

        token_file = self.credentials_dir / self.OAUTH_TOKEN_FILE

        # Write file
        with open(token_file, 'w') as f:
            json.dump(token_data, f, indent=2)

        # Set restrictive permissions (owner read/write only)
        os.chmod(token_file, 0o600)

        logger.info(f"Saved OAuth token to {token_file} with 0o600 permissions")

        return token_file

    def get_credential_status(self) -> Dict[str, Any]:
        """
        Check which credentials are present.

        Returns credential status WITHOUT exposing actual credential contents.
        File paths are omitted unless EXPOSE_CREDENTIAL_PATHS is enabled.

        Returns:
            Dictionary with credential status:
            {
                "has_client_secrets": bool,
                "has_oauth_token": bool,
                "client_secrets_path": str or None,
                "oauth_token_path": str or None
            }
        """
        client_secrets_file = self.credentials_dir / self.CLIENT_SECRETS_FILE
        oauth_token_file = self.credentials_dir / self.OAUTH_TOKEN_FILE

        expose_paths = should_expose_credential_paths()
        status = {
            "has_client_secrets": client_secrets_file.exists(),
            "has_oauth_token": oauth_token_file.exists(),
            "client_secrets_path": (
                str(client_secrets_file) if expose_paths and client_secrets_file.exists() else None
            ),
            "oauth_token_path": (
                str(oauth_token_file) if expose_paths and oauth_token_file.exists() else None
            )
        }

        logger.debug(f"Credential status: {status}")

        return status

    def delete_credentials(self) -> Dict[str, bool]:
        """
        Delete all credential files.

        Returns:
            Dictionary indicating which files were deleted:
            {
                "deleted_client_secrets": bool,
                "deleted_oauth_token": bool
            }
        """
        client_secrets_file = self.credentials_dir / self.CLIENT_SECRETS_FILE
        oauth_token_file = self.credentials_dir / self.OAUTH_TOKEN_FILE

        deleted = {
            "deleted_client_secrets": False,
            "deleted_oauth_token": False
        }

        if client_secrets_file.exists():
            client_secrets_file.unlink()
            deleted["deleted_client_secrets"] = True
            logger.info(f"Deleted client secrets: {client_secrets_file}")

        if oauth_token_file.exists():
            oauth_token_file.unlink()
            deleted["deleted_oauth_token"] = True
            logger.info(f"Deleted OAuth token: {oauth_token_file}")

        return deleted

    def get_client_secrets_path(self) -> Optional[Path]:
        """
        Get path to client secrets file if it exists.

        Returns:
            Path to credentials.json if it exists, None otherwise
        """
        credentials_file = self.credentials_dir / self.CLIENT_SECRETS_FILE
        return credentials_file if credentials_file.exists() else None

    def get_oauth_token_path(self) -> Optional[Path]:
        """
        Get path to OAuth token file if it exists.

        Returns:
            Path to youtube_token.json if it exists, None otherwise
        """
        token_file = self.credentials_dir / self.OAUTH_TOKEN_FILE
        return token_file if token_file.exists() else None


def create_credential_manager(tenant_id: str, data_root: Optional[Path] = None) -> CredentialManager:
    """
    Create a CredentialManager for a specific tenant.

    Args:
        tenant_id: Tenant identifier
        data_root: Root directory for tenant data (defaults to DATA_ROOT env var or /data)

    Returns:
        CredentialManager instance

    Raises:
        ValueError: If tenant doesn't exist
    """
    from .tenant import TenantManager

    manager = TenantManager(data_root=data_root)

    if not manager.tenant_exists(tenant_id):
        raise ValueError(f"Tenant '{tenant_id}' does not exist")

    paths = manager.get_tenant_paths(tenant_id)

    return CredentialManager(paths["credentials"])
