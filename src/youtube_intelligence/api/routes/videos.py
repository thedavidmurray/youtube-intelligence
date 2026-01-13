"""
Video listing and search API endpoints.

Provides endpoints for listing videos and searching summaries/transcripts.
"""

from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Depends, Query

from ..schemas import (
    VideoResponse,
    VideoListResponse,
    SearchRequest,
    SearchResponse,
    SearchResult
)
from ..auth import verify_api_key
from ...tenant import TenantManager
from ...config import get_project_root
from ...registry import VideoRegistry
from ...storage.chromadb import ChromaDBStorage

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}", tags=["videos"])


def get_tenant_manager() -> TenantManager:
    """Dependency to get TenantManager instance."""
    import os

    # Set default DATA_ROOT if not set
    if not os.environ.get("DATA_ROOT"):
        os.environ["DATA_ROOT"] = str(get_project_root() / "data")

    return TenantManager()


@router.get("/videos", response_model=VideoListResponse)
async def list_videos(
    tenant_id: str,
    offset: int = Query(default=0, ge=0, description="Number of videos to skip"),
    limit: int = Query(default=50, ge=1, le=500, description="Number of videos to return"),
    status_filter: Optional[str] = Query(default=None, description="Filter by status: pending, completed, failed"),
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    List videos for the specified tenant.

    Supports pagination and filtering by processing status.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Query parameters:
    - offset: Number of videos to skip (default: 0)
    - limit: Number of videos to return (default: 50, max: 500)
    - status_filter: Optional filter by status (pending, completed, failed)

    Returns:
    - 200: List of videos with metadata
    - 401: Missing or invalid API key
    - 404: Tenant not found
    - 500: Failed to retrieve videos
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Set tenant environment to ensure correct database path
        manager.set_tenant_environment(tenant_id)

        # Get videos from registry
        registry = VideoRegistry()

        if status_filter == "pending":
            videos_raw = registry.get_pending_videos(limit=limit)
            # Manually handle offset for pending videos
            videos_raw = videos_raw[offset:offset + limit]
            total = len(registry.get_pending_videos())
        elif status_filter == "completed":
            videos_raw = registry.get_completed_videos(limit=limit)
            videos_raw = videos_raw[offset:offset + limit]
            stats = registry.get_stats()
            total = stats.get('status_counts', {}).get('completed', 0)
        elif status_filter == "failed":
            videos_raw = registry.get_failed_videos(limit=limit)
            videos_raw = videos_raw[offset:offset + limit]
            stats = registry.get_stats()
            total = stats.get('status_counts', {}).get('failed', 0)
        else:
            # Get all videos with pagination
            # Note: VideoRegistry doesn't have built-in offset support, so we fetch more and slice
            videos_raw = registry.get_all_videos(limit=offset + limit)
            videos_raw = videos_raw[offset:]
            stats = registry.get_stats()
            total = stats.get('total_videos', 0)

        # Convert to response format
        videos = []
        for video in videos_raw:
            videos.append(VideoResponse(
                video_id=video.get("video_id", ""),
                title=video.get("title", ""),
                channel_name=video.get("channel_name"),
                published_at=video.get("published_at"),
                processing_status=video.get("processing_status", "unknown"),
                duration_seconds=video.get("duration_seconds"),
                thumbnail_url=video.get("thumbnail_url"),
                sources=video.get("sources", "").split(",") if video.get("sources") else []
            ))

        return VideoListResponse(
            videos=videos,
            count=len(videos),
            total=total,
            offset=offset,
            limit=limit
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list videos: {str(e)}"
        )


@router.post("/search", response_model=SearchResponse)
async def search_content(
    tenant_id: str,
    search_request: SearchRequest,
    api_key: str = Depends(verify_api_key),
    manager: TenantManager = Depends(get_tenant_manager)
):
    """
    Search video summaries or transcripts for the specified tenant.

    Uses ChromaDB semantic search to find relevant content.

    Requires:
    - Valid API key in X-API-Key header
    - Existing tenant_id

    Request body:
    - query: Search query string
    - collection: 'summaries' or 'transcripts' (default: 'summaries')
    - n_results: Number of results to return (default: 10, max: 100)

    Returns:
    - 200: Search results with relevance scores
    - 401: Missing or invalid API key
    - 404: Tenant not found
    - 500: Search failed
    """
    if not manager.tenant_exists(tenant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant '{tenant_id}' not found"
        )

    try:
        # Set tenant environment to ensure correct ChromaDB path
        manager.set_tenant_environment(tenant_id)

        # Initialize ChromaDB storage
        storage = ChromaDBStorage()

        # Determine collection name
        collection_name = (
            'youtube_summaries' if search_request.collection == 'summaries'
            else 'youtube_transcripts'
        )

        # Perform search
        results_raw = storage.search(
            collection_name=collection_name,
            query_text=search_request.query,
            n_results=search_request.n_results
        )

        # Convert to response format
        results = []
        for result in results_raw:
            metadata = result.get('metadata', {})
            distance = result.get('distance', 0)
            relevance = max(0, 100 - (distance * 100))

            # Get snippet from document
            content = result.get('document', '')
            snippet = content[:300] + '...' if len(content) > 300 else content

            results.append(SearchResult(
                video_id=metadata.get('video_id', 'unknown'),
                title=metadata.get('title', 'Unknown'),
                relevance=round(relevance, 2),
                published_at=metadata.get('published_at'),
                snippet=snippet
            ))

        return SearchResponse(
            query=search_request.query,
            collection=search_request.collection,
            results=results,
            count=len(results)
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {str(e)}"
        )
