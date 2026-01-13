"""
Pipeline orchestration API endpoints.

Provides endpoints for running the pipeline and checking status.
"""

import asyncio
from fastapi import APIRouter, HTTPException, status, Depends, BackgroundTasks
from typing import Optional

from ..schemas import (
    PipelineRunRequest,
    PipelineRunResponse,
    PipelineStatusResponse
)
from ..auth import verify_api_key
from ...tenant import TenantManager, get_current_tenant
from ...config import get_project_root
from ...pipeline import YouTubeIntelligencePipeline
from ...registry import VideoRegistry
from ...storage.chromadb import ChromaDBStorage

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}/pipeline", tags=["pipeline"])


def get_tenant_manager() -> TenantManager:
    """Dependency to get TenantManager instance."""
    import os

    # Set default DATA_ROOT if not set
    if not os.environ.get("DATA_ROOT"):
        os.environ["DATA_ROOT"] = str(get_project_root() / "data")

    return TenantManager()


async def run_pipeline_background(tenant_id: str, max_videos: Optional[int], skip_fetch: bool):
    """
    Run pipeline in background.

    This is executed as a background task to avoid blocking the API response.
    """
    try:
        # Set tenant environment
        manager = TenantManager()
        manager.set_tenant_environment(tenant_id)

        # Initialize and run pipeline
        pipeline = YouTubeIntelligencePipeline()
        result = await pipeline.run(max_videos=max_videos, skip_fetch=skip_fetch)

        # Log completion
        print(f"Pipeline completed for tenant {tenant_id}: {result.summary_dict()}")

    except Exception as e:
        print(f"Pipeline failed for tenant {tenant_id}: {str(e)}")


@router.post("/run", response_model=PipelineRunResponse)
async def run_pipeline(
    tenant_id: str,
    request: PipelineRunRequest = PipelineRunRequest(),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Trigger a pipeline run for the specified tenant.

    The pipeline runs asynchronously in the background. This endpoint returns immediately
    with a "started" status. Use the /status endpoint to check progress.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Request body:
    - max_videos: Optional limit on number of videos to process
    - skip_fetch: If true, only process pending videos without fetching new ones

    Returns:
    - 200: Pipeline started successfully
    - 401: Missing or invalid API key
    - 404: Tenant not found
    - 500: Pipeline failed to start
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Add pipeline run to background tasks
        background_tasks.add_task(
            run_pipeline_background,
            tenant_id,
            request.max_videos,
            request.skip_fetch
        )

        return PipelineRunResponse(
            status="started",
            message=f"Pipeline run initiated for tenant '{tenant_id}'"
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start pipeline: {str(e)}"
        )


@router.get("/status", response_model=PipelineStatusResponse)
async def get_pipeline_status(
    tenant_id: str,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Get current pipeline status for the specified tenant.

    Shows video counts by processing status and recent activity.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Returns:
    - 200: Pipeline status
    - 401: Missing or invalid API key
    - 404: Tenant not found
    - 500: Failed to retrieve status
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Set tenant environment to ensure correct database path
        manager.set_tenant_environment(tenant_id)

        # Get registry stats
        registry = VideoRegistry()
        stats = registry.get_stats()
        status_counts = stats.get('status_counts', {})

        # Get recent videos
        recent_videos = registry.get_all_videos(limit=5)
        recent_list = []

        for video in recent_videos:
            recent_list.append({
                "video_id": video.get("video_id"),
                "title": video.get("title"),
                "channel_name": video.get("channel_name"),
                "processing_status": video.get("processing_status"),
                "published_at": video.get("published_at")
            })

        return PipelineStatusResponse(
            tenant_id=tenant_id,
            total_videos=stats.get('total_videos', 0),
            pending=status_counts.get('pending', 0),
            processing=status_counts.get('in_progress', 0),
            completed=status_counts.get('completed', 0),
            failed=status_counts.get('failed', 0),
            recent_videos=recent_list
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get pipeline status: {str(e)}"
        )
