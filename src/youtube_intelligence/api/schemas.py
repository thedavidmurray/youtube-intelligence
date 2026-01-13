"""
Pydantic models for API request/response validation.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator


# ============================================================
# Tenant Schemas
# ============================================================

class TenantCreate(BaseModel):
    """Request schema for creating a tenant."""

    tenant_id: str = Field(
        ...,
        min_length=3,
        max_length=50,
        description="Unique tenant identifier (alphanumeric + hyphens)",
        examples=["my-company", "acme-corp"]
    )

    @field_validator('tenant_id')
    @classmethod
    def validate_tenant_id(cls, v: str) -> str:
        """Validate tenant ID format."""
        if not v[0].isalpha():
            raise ValueError("Tenant ID must start with a letter")
        if "--" in v:
            raise ValueError("Tenant ID cannot have consecutive hyphens")
        if not all(c.isalnum() or c == "-" for c in v):
            raise ValueError("Tenant ID can only contain alphanumeric characters and hyphens")
        return v


class TenantResponse(BaseModel):
    """Response schema for tenant information."""

    tenant_id: str
    status: str
    created_at: Optional[str] = None
    path: Optional[str] = None
    has_credentials: bool = False
    has_token: bool = False
    has_database: bool = False

    model_config = {
        "json_schema_extra": {
            "example": {
                "tenant_id": "my-company",
                "status": "active",
                "created_at": "2026-01-12T10:00:00",
                "path": "/data/tenants/my-company",
                "has_credentials": True,
                "has_token": True,
                "has_database": True
            }
        }
    }


class TenantListResponse(BaseModel):
    """Response schema for tenant listing."""

    tenants: List[TenantResponse]
    count: int


class TenantDelete(BaseModel):
    """Request schema for deleting a tenant."""

    force: bool = Field(
        default=False,
        description="Force delete even if tenant has data"
    )


# ============================================================
# Channel Schemas
# ============================================================

class ChannelAdd(BaseModel):
    """Request schema for adding a channel."""

    name: str = Field(..., description="Channel display name")
    url: str = Field(..., description="YouTube channel URL")
    priority: int = Field(default=5, ge=1, le=10, description="Processing priority (1-10)")
    enabled: bool = Field(default=True, description="Whether channel is active")

    @field_validator('url')
    @classmethod
    def validate_url(cls, v: str) -> str:
        """Ensure URL is a valid YouTube channel URL."""
        if not v.startswith(('https://www.youtube.com/', 'https://youtube.com/')):
            raise ValueError(f"Invalid YouTube URL: {v}")
        return v


class ChannelResponse(BaseModel):
    """Response schema for channel information."""

    name: str
    url: str
    priority: int
    enabled: bool
    categories: List[str] = []


class ChannelListResponse(BaseModel):
    """Response schema for channel listing."""

    channels: List[ChannelResponse]
    count: int


# ============================================================
# Pipeline Schemas
# ============================================================

class PipelineRunRequest(BaseModel):
    """Request schema for running the pipeline."""

    max_videos: Optional[int] = Field(
        default=None,
        ge=1,
        le=500,
        description="Maximum number of videos to process"
    )
    skip_fetch: bool = Field(
        default=False,
        description="Skip fetching, only process pending videos"
    )


class PipelineRunResponse(BaseModel):
    """Response schema for pipeline run results."""

    status: str = Field(..., description="Run status: started, completed, failed")
    message: str = Field(..., description="Status message")
    videos_fetched: Optional[int] = None
    videos_new: Optional[int] = None
    videos_processed: Optional[int] = None
    videos_failed: Optional[int] = None
    success_rate: Optional[float] = None
    processing_time_seconds: Optional[float] = None

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": "completed",
                "message": "Pipeline run completed successfully",
                "videos_fetched": 15,
                "videos_new": 3,
                "videos_processed": 3,
                "videos_failed": 0,
                "success_rate": 100.0,
                "processing_time_seconds": 45.2
            }
        }
    }


class PipelineStatusResponse(BaseModel):
    """Response schema for pipeline status."""

    tenant_id: Optional[str] = None
    total_videos: int
    pending: int
    processing: int
    completed: int
    failed: int
    recent_videos: List[Dict[str, Any]] = []

    model_config = {
        "json_schema_extra": {
            "example": {
                "tenant_id": "my-company",
                "total_videos": 150,
                "pending": 5,
                "processing": 1,
                "completed": 142,
                "failed": 2,
                "recent_videos": []
            }
        }
    }


# ============================================================
# Video Schemas
# ============================================================

class VideoResponse(BaseModel):
    """Response schema for video information."""

    video_id: str
    title: str
    channel_name: Optional[str] = None
    published_at: Optional[str] = None
    processing_status: str
    duration_seconds: Optional[int] = None
    thumbnail_url: Optional[str] = None
    sources: List[str] = []


class VideoListResponse(BaseModel):
    """Response schema for video listing."""

    videos: List[VideoResponse]
    count: int
    total: int
    offset: int
    limit: int


class SearchRequest(BaseModel):
    """Request schema for searching content."""

    query: str = Field(..., min_length=1, description="Search query")
    collection: str = Field(
        default="summaries",
        description="Collection to search: 'summaries' or 'transcripts'"
    )
    n_results: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Number of results to return"
    )

    @field_validator('collection')
    @classmethod
    def validate_collection(cls, v: str) -> str:
        """Ensure collection is valid."""
        if v not in ['summaries', 'transcripts']:
            raise ValueError("Collection must be 'summaries' or 'transcripts'")
        return v


class SearchResult(BaseModel):
    """Response schema for a single search result."""

    video_id: str
    title: str
    relevance: float
    published_at: Optional[str] = None
    snippet: str


class SearchResponse(BaseModel):
    """Response schema for search results."""

    query: str
    collection: str
    results: List[SearchResult]
    count: int


# ============================================================
# Health & Error Schemas
# ============================================================

class HealthResponse(BaseModel):
    """Response schema for health check."""

    status: str = Field(..., description="Service status: healthy, degraded, unhealthy")
    version: str
    timestamp: datetime
    components: Dict[str, str] = Field(
        default_factory=dict,
        description="Component health status"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": "healthy",
                "version": "1.0.0",
                "timestamp": "2026-01-12T10:00:00Z",
                "components": {
                    "database": "healthy",
                    "chromadb": "healthy"
                }
            }
        }
    }


class ErrorResponse(BaseModel):
    """Response schema for errors."""

    detail: str
    error_code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ============================================================
# Credential Schemas
# ============================================================

class CredentialStatus(BaseModel):
    """Response schema for credential status."""

    tenant_id: str
    has_client_secrets: bool
    has_oauth_token: bool
    client_secrets_path: Optional[str] = None
    oauth_token_path: Optional[str] = None

    model_config = {
        "json_schema_extra": {
            "example": {
                "tenant_id": "my-company",
                "has_client_secrets": True,
                "has_oauth_token": True,
                "client_secrets_path": None,
                "oauth_token_path": None
            }
        }
    }


class CredentialUploadResponse(BaseModel):
    """Response schema for credential upload."""

    status: str = Field(..., description="Upload status: success or error")
    message: str
    credential_type: str = Field(..., description="Type: client_secrets or oauth_token")
    file_path: Optional[str] = None

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": "success",
                "message": "Client secrets uploaded successfully",
                "credential_type": "client_secrets",
                "file_path": None
            }
        }
    }


class CredentialDeleteResponse(BaseModel):
    """Response schema for credential deletion."""

    status: str
    message: str
    deleted_client_secrets: bool
    deleted_oauth_token: bool

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": "success",
                "message": "Credentials deleted successfully",
                "deleted_client_secrets": True,
                "deleted_oauth_token": True
            }
        }
    }
