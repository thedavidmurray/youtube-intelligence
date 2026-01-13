# YouTube Intelligence Pipeline - REST API

FastAPI REST API for the YouTube Intelligence Pipeline, providing multi-tenant video ingestion, processing, and search capabilities.

## Features

- **Multi-tenant management** - Isolated data and configuration per tenant
- **Channel subscriptions** - Configure YouTube channels to monitor
- **Pipeline orchestration** - Trigger and monitor video processing
- **Video listing** - Browse processed videos with filtering
- **Semantic search** - Search summaries and transcripts via ChromaDB

## Quick Start

### Start the Server

```bash
cd /path/to/youtube-intelligence
uvicorn src.youtube_intelligence.api.main:app --port 8000
```

Or with custom host/port:

```bash
uvicorn src.youtube_intelligence.api.main:app --host 0.0.0.0 --port 8080
```

### Access Documentation

- **Interactive docs**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI spec**: http://localhost:8000/openapi.json

## Authentication

All API endpoints (except `/health` and `/`) require authentication via the `X-API-Key` header.

### Configure API Keys

Set valid API keys via environment variable:

```bash
export YOUTUBE_API_KEYS="key1,key2,key3"
```

### Example Request

```bash
curl -H "X-API-Key: your-api-key" http://localhost:8000/api/v1/tenants
```

## API Endpoints

### Health & Info

#### GET /health
Health check endpoint (no authentication required).

```bash
curl http://localhost:8000/health
```

Response:
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2026-01-13T02:00:00Z",
  "components": {
    "filesystem": "healthy"
  }
}
```

#### GET /
Root endpoint with API information.

### Tenant Management

#### POST /api/v1/tenants
Create a new tenant.

```bash
curl -X POST http://localhost:8000/api/v1/tenants \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{"tenant_id": "my-company"}'
```

Response (201 Created):
```json
{
  "tenant_id": "my-company",
  "status": "active",
  "created_at": "2026-01-13T02:00:00",
  "path": "/data/tenants/my-company",
  "has_credentials": false,
  "has_token": false,
  "has_database": false
}
```

#### GET /api/v1/tenants
List all tenants.

```bash
curl -H "X-API-Key: your-api-key" http://localhost:8000/api/v1/tenants
```

#### GET /api/v1/tenants/{tenant_id}
Get tenant details.

```bash
curl -H "X-API-Key: your-api-key" \
  http://localhost:8000/api/v1/tenants/my-company
```

#### DELETE /api/v1/tenants/{tenant_id}
Delete a tenant.

```bash
# Delete tenant without data
curl -X DELETE -H "X-API-Key: your-api-key" \
  http://localhost:8000/api/v1/tenants/my-company

# Force delete tenant with data
curl -X DELETE -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{"force": true}' \
  http://localhost:8000/api/v1/tenants/my-company
```

### Channel Management

#### GET /api/v1/tenants/{tenant_id}/channels
List channels for a tenant.

```bash
curl -H "X-API-Key: your-api-key" \
  http://localhost:8000/api/v1/tenants/my-company/channels
```

#### POST /api/v1/tenants/{tenant_id}/channels
Add a channel to a tenant.

```bash
curl -X POST http://localhost:8000/api/v1/tenants/my-company/channels \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "IndyDevDan",
    "url": "https://www.youtube.com/@IndyDevDan",
    "priority": 8,
    "enabled": true
  }'
```

### Pipeline Operations

#### POST /api/v1/tenants/{tenant_id}/pipeline/run
Trigger a pipeline run (async).

```bash
curl -X POST http://localhost:8000/api/v1/tenants/my-company/pipeline/run \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "max_videos": 10,
    "skip_fetch": false
  }'
```

Response (200 OK):
```json
{
  "status": "started",
  "message": "Pipeline run initiated for tenant 'my-company'"
}
```

#### GET /api/v1/tenants/{tenant_id}/pipeline/status
Get pipeline status.

```bash
curl -H "X-API-Key: your-api-key" \
  http://localhost:8000/api/v1/tenants/my-company/pipeline/status
```

Response:
```json
{
  "tenant_id": "my-company",
  "total_videos": 150,
  "pending": 5,
  "processing": 1,
  "completed": 142,
  "failed": 2,
  "recent_videos": [...]
}
```

### Video Operations

#### GET /api/v1/tenants/{tenant_id}/videos
List videos for a tenant (with pagination).

```bash
# List first 50 videos
curl -H "X-API-Key: your-api-key" \
  "http://localhost:8000/api/v1/tenants/my-company/videos?limit=50&offset=0"

# Filter by status
curl -H "X-API-Key: your-api-key" \
  "http://localhost:8000/api/v1/tenants/my-company/videos?status_filter=completed"
```

Query parameters:
- `offset` (default: 0) - Number of videos to skip
- `limit` (default: 50, max: 500) - Number of videos to return
- `status_filter` (optional) - Filter by status: `pending`, `completed`, `failed`

#### POST /api/v1/tenants/{tenant_id}/search
Search video summaries or transcripts.

```bash
curl -X POST http://localhost:8000/api/v1/tenants/my-company/search \
  -H "X-API-Key: your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "machine learning optimization",
    "collection": "summaries",
    "n_results": 10
  }'
```

Response:
```json
{
  "query": "machine learning optimization",
  "collection": "summaries",
  "results": [
    {
      "video_id": "dQw4w9WgXcQ",
      "title": "ML Optimization Techniques",
      "relevance": 95.2,
      "published_at": "2026-01-10T10:00:00",
      "snippet": "This video covers advanced optimization..."
    }
  ],
  "count": 10
}
```

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `YOUTUBE_API_KEYS` | Comma-separated API keys | Required |
| `DATA_ROOT` | Root directory for tenant data | `$PROJECT_ROOT/data` |
| `EXPOSE_CREDENTIAL_PATHS` | Include credential file paths in API responses | `false` |
| `CORS_ALLOW_ORIGINS` | Comma-separated allowed origins | `http://localhost,http://localhost:8000,http://localhost:3000` |

### Data Directory Structure

When a tenant is created, the following structure is generated:

```
{DATA_ROOT}/tenants/{tenant_id}/
├── config/
│   └── settings.yaml          # Channel subscriptions
├── credentials/
│   ├── youtube_token.json     # OAuth token
│   └── credentials.json       # GCP client secrets
├── storage/
│   ├── registry.db            # SQLite database
│   └── chroma/                # ChromaDB directory
├── transcripts/               # Cached transcripts
└── logs/                      # Pipeline logs
```

## Development

### Run Tests

```bash
python3 test_youtube_api.py
python3 verify_api_completion.py
python3 demo_api_endpoints.py
```

### Code Structure

```
src/youtube_intelligence/api/
├── __init__.py           # Package metadata
├── main.py               # FastAPI application
├── auth.py               # API key authentication
├── schemas.py            # Pydantic models
└── routes/
    ├── __init__.py
    ├── tenants.py        # Tenant CRUD endpoints
    ├── pipeline.py       # Pipeline orchestration
    └── videos.py         # Video listing & search
```

## Error Handling

All endpoints return appropriate HTTP status codes:

- `200 OK` - Request succeeded
- `201 Created` - Resource created successfully
- `204 No Content` - Delete succeeded
- `400 Bad Request` - Invalid input
- `401 Unauthorized` - Missing or invalid API key
- `404 Not Found` - Resource not found
- `500 Internal Server Error` - Server error

Error response format:
```json
{
  "detail": "Error message",
  "error_code": "ERROR_CODE",
  "timestamp": "2026-01-13T02:00:00Z"
}
```

## Production Deployment

### Security Recommendations

1. **Use strong API keys**: Generate cryptographically secure keys
2. **Enable HTTPS**: Use a reverse proxy (nginx, Caddy) with TLS
3. **Configure CORS**: Update `allow_origins` in `main.py`
4. **Rate limiting**: Add rate limiting middleware
5. **Monitor logs**: Set up log aggregation and monitoring

### Example with Docker

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY . /app

RUN pip install -r requirements.txt

ENV DATA_ROOT=/data
ENV YOUTUBE_API_KEYS=your-secure-key

EXPOSE 8000

CMD ["uvicorn", "src.youtube_intelligence.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Example with systemd

```ini
[Unit]
Description=YouTube Intelligence API
After=network.target

[Service]
Type=simple
User=youtube-intel
WorkingDirectory=/opt/youtube-intelligence
Environment="DATA_ROOT=/var/lib/youtube-intel"
Environment="YOUTUBE_API_KEYS=your-secure-key"
ExecStart=/opt/youtube-intelligence/.venv/bin/uvicorn src.youtube_intelligence.api.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

## License

Part of the YouTube Intelligence Pipeline project.
