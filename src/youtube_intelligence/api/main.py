"""
FastAPI application for YouTube Intelligence Pipeline.

Provides REST API for tenant management, pipeline orchestration,
video listing, and content search.
"""

from datetime import datetime
import os
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import logging

from . import __version__
from .schemas import HealthResponse, ErrorResponse
from .routes import tenants, pipeline, videos, credentials, prompts

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="YouTube Intelligence API",
    description="""
    REST API for the YouTube Intelligence Pipeline.

    Features:
    - Multi-tenant management with isolated data
    - Channel subscription configuration
    - Pipeline orchestration (fetch, process, digest)
    - Video listing and search
    - ChromaDB semantic search

    Authentication:
    - All endpoints require X-API-Key header
    - Set YOUTUBE_API_KEYS environment variable with comma-separated keys
    """,
    version=__version__,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# Configure CORS
cors_origins_env = os.environ.get("CORS_ALLOW_ORIGINS", "")
if cors_origins_env:
    allow_origins = [origin.strip() for origin in cors_origins_env.split(",") if origin.strip()]
else:
    allow_origins = [
        "http://localhost",
        "http://localhost:8000",
        "http://localhost:3000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle all uncaught exceptions."""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            detail="An internal server error occurred",
            error_code="INTERNAL_ERROR"
        ).model_dump()
    )


# Include routers
app.include_router(tenants.router)
app.include_router(pipeline.router)
app.include_router(videos.router)
app.include_router(credentials.router)
app.include_router(prompts.router)


# Health check endpoint
@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check():
    """
    Health check endpoint.

    Returns service status and version information.
    No authentication required.

    Returns:
    - 200: Service is healthy
    """
    components = {}

    # Check database connectivity
    try:
        from ..tenant import TenantManager
        manager = TenantManager()
        # Simple check - can we access the tenants directory?
        if manager.tenants_dir.exists():
            components["filesystem"] = "healthy"
        else:
            components["filesystem"] = "degraded"
    except Exception as e:
        logger.error(f"Filesystem check failed: {e}")
        components["filesystem"] = "unhealthy"

    # Determine overall status
    if all(v == "healthy" for v in components.values()):
        overall_status = "healthy"
    elif any(v == "unhealthy" for v in components.values()):
        overall_status = "unhealthy"
    else:
        overall_status = "degraded"

    return HealthResponse(
        status=overall_status,
        version=__version__,
        timestamp=datetime.utcnow(),
        components=components
    )


# Root endpoint
@app.get("/", tags=["root"])
async def root():
    """
    Root endpoint with API information.

    Returns:
    - 200: API information and links
    """
    return {
        "service": "YouTube Intelligence API",
        "version": __version__,
        "documentation": "/docs",
        "health": "/health",
        "status": "operational"
    }


# Startup event
@app.on_event("startup")
async def startup_event():
    """Execute on application startup."""
    logger.info(f"YouTube Intelligence API v{__version__} starting...")
    logger.info("API documentation available at /docs")


# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
    """Execute on application shutdown."""
    logger.info("YouTube Intelligence API shutting down...")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
