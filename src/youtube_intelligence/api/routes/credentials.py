"""
Credential Management API endpoints.

Provides secure upload, status checking, and deletion of YouTube API credentials.
Credentials are stored with restrictive permissions and never exposed in responses.
"""

import logging
from typing import Dict, Any
from fastapi import APIRouter, HTTPException, status, Depends, Body
from fastapi.responses import JSONResponse

from ..schemas import (
    CredentialStatus,
    CredentialUploadResponse,
    CredentialDeleteResponse
)
from ..auth import verify_api_key
from ...tenant import TenantManager
from ...config import get_project_root
from ...credentials import create_credential_manager, should_expose_credential_paths

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/tenants", tags=["credentials"])


def get_tenant_manager() -> TenantManager:
    """Dependency to get TenantManager instance."""
    import os

    # Set default DATA_ROOT if not set
    if not os.environ.get("DATA_ROOT"):
        os.environ["DATA_ROOT"] = str(get_project_root() / "data")

    return TenantManager()


@router.post(
    "/{tenant_id}/credentials",
    response_model=CredentialUploadResponse,
    status_code=status.HTTP_201_CREATED
)
async def upload_client_secrets(
    tenant_id: str,
    secrets_data: Dict[str, Any] = Body(
        ...,
        description="GCP client secrets JSON",
        example={
            "client_id": "your-client-id.apps.googleusercontent.com",
            "client_secret": "your-client-secret",
            "project_id": "your-project-id",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
            "redirect_uris": ["http://localhost"]
        }
    ),
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Upload GCP client secrets (credentials.json) for a tenant.

    The client secrets file contains OAuth 2.0 credentials from Google Cloud Platform.
    This is required before the tenant can access YouTube Data API.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id
    - Valid GCP client secrets JSON

    Security:
    - Credentials stored with 0o600 permissions (owner read/write only)
    - Credentials never logged or returned in responses
    - File paths validated to prevent directory traversal

    Returns:
    - 201: Credentials uploaded successfully
    - 400: Invalid credentials format
    - 401: Missing or invalid API key
    - 404: Tenant not found
    """
    # Check tenant exists
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Create credential manager
        cred_manager = create_credential_manager(tenant_id)

        # Save client secrets
        credentials_file = cred_manager.save_client_secrets(secrets_data)

        logger.info(f"Client secrets uploaded for tenant '{tenant_id}'")

        return CredentialUploadResponse(
            status="success",
            message="Client secrets uploaded successfully",
            credential_type="client_secrets",
            file_path=str(credentials_file) if should_expose_credential_paths() else None
        )

    except ValueError as e:
        logger.warning(f"Invalid client secrets for tenant '{tenant_id}': {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid client secrets: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Failed to upload client secrets for tenant '{tenant_id}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload client secrets"
        )


@router.post(
    "/{tenant_id}/credentials/oauth",
    response_model=CredentialUploadResponse,
    status_code=status.HTTP_201_CREATED
)
async def upload_oauth_token(
    tenant_id: str,
    token_data: Dict[str, Any] = Body(
        ...,
        description="OAuth token JSON",
        example={
            "token": "ya29.a0...",
            "refresh_token": "1//0...",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "your-client-id.apps.googleusercontent.com",
            "client_secret": "your-client-secret",
            "scopes": ["https://www.googleapis.com/auth/youtube.readonly"]
        }
    ),
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Upload OAuth token (youtube_token.json) for a tenant.

    The OAuth token is obtained after user authorization and allows
    access to YouTube Data API on behalf of the user.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id
    - Valid OAuth token JSON with token or refresh_token

    Security:
    - Token stored with 0o600 permissions (owner read/write only)
    - Token never logged or returned in responses
    - File paths validated to prevent directory traversal

    Returns:
    - 201: Token uploaded successfully
    - 400: Invalid token format
    - 401: Missing or invalid API key
    - 404: Tenant not found
    """
    # Check tenant exists
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Create credential manager
        cred_manager = create_credential_manager(tenant_id)

        # Save OAuth token
        token_file = cred_manager.save_oauth_token(token_data)

        logger.info(f"OAuth token uploaded for tenant '{tenant_id}'")

        return CredentialUploadResponse(
            status="success",
            message="OAuth token uploaded successfully",
            credential_type="oauth_token",
            file_path=str(token_file) if should_expose_credential_paths() else None
        )

    except ValueError as e:
        logger.warning(f"Invalid OAuth token for tenant '{tenant_id}': {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OAuth token: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Failed to upload OAuth token for tenant '{tenant_id}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload OAuth token"
        )


@router.get(
    "/{tenant_id}/credentials",
    response_model=CredentialStatus
)
async def get_credential_status(
    tenant_id: str,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Check credential status for a tenant.

    Returns which credentials are present WITHOUT exposing actual credential contents.
    This is safe to call and will not leak sensitive information.
    File paths are redacted unless EXPOSE_CREDENTIAL_PATHS=true.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Returns:
    - 200: Credential status (has_client_secrets, has_oauth_token, file paths)
    - 401: Missing or invalid API key
    - 404: Tenant not found
    """
    # Check tenant exists
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Create credential manager
        cred_manager = create_credential_manager(tenant_id)

        # Get status (safe - doesn't expose credential contents)
        status_info = cred_manager.get_credential_status()

        return CredentialStatus(
            tenant_id=tenant_id,
            **status_info
        )

    except Exception as e:
        logger.error(f"Failed to get credential status for tenant '{tenant_id}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get credential status"
        )


@router.delete(
    "/{tenant_id}/credentials",
    response_model=CredentialDeleteResponse
)
async def delete_credentials(
    tenant_id: str,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Delete all credentials for a tenant.

    Removes both client secrets (credentials.json) and OAuth token (youtube_token.json).
    This is irreversible - credentials must be re-uploaded to use YouTube API.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Returns:
    - 200: Credentials deleted (indicates which files were removed)
    - 401: Missing or invalid API key
    - 404: Tenant not found
    """
    # Check tenant exists
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Create credential manager
        cred_manager = create_credential_manager(tenant_id)

        # Delete credentials
        deleted = cred_manager.delete_credentials()

        logger.info(f"Credentials deleted for tenant '{tenant_id}': {deleted}")

        return CredentialDeleteResponse(
            status="success",
            message="Credentials deleted successfully",
            deleted_client_secrets=deleted["deleted_client_secrets"],
            deleted_oauth_token=deleted["deleted_oauth_token"]
        )

    except Exception as e:
        logger.error(f"Failed to delete credentials for tenant '{tenant_id}': {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete credentials"
        )
