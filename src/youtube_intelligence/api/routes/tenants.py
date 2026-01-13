"""
Tenant management API endpoints.

Provides CRUD operations for tenant lifecycle management.
"""

from typing import List
from fastapi import APIRouter, HTTPException, status, Depends
from pathlib import Path
import yaml

from ..schemas import (
    TenantCreate,
    TenantResponse,
    TenantListResponse,
    TenantDelete
)
from ..auth import verify_api_key
from ...tenant import TenantManager
from ...config import ChannelConfig, get_project_root

router = APIRouter(prefix="/api/v1/tenants", tags=["tenants"])


def get_tenant_manager() -> TenantManager:
    """Dependency to get TenantManager instance."""
    import os

    # Set default DATA_ROOT if not set
    if not os.environ.get("DATA_ROOT"):
        os.environ["DATA_ROOT"] = str(get_project_root() / "data")

    return TenantManager()


@router.post("", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    tenant_data: TenantCreate,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Create a new tenant with isolated directory structure.

    Requires:
    - Valid API key in X-API-Key header
    - Unique tenant_id (3-50 chars, alphanumeric + hyphens)

    Returns:
    - 201: Tenant created successfully
    - 400: Invalid tenant_id or tenant already exists
    - 401: Missing or invalid API key
    """
    try:
        tenant_path = manager.create_tenant(tenant_data.tenant_id)
        tenant_info = manager.get_tenant(tenant_data.tenant_id)

        if not tenant_info:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Tenant created but could not retrieve information"
            )

        return TenantResponse(**tenant_info)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("", response_model=TenantListResponse)
async def list_tenants(
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    List all tenants.

    Requires:
    - Valid API key in X-API-Key header

    Returns:
    - 200: List of tenants with metadata
    - 401: Missing or invalid API key
    """
    tenants = manager.list_tenants()
    return TenantListResponse(
        tenants=[TenantResponse(**t) for t in tenants],
        count=len(tenants)
    )


@router.get("/{tenant_id}", response_model=TenantResponse)
async def get_tenant(
    tenant_id: str,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Get detailed information about a specific tenant.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Returns:
    - 200: Tenant information
    - 401: Missing or invalid API key
    - 404: Tenant not found
    """
    tenant_info = manager.get_tenant(tenant_id)

    if not tenant_info:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    return TenantResponse(**tenant_info)


@router.delete("/{tenant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tenant(
    tenant_id: str,
    delete_data: TenantDelete = TenantDelete(),
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Delete a tenant and optionally all their data.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id
    - force=true query param to delete tenant with data

    Returns:
    - 204: Tenant deleted successfully
    - 400: Tenant has data and force not specified
    - 401: Missing or invalid API key
    - 404: Tenant not found
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        success = manager.delete_tenant(tenant_id, force=delete_data.force)

        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Tenant '{tenant_id}' has data. Use force=true to delete anyway."
            )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/{tenant_id}/channels", response_model=dict)
async def list_channels(
    tenant_id: str,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    List all channels configured for a tenant.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Returns:
    - 200: List of channels
    - 401: Missing or invalid API key
    - 404: Tenant not found
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        paths = manager.get_tenant_paths(tenant_id)
        settings_path = paths["config"] / "settings.yaml"

        if not settings_path.exists():
            return {"channels": [], "count": 0}

        with open(settings_path, 'r') as f:
            settings = yaml.safe_load(f)

        channels = settings.get('channels', [])

        return {
            "channels": channels,
            "count": len(channels)
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to load channels: {str(e)}"
        )


@router.post("/{tenant_id}/channels", status_code=status.HTTP_201_CREATED)
async def add_channel(
    tenant_id: str,
    channel_data: dict,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Add a new channel to tenant's configuration.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id
    - Channel data: name, url, priority (optional), enabled (optional)

    Returns:
    - 201: Channel added successfully
    - 401: Missing or invalid API key
    - 404: Tenant not found
    - 400: Invalid channel data
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Validate channel data
        if 'name' not in channel_data or 'url' not in channel_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Channel data must include 'name' and 'url'"
            )

        # Load existing settings
        paths = manager.get_tenant_paths(tenant_id)
        settings_path = paths["config"] / "settings.yaml"

        with open(settings_path, 'r') as f:
            settings = yaml.safe_load(f)

        # Ensure channels list exists
        if 'channels' not in settings:
            settings['channels'] = []

        # Add new channel with defaults
        new_channel = {
            'name': channel_data['name'],
            'url': channel_data['url'],
            'priority': channel_data.get('priority', 5),
            'enabled': channel_data.get('enabled', True)
        }

        settings['channels'].append(new_channel)

        # Save updated settings
        with open(settings_path, 'w') as f:
            yaml.safe_dump(settings, f, default_flow_style=False, sort_keys=False)

        return {
            "message": "Channel added successfully",
            "channel": new_channel
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add channel: {str(e)}"
        )
