# Development Guide

Guide for developers contributing to or extending YouTube Intelligence Pipeline.

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [Local Setup](#local-setup)
- [Project Structure](#project-structure)
- [Running Locally](#running-locally)
- [Testing](#testing)
- [Adding Features](#adding-features)
- [Code Style](#code-style)
- [Debugging](#debugging)

---

## Prerequisites

- **Python**: 3.11 or higher
- **Docker**: For containerized development (optional)
- **yt-dlp**: For transcript extraction
- **Anthropic API Key**: For AI summarization

### Install yt-dlp

```bash
# macOS
brew install yt-dlp

# Linux
pip install yt-dlp

# Verify
yt-dlp --version
```

---

## Local Setup

### 1. Clone and Create Environment

```bash
git clone https://github.com/YOUR_USERNAME/youtube-intelligence.git
cd youtube-intelligence

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -e ".[dev]"
```

### 2. Configure Environment

```bash
# Required
export ANTHROPIC_API_KEY=sk-ant-...

# Optional (defaults shown)
export DATA_ROOT=/tmp/yt-dev
export API_KEY=dev-key-123
export LOG_LEVEL=DEBUG
```

### 3. Verify Setup

```bash
# Run tests
pytest

# Start API
uvicorn src.youtube_intelligence.api.main:app --reload

# Check health
curl http://localhost:8000/health
```

---

## Project Structure

```
youtube-intelligence/
├── src/youtube_intelligence/    # Main package
│   ├── api/                     # REST API
│   │   ├── routes/             # Endpoint handlers
│   │   ├── main.py             # FastAPI app
│   │   ├── auth.py             # Authentication
│   │   └── schemas.py          # Pydantic models
│   ├── fetchers/               # Video discovery
│   ├── stages/                 # Processing pipeline
│   ├── storage/                # Persistence
│   ├── config.py               # Configuration
│   ├── models.py               # Domain models
│   ├── pipeline.py             # Orchestration
│   ├── registry.py             # SQLite registry
│   └── tenant.py               # Multi-tenancy
├── tests/                      # Test suite
├── docs/                       # Documentation
├── scripts/                    # Utility scripts
├── data/shared/                # Default configs
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml              # Package config
└── requirements.txt            # Dependencies
```

---

## Running Locally

### Development Server

```bash
# With auto-reload
uvicorn src.youtube_intelligence.api.main:app --reload --port 8000

# View logs
LOG_LEVEL=DEBUG uvicorn src.youtube_intelligence.api.main:app --reload
```

### Using Docker

```bash
# Build and run
docker-compose up --build

# Run in background
docker-compose up -d

# View logs
docker-compose logs -f api

# Stop
docker-compose down
```

### CLI Commands

```bash
# Pipeline status
python -m src.youtube_intelligence.cli status

# Process videos
python -m src.youtube_intelligence.cli run --max-videos 10

# Search
python -m src.youtube_intelligence.cli search "Claude Code"
```

---

## Testing

### Run All Tests

```bash
pytest
```

### Run with Coverage

```bash
pytest --cov=src/youtube_intelligence --cov-report=html
open htmlcov/index.html
```

### Run Specific Tests

```bash
# By file
pytest tests/test_tenant.py -v

# By pattern
pytest -k "test_api" -v

# Single test
pytest tests/test_tenant.py::test_create_tenant -v
```

### Test Categories

| Directory/File | What It Tests |
|----------------|---------------|
| `tests/test_tenant.py` | Tenant management |
| `tests/test_credentials.py` | Credential handling |
| `tests/test_config.py` | Configuration |
| `tests/test_prompts.py` | Prompt templates |

### Writing Tests

```python
# tests/test_example.py
import pytest
from src.youtube_intelligence.tenant import TenantManager

@pytest.fixture
def tenant_manager(tmp_path):
    """Create TenantManager with temp directory."""
    return TenantManager(data_root=tmp_path)

def test_create_tenant(tenant_manager):
    """Test tenant creation."""
    path = tenant_manager.create_tenant("test-tenant")

    assert path.exists()
    assert (path / "config").exists()
    assert (path / "storage").exists()

@pytest.mark.asyncio
async def test_async_operation():
    """Test async operations."""
    result = await some_async_function()
    assert result is not None
```

---

## Adding Features

### Adding a New API Endpoint

1. **Define schema** in `api/schemas.py`:

```python
class MyFeatureRequest(BaseModel):
    """Request schema for my feature."""
    param: str = Field(..., description="Parameter description")

class MyFeatureResponse(BaseModel):
    """Response schema for my feature."""
    result: str
```

2. **Create route** in `api/routes/`:

```python
# api/routes/my_feature.py
from fastapi import APIRouter, Depends
from ..schemas import MyFeatureRequest, MyFeatureResponse
from ..auth import verify_api_key

router = APIRouter(prefix="/api/v1/my-feature", tags=["my-feature"])

@router.post("", response_model=MyFeatureResponse)
async def my_endpoint(
    request: MyFeatureRequest,
    api_key: str = Depends(verify_api_key)
):
    """My endpoint description."""
    return MyFeatureResponse(result="done")
```

3. **Register router** in `api/main.py`:

```python
from .routes import my_feature
app.include_router(my_feature.router)
```

4. **Add tests**:

```python
# tests/test_my_feature.py
def test_my_feature():
    ...
```

### Adding a New Fetcher

1. **Extend base class**:

```python
# fetchers/my_fetcher.py
from .base import BaseFetcher
from ..models import VideoMetadata

class MyFetcher(BaseFetcher):
    """Fetch videos from my source."""

    async def fetch(self) -> list[VideoMetadata]:
        """Fetch videos."""
        videos = []
        # Implementation
        return videos
```

2. **Register in unified fetcher** (`fetchers/unified.py`):

```python
from .my_fetcher import MyFetcher

class UnifiedFetcher:
    def __init__(self):
        self.fetchers = [
            ChannelFetcher(),
            LikesFetcher(),
            MyFetcher(),  # Add here
        ]
```

### Adding a New Processing Stage

1. **Create stage module**:

```python
# stages/my_stage.py
from ..models import VideoMetadata

class MyStage:
    """Process videos with my stage."""

    async def process(self, video: VideoMetadata) -> dict:
        """Process a single video."""
        result = {}
        # Implementation
        return result
```

2. **Integrate in pipeline** (`pipeline.py`):

```python
from .stages.my_stage import MyStage

class Pipeline:
    def __init__(self):
        self.my_stage = MyStage()

    async def process_video(self, video):
        # ... existing stages
        my_result = await self.my_stage.process(video)
```

---

## Code Style

### Python Style

We use **Ruff** for linting and **Black** for formatting.

```bash
# Check style
ruff check .

# Fix auto-fixable issues
ruff check --fix .

# Format code
black .

# Type checking
mypy src/youtube_intelligence
```

### Configuration

See `pyproject.toml` for style settings:

```toml
[tool.ruff]
line-length = 100
target-version = "py311"

[tool.black]
line-length = 100
target-version = ["py311"]
```

### Docstring Style

Use Google-style docstrings:

```python
def process_video(
    video_id: str,
    options: ProcessOptions | None = None
) -> VideoSummary:
    """
    Process a single video through the pipeline.

    Args:
        video_id: YouTube video ID (11 characters)
        options: Optional processing configuration

    Returns:
        Generated summary with metadata

    Raises:
        VideoNotFoundError: If video doesn't exist
        TranscriptError: If transcript extraction fails
    """
```

---

## Debugging

### Enable Debug Logging

```bash
LOG_LEVEL=DEBUG uvicorn src.youtube_intelligence.api.main:app --reload
```

### Debug Specific Component

```python
import logging
logging.getLogger("src.youtube_intelligence.stages.transcript").setLevel(logging.DEBUG)
```

### Common Issues

#### yt-dlp Not Found

```bash
# Check installation
which yt-dlp

# Add to PATH if needed
export PATH="/opt/homebrew/bin:$PATH"
```

#### ChromaDB Errors

```bash
# Clear ChromaDB data
rm -rf /tmp/yt-dev/tenants/*/storage/chroma/

# Check disk space
df -h
```

#### API Key Issues

```bash
# Verify environment variable
echo $API_KEY

# Test with curl
curl -H "X-API-Key: $API_KEY" http://localhost:8000/api/v1/tenants
```

### Using pdb

```python
# Add breakpoint
import pdb; pdb.set_trace()

# Or in Python 3.7+
breakpoint()
```

### API Request Debugging

```bash
# Verbose curl
curl -v -X POST http://localhost:8000/api/v1/tenants \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-key-123" \
  -d '{"tenant_id":"debug-test"}'
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | None | **Required** for summarization |
| `DATA_ROOT` | `/data` | Base directory for tenant data |
| `API_KEY` | `dev-key-123` | API authentication key |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `TRANSCRIPT_TIMEOUT` | `120` | yt-dlp timeout in seconds |

---

## Useful Scripts

### Reset Development Environment

```bash
# Clear all tenant data
rm -rf /tmp/yt-dev/tenants/*

# Recreate default directories
mkdir -p /tmp/yt-dev/tenants
mkdir -p /tmp/yt-dev/shared
```

### Quick API Test

```bash
# scripts/quick_test.sh
#!/bin/bash
set -e

BASE_URL="http://localhost:8000"
API_KEY="dev-key-123"

echo "Health check..."
curl -s "$BASE_URL/health" | jq .

echo "Create tenant..."
curl -s -X POST "$BASE_URL/api/v1/tenants" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $API_KEY" \
  -d '{"tenant_id":"quick-test"}' | jq .

echo "Done!"
```

---

*Generated by dev-docs skill • YouTube Intelligence Pipeline v1.0.0*
