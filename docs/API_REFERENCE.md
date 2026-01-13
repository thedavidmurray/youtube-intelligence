# API Reference

Complete REST API documentation for YouTube Intelligence Pipeline.

**Base URL**: `http://localhost:8000`
**Authentication**: API Key via `X-API-Key` header

---

## Table of Contents

- [Authentication](#authentication)
- [Tenants](#tenants)
- [Channels](#channels)
- [Credentials](#credentials)
- [Pipeline](#pipeline)
- [Videos](#videos)
- [Prompts](#prompts)
- [Error Handling](#error-handling)

---

## Authentication

All endpoints (except `/health`) require an API key.

```bash
curl -H "X-API-Key: your-api-key" http://localhost:8000/api/v1/tenants
```

| Header | Required | Description |
|--------|----------|-------------|
| `X-API-Key` | Yes | API authentication key |

**Environment Variable**: Set `API_KEY` to configure the expected key (default: `dev-key-123`)

---

## Health Check

### GET /health

Check API server health.

**Authentication**: None required

**Response**: `200 OK`
```json
{
  "status": "healthy",
  "version": "1.0.0"
}
```

---

## Tenants

### POST /api/v1/tenants

Create a new tenant with isolated directory structure.

**Request Body**:
```json
{
  "tenant_id": "my-company"
}
```

| Field | Type | Required | Constraints | Description |
|-------|------|----------|-------------|-------------|
| `tenant_id` | string | Yes | 3-50 chars, alphanumeric + hyphens, starts with letter | Unique tenant identifier |

**Response**: `201 Created`
```json
{
  "tenant_id": "my-company",
  "status": "active",
  "created_at": "2026-01-12T10:00:00",
  "path": "/data/tenants/my-company",
  "has_credentials": false,
  "has_token": false,
  "has_database": false
}
```

**Errors**:
| Code | Description |
|------|-------------|
| 400 | Invalid tenant_id or tenant already exists |
| 401 | Missing or invalid API key |

---

### GET /api/v1/tenants

List all tenants.

**Response**: `200 OK`
```json
{
  "tenants": [
    {
      "tenant_id": "my-company",
      "status": "active",
      "created_at": "2026-01-12T10:00:00",
      "has_credentials": true,
      "has_token": true,
      "has_database": true
    }
  ],
  "count": 1
}
```

---

### GET /api/v1/tenants/{tenant_id}

Get information about a specific tenant.

**Path Parameters**:
| Parameter | Type | Description |
|-----------|------|-------------|
| `tenant_id` | string | Tenant identifier |

**Response**: `200 OK`
```json
{
  "tenant_id": "my-company",
  "status": "active",
  "created_at": "2026-01-12T10:00:00",
  "path": "/data/tenants/my-company",
  "has_credentials": true,
  "has_token": true,
  "has_database": true
}
```

**Errors**:
| Code | Description |
|------|-------------|
| 404 | Tenant not found |

---

### DELETE /api/v1/tenants/{tenant_id}

Delete a tenant and all associated data.

**Path Parameters**:
| Parameter | Type | Description |
|-----------|------|-------------|
| `tenant_id` | string | Tenant identifier |

**Query Parameters**:
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `force` | boolean | false | Force delete even if tenant has data |

**Response**: `200 OK`
```json
{
  "message": "Tenant 'my-company' deleted successfully"
}
```

---

## Channels

### POST /api/v1/tenants/{tenant_id}/channels

Subscribe to a YouTube channel.

**Request Body**:
```json
{
  "name": "IndyDevDan",
  "url": "https://www.youtube.com/@indydevdan",
  "priority": 10,
  "enabled": true
}
```

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `name` | string | Yes | - | Channel display name |
| `url` | string | Yes | - | YouTube channel URL |
| `priority` | integer | No | 5 | Processing priority (1-10) |
| `enabled` | boolean | No | true | Whether channel is active |

**Response**: `201 Created`
```json
{
  "name": "IndyDevDan",
  "url": "https://www.youtube.com/@indydevdan",
  "priority": 10,
  "enabled": true,
  "categories": []
}
```

---

### GET /api/v1/tenants/{tenant_id}/channels

List subscribed channels for a tenant.

**Response**: `200 OK`
```json
{
  "channels": [
    {
      "name": "IndyDevDan",
      "url": "https://www.youtube.com/@indydevdan",
      "priority": 10,
      "enabled": true,
      "categories": ["ai", "coding"]
    }
  ],
  "count": 1
}
```

---

### DELETE /api/v1/tenants/{tenant_id}/channels/{channel_name}

Remove a channel subscription.

**Response**: `200 OK`
```json
{
  "message": "Channel 'IndyDevDan' removed successfully"
}
```

---

## Credentials

### POST /api/v1/tenants/{tenant_id}/credentials

Upload GCP client secrets for YouTube API access.

**Request Body**:
```json
{
  "client_id": "your-client-id.apps.googleusercontent.com",
  "client_secret": "your-client-secret",
  "project_id": "your-project-id"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `client_id` | string | Yes | GCP OAuth client ID |
| `client_secret` | string | Yes | GCP OAuth client secret |
| `project_id` | string | Yes | GCP project ID |

**Response**: `200 OK`
```json
{
  "status": "success",
  "message": "Client secrets saved successfully",
  "has_client_secrets": true,
  "has_oauth_token": false
}
```

**Security**: Credentials are stored with `0600` permissions and never returned in responses.

---

### POST /api/v1/tenants/{tenant_id}/credentials/oauth

Upload OAuth token for YouTube API access.

**Request Body**:
```json
{
  "token": "ya29.access-token",
  "refresh_token": "1//refresh-token",
  "token_uri": "https://oauth2.googleapis.com/token",
  "client_id": "your-client-id",
  "client_secret": "your-client-secret",
  "scopes": ["https://www.googleapis.com/auth/youtube.readonly"]
}
```

**Response**: `200 OK`
```json
{
  "status": "success",
  "message": "OAuth token saved successfully",
  "has_client_secrets": true,
  "has_oauth_token": true
}
```

---

### GET /api/v1/tenants/{tenant_id}/credentials

Check credential status (does NOT return actual credentials).

**Response**: `200 OK`
```json
{
  "has_client_secrets": true,
  "has_oauth_token": true,
  "client_secrets_path": "/data/tenants/my-company/credentials/credentials.json",
  "oauth_token_path": "/data/tenants/my-company/credentials/youtube_token.json"
}
```

---

### DELETE /api/v1/tenants/{tenant_id}/credentials

Remove all credentials for a tenant.

**Response**: `200 OK`
```json
{
  "status": "success",
  "message": "All credentials deleted",
  "files_deleted": 2
}
```

---

## Pipeline

### POST /api/v1/tenants/{tenant_id}/pipeline/run

Trigger a pipeline run for the tenant.

**Request Body** (optional):
```json
{
  "max_videos": 50,
  "skip_fetch": false
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `max_videos` | integer | null | Maximum videos to process (1-500) |
| `skip_fetch` | boolean | false | Skip fetching, only process pending |

**Response**: `200 OK`
```json
{
  "status": "started",
  "message": "Pipeline run started in background",
  "task_id": "abc123"
}
```

---

### GET /api/v1/tenants/{tenant_id}/pipeline/status

Get current pipeline status.

**Response**: `200 OK`
```json
{
  "status": "idle",
  "last_run": "2026-01-12T15:30:00",
  "videos_processed": 150,
  "videos_pending": 5,
  "last_error": null
}
```

---

## Videos

### GET /api/v1/tenants/{tenant_id}/videos

List processed videos.

**Query Parameters**:
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | 50 | Max results (1-500) |
| `offset` | integer | 0 | Pagination offset |
| `channel` | string | null | Filter by channel name |
| `status` | string | null | Filter by status (pending, processed, failed) |

**Response**: `200 OK`
```json
{
  "videos": [
    {
      "video_id": "dQw4w9WgXcQ",
      "title": "Video Title",
      "channel": "Channel Name",
      "published_at": "2026-01-10T12:00:00",
      "duration_seconds": 360,
      "status": "processed",
      "summary": "Brief summary of the video content..."
    }
  ],
  "count": 1,
  "total": 150
}
```

---

### GET /api/v1/tenants/{tenant_id}/search

Semantic search across video summaries.

**Query Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `query` | string | Yes | Search query |
| `limit` | integer | No | Max results (default: 10) |
| `channel` | string | No | Filter by channel |

**Response**: `200 OK`
```json
{
  "query": "Claude Code hooks",
  "results": [
    {
      "video_id": "abc123",
      "title": "Building Custom Hooks",
      "channel": "IndyDevDan",
      "summary": "This video covers how to build custom hooks...",
      "relevance_score": 0.92,
      "published_at": "2026-01-08T10:00:00"
    }
  ],
  "count": 5
}
```

---

## Prompts

### GET /api/v1/tenants/{tenant_id}/prompts

Get current prompt templates.

**Response**: `200 OK`
```json
{
  "summary_prompt": "You are an expert at summarizing YouTube videos...",
  "fact_extraction_prompt": "Extract the following from this transcript...",
  "source": "default"
}
```

---

### PUT /api/v1/tenants/{tenant_id}/prompts

Update custom prompt templates.

**Request Body**:
```json
{
  "summary_prompt": "Summarize this video in 5 bullet points for developers.",
  "fact_extraction_prompt": "Extract only: tools mentioned, GitHub repos."
}
```

**Response**: `200 OK`
```json
{
  "status": "success",
  "message": "Prompts updated successfully",
  "prompts_file": "/data/tenants/my-company/config/prompts.yaml"
}
```

---

## Error Handling

All errors follow a consistent format:

```json
{
  "detail": "Error message describing what went wrong"
}
```

### HTTP Status Codes

| Code | Meaning |
|------|---------|
| 200 | Success |
| 201 | Created |
| 400 | Bad Request - Invalid input |
| 401 | Unauthorized - Missing or invalid API key |
| 404 | Not Found - Resource doesn't exist |
| 422 | Validation Error - Request body validation failed |
| 500 | Internal Server Error |

### Validation Errors

For `422` responses, additional detail is provided:

```json
{
  "detail": [
    {
      "loc": ["body", "tenant_id"],
      "msg": "Tenant ID must start with a letter",
      "type": "value_error"
    }
  ]
}
```

---

## Rate Limiting

The API does not currently implement rate limiting. However, the underlying YouTube API and Claude API have their own limits:

- **YouTube Data API**: 10,000 units/day per GCP project
- **Claude API**: Based on your Anthropic plan

---

## OpenAPI Specification

Interactive API documentation is available at:
- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`
- **OpenAPI JSON**: `http://localhost:8000/openapi.json`

---

*Generated by dev-docs skill • YouTube Intelligence Pipeline v1.0.0*
