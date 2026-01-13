"""
Prompt customization API endpoints.

Provides endpoints to get and update per-tenant prompt templates.
"""

import logging
from typing import Dict

import yaml
from fastapi import APIRouter, HTTPException, status, Depends, Body

from ..auth import verify_api_key
from ...tenant import TenantManager
from ...config import get_project_root
from ...prompts import PromptTemplate, clear_cache

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}/prompts", tags=["prompts"])


def get_tenant_manager() -> TenantManager:
    """Dependency to get TenantManager instance."""
    import os

    if not os.environ.get("DATA_ROOT"):
        os.environ["DATA_ROOT"] = str(get_project_root() / "data")

    return TenantManager()


@router.get("", response_model=Dict[str, str])
async def get_prompts(
    tenant_id: str,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Get merged prompt templates for a tenant.

    Returns defaults with tenant overrides applied.
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    template = PromptTemplate(tenant_id=tenant_id)
    return template.prompts


@router.put("", status_code=status.HTTP_200_OK)
async def update_prompts(
    tenant_id: str,
    prompts: Dict[str, str] = Body(
        ...,
        example={
            "summary_prompt": "Summarize in 5 bullets.",
            "fact_extraction_prompt": "Extract tools and repositories only."
        }
    ),
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Update tenant prompt overrides.

    Writes prompts to {tenant}/config/prompts.yaml and clears the cache.
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    if not isinstance(prompts, dict) or not all(isinstance(v, str) for v in prompts.values()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Prompts must be a JSON object with string values"
        )

    paths = manager.get_tenant_paths(tenant_id)
    prompts_path = paths["config"] / "prompts.yaml"
    prompts_path.write_text(yaml.safe_dump(prompts, sort_keys=False))

    clear_cache()
    logger.info("Updated prompts for tenant '%s'", tenant_id)

    return {"status": "success", "updated": sorted(prompts.keys())}
