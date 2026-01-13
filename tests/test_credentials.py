"""
Tests for Credential Management System.

Tests cover:
- Secure credential storage with proper permissions
- Status checking without exposing contents
- Credential deletion
- Input validation and security
"""

import os
import json
import pytest
import tempfile
import stat
from pathlib import Path

from youtube_intelligence.credentials import CredentialManager, create_credential_manager


class TestCredentialManager:
    """Tests for CredentialManager class."""

    @pytest.fixture
    def temp_creds_dir(self):
        """Create a temporary credentials directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            creds_dir = Path(tmpdir) / "credentials"
            creds_dir.mkdir()
            yield creds_dir

    @pytest.fixture
    def cred_manager(self, temp_creds_dir):
        """Create CredentialManager instance."""
        return CredentialManager(temp_creds_dir)

    def test_init_valid_directory(self, temp_creds_dir):
        """Test initialization with valid directory."""
        manager = CredentialManager(temp_creds_dir)
        assert manager.credentials_dir == temp_creds_dir

    def test_init_nonexistent_directory(self):
        """Test initialization fails with nonexistent directory."""
        with pytest.raises(ValueError, match="does not exist"):
            CredentialManager("/nonexistent/path")

    def test_save_client_secrets_full_format(self, cred_manager, temp_creds_dir):
        """Test saving client secrets in full GCP format."""
        secrets = {
            "installed": {
                "client_id": "test-client-id",
                "client_secret": "test-secret",
                "project_id": "test-project"
            }
        }

        credentials_file = cred_manager.save_client_secrets(secrets)

        # Check file was created
        assert credentials_file.exists()
        assert credentials_file.name == "credentials.json"

        # Check permissions are restrictive (0o600)
        file_stat = os.stat(credentials_file)
        file_perms = stat.S_IMODE(file_stat.st_mode)
        assert file_perms == 0o600, f"Expected 0o600, got {oct(file_perms)}"

        # Check content
        with open(credentials_file, 'r') as f:
            saved_data = json.load(f)
        assert saved_data == secrets

    def test_save_client_secrets_simplified_format(self, cred_manager, temp_creds_dir):
        """Test saving client secrets in simplified format (auto-wraps in 'installed')."""
        secrets = {
            "client_id": "test-client-id",
            "client_secret": "test-secret",
            "project_id": "test-project"
        }

        credentials_file = cred_manager.save_client_secrets(secrets)

        # Check file was created
        assert credentials_file.exists()

        # Check it was wrapped in 'installed'
        with open(credentials_file, 'r') as f:
            saved_data = json.load(f)
        assert "installed" in saved_data
        assert saved_data["installed"] == secrets

    def test_save_client_secrets_invalid_type(self, cred_manager):
        """Test saving invalid client secrets type."""
        with pytest.raises(ValueError, match="must be a JSON object"):
            cred_manager.save_client_secrets("not a dict")

        with pytest.raises(ValueError, match="must be a JSON object"):
            cred_manager.save_client_secrets(["list", "not", "dict"])

    def test_save_oauth_token(self, cred_manager, temp_creds_dir):
        """Test saving OAuth token."""
        token = {
            "token": "ya29.test-token",
            "refresh_token": "1//test-refresh",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "test-client-id",
            "client_secret": "test-secret",
            "scopes": ["https://www.googleapis.com/auth/youtube.readonly"]
        }

        token_file = cred_manager.save_oauth_token(token)

        # Check file was created
        assert token_file.exists()
        assert token_file.name == "youtube_token.json"

        # Check permissions are restrictive (0o600)
        file_stat = os.stat(token_file)
        file_perms = stat.S_IMODE(file_stat.st_mode)
        assert file_perms == 0o600, f"Expected 0o600, got {oct(file_perms)}"

        # Check content
        with open(token_file, 'r') as f:
            saved_data = json.load(f)
        assert saved_data == token

    def test_save_oauth_token_minimal(self, cred_manager):
        """Test saving OAuth token with minimal fields."""
        token = {"refresh_token": "1//test-refresh"}

        token_file = cred_manager.save_oauth_token(token)
        assert token_file.exists()

    def test_save_oauth_token_invalid(self, cred_manager):
        """Test saving invalid OAuth token."""
        with pytest.raises(ValueError, match="must be a JSON object"):
            cred_manager.save_oauth_token("not a dict")

        with pytest.raises(ValueError, match="must contain 'token' or 'refresh_token'"):
            cred_manager.save_oauth_token({"no_token": "here"})

    def test_get_credential_status_none(self, cred_manager):
        """Test credential status when no credentials exist."""
        status = cred_manager.get_credential_status()

        assert status["has_client_secrets"] is False
        assert status["has_oauth_token"] is False
        assert status["client_secrets_path"] is None
        assert status["oauth_token_path"] is None

    def test_get_credential_status_both(self, cred_manager, temp_creds_dir, monkeypatch):
        """Test credential status when both credentials exist."""
        # Save both credentials
        cred_manager.save_client_secrets({"client_id": "test"})
        cred_manager.save_oauth_token({"token": "test"})

        status = cred_manager.get_credential_status()

        assert status["has_client_secrets"] is True
        assert status["has_oauth_token"] is True
        assert status["client_secrets_path"] is None
        assert status["oauth_token_path"] is None

        monkeypatch.setenv("EXPOSE_CREDENTIAL_PATHS", "true")
        status = cred_manager.get_credential_status()
        assert status["client_secrets_path"] is not None
        assert status["oauth_token_path"] is not None

    def test_delete_credentials_none(self, cred_manager):
        """Test deleting credentials when none exist."""
        deleted = cred_manager.delete_credentials()

        assert deleted["deleted_client_secrets"] is False
        assert deleted["deleted_oauth_token"] is False

    def test_delete_credentials_both(self, cred_manager, temp_creds_dir):
        """Test deleting credentials when both exist."""
        # Save both credentials
        cred_manager.save_client_secrets({"client_id": "test"})
        cred_manager.save_oauth_token({"token": "test"})

        # Delete
        deleted = cred_manager.delete_credentials()

        assert deleted["deleted_client_secrets"] is True
        assert deleted["deleted_oauth_token"] is True

        # Verify files are gone
        assert not (temp_creds_dir / "credentials.json").exists()
        assert not (temp_creds_dir / "youtube_token.json").exists()

    def test_get_client_secrets_path(self, cred_manager, temp_creds_dir):
        """Test getting client secrets path."""
        # None when doesn't exist
        assert cred_manager.get_client_secrets_path() is None

        # Returns path when exists
        cred_manager.save_client_secrets({"client_id": "test"})
        path = cred_manager.get_client_secrets_path()
        assert path is not None
        assert path.exists()
        assert path.name == "credentials.json"

    def test_get_oauth_token_path(self, cred_manager, temp_creds_dir):
        """Test getting OAuth token path."""
        # None when doesn't exist
        assert cred_manager.get_oauth_token_path() is None

        # Returns path when exists
        cred_manager.save_oauth_token({"token": "test"})
        path = cred_manager.get_oauth_token_path()
        assert path is not None
        assert path.exists()
        assert path.name == "youtube_token.json"


class TestCredentialSecurity:
    """Security-focused tests for credential management."""

    @pytest.fixture
    def temp_creds_dir(self):
        """Create a temporary credentials directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            creds_dir = Path(tmpdir) / "credentials"
            creds_dir.mkdir()
            yield creds_dir

    def test_file_permissions_are_secure(self, temp_creds_dir):
        """Test that saved credentials have restrictive permissions."""
        manager = CredentialManager(temp_creds_dir)

        # Save credentials
        secrets_file = manager.save_client_secrets({"client_id": "test"})
        token_file = manager.save_oauth_token({"token": "test"})

        # Check both files have 0o600 permissions
        for file_path in [secrets_file, token_file]:
            file_stat = os.stat(file_path)
            file_perms = stat.S_IMODE(file_stat.st_mode)
            assert file_perms == 0o600, (
                f"{file_path.name} has insecure permissions: {oct(file_perms)}"
            )

    def test_status_does_not_expose_credentials(self, temp_creds_dir):
        """Test that status check never exposes actual credential contents."""
        manager = CredentialManager(temp_creds_dir)

        # Save credentials with sensitive data
        sensitive_secret = "super-secret-password-12345"
        manager.save_client_secrets({"client_secret": sensitive_secret})
        manager.save_oauth_token({"token": "sensitive-token-67890"})

        # Get status
        status = manager.get_credential_status()

        # Verify status doesn't contain sensitive data
        status_str = json.dumps(status)
        assert sensitive_secret not in status_str
        assert "super-secret" not in status_str.lower()
        assert "sensitive-token" not in status_str

        # But does contain boolean flags and paths
        assert status["has_client_secrets"] is True
        assert status["has_oauth_token"] is True


def test_create_credential_manager_integration():
    """Test create_credential_manager helper with actual tenant."""
    # This is an integration test - requires TenantManager
    # Skip if in unit test mode
    pytest.skip("Integration test - requires full tenant setup")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
