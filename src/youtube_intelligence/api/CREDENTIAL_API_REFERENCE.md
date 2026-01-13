# Credential Management API - Quick Reference

## Base URL
```
http://localhost:8000/api/v1/tenants/{tenant_id}/credentials
```

## Authentication
All endpoints require `X-API-Key` header:
```bash
-H "X-API-Key: your-api-key"
```

## Endpoints

### 📤 Upload Client Secrets
**POST** `/api/v1/tenants/{tenant_id}/credentials`

Upload GCP OAuth 2.0 client secrets (credentials.json).

**Request**:
```bash
curl -X POST "http://localhost:8000/api/v1/tenants/my-tenant/credentials" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "client_id": "your-client-id.apps.googleusercontent.com",
    "client_secret": "your-client-secret",
    "project_id": "your-project-id",
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token"
  }'
```

**Response** (201):
```json
{
  "status": "success",
  "message": "Client secrets uploaded successfully",
  "credential_type": "client_secrets",
  "file_path": "/data/tenants/my-tenant/credentials/credentials.json"
}
```

---

### 📤 Upload OAuth Token
**POST** `/api/v1/tenants/{tenant_id}/credentials/oauth`

Upload OAuth access/refresh token (youtube_token.json).

**Request**:
```bash
curl -X POST "http://localhost:8000/api/v1/tenants/my-tenant/credentials/oauth" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "token": "ya29.a0...",
    "refresh_token": "1//0...",
    "token_uri": "https://oauth2.googleapis.com/token",
    "client_id": "your-client-id.apps.googleusercontent.com",
    "client_secret": "your-client-secret",
    "scopes": ["https://www.googleapis.com/auth/youtube.readonly"]
  }'
```

**Response** (201):
```json
{
  "status": "success",
  "message": "OAuth token uploaded successfully",
  "credential_type": "oauth_token",
  "file_path": "/data/tenants/my-tenant/credentials/youtube_token.json"
}
```

---

### 🔍 Check Credential Status
**GET** `/api/v1/tenants/{tenant_id}/credentials`

Check which credentials exist (safe - doesn't expose contents).

**Request**:
```bash
curl "http://localhost:8000/api/v1/tenants/my-tenant/credentials" \
  -H "X-API-Key: your-api-key"
```

**Response** (200):
```json
{
  "tenant_id": "my-tenant",
  "has_client_secrets": true,
  "has_oauth_token": true,
  "client_secrets_path": "/data/tenants/my-tenant/credentials/credentials.json",
  "oauth_token_path": "/data/tenants/my-tenant/credentials/youtube_token.json"
}
```

---

### 🗑️ Delete Credentials
**DELETE** `/api/v1/tenants/{tenant_id}/credentials`

Delete all credentials for a tenant (irreversible).

**Request**:
```bash
curl -X DELETE "http://localhost:8000/api/v1/tenants/my-tenant/credentials" \
  -H "X-API-Key: your-api-key"
```

**Response** (200):
```json
{
  "status": "success",
  "message": "Credentials deleted successfully",
  "deleted_client_secrets": true,
  "deleted_oauth_token": true
}
```

---

## Common Response Codes

| Code | Meaning | Description |
|------|---------|-------------|
| 200 | OK | Request successful |
| 201 | Created | Credential uploaded successfully |
| 400 | Bad Request | Invalid credential format or data |
| 401 | Unauthorized | Missing or invalid API key |
| 404 | Not Found | Tenant does not exist |
| 500 | Server Error | Unexpected server error |

---

## Error Response Format

```json
{
  "detail": "Error description",
  "error_code": "ERROR_CODE",
  "timestamp": "2026-01-12T10:00:00Z"
}
```

---

## Security Notes

### ✅ What's Secure
- Credentials stored with 0o600 permissions (owner read/write only)
- Credentials NEVER exposed in API responses
- Status endpoint only returns boolean flags
- File paths validated to prevent directory traversal
- All operations require authentication

### ⚠️ Important
- Deleting credentials is irreversible
- Client secrets must be obtained from Google Cloud Console
- OAuth tokens must be obtained through user authorization flow
- Store your API keys securely (never commit to version control)

---

## Setup Workflow

### 1. Get GCP Credentials
1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create/select a project
3. Enable YouTube Data API v3
4. Create OAuth 2.0 credentials
5. Download credentials.json

### 2. Upload to API
```bash
# Upload client secrets
curl -X POST "http://localhost:8000/api/v1/tenants/my-tenant/credentials" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d @credentials.json
```

### 3. Authorize User (Outside API)
Run OAuth flow to get user authorization and obtain token.

### 4. Upload Token
```bash
# Upload OAuth token
curl -X POST "http://localhost:8000/api/v1/tenants/my-tenant/credentials/oauth" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d @youtube_token.json
```

### 5. Verify
```bash
# Check both credentials are present
curl "http://localhost:8000/api/v1/tenants/my-tenant/credentials" \
  -H "X-API-Key: your-api-key"
```

Note: Credential file paths are redacted by default. Set `EXPOSE_CREDENTIAL_PATHS=true`
to include absolute paths in responses.

---

## Python Client Example

```python
import requests

BASE_URL = "http://localhost:8000/api/v1"
API_KEY = "your-api-key"
TENANT_ID = "my-tenant"

headers = {
    "Content-Type": "application/json",
    "X-API-Key": API_KEY
}

# Upload client secrets
with open("credentials.json") as f:
    client_secrets = json.load(f)

response = requests.post(
    f"{BASE_URL}/tenants/{TENANT_ID}/credentials",
    headers=headers,
    json=client_secrets
)
print(f"Upload status: {response.json()['status']}")

# Check credential status
response = requests.get(
    f"{BASE_URL}/tenants/{TENANT_ID}/credentials",
    headers=headers
)
status = response.json()
print(f"Has client secrets: {status['has_client_secrets']}")
print(f"Has OAuth token: {status['has_oauth_token']}")
```

---

## Testing

### Run Unit Tests
```bash
cd /path/to/youtube-intelligence
.venv/bin/python -m pytest src/youtube_intelligence/test_credentials.py -v
```

### Manual Testing
```bash
# Set test environment
export DATA_ROOT=/tmp/yt-test

# Start API server
.venv/bin/python -m uvicorn src.youtube_intelligence.api.main:app --port 8000

# In another terminal, run tests
curl -X POST http://localhost:8000/api/v1/tenants \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"tenant_id":"test-tenant"}'

curl -X POST http://localhost:8000/api/v1/tenants/test-tenant/credentials \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{"client_id":"test","client_secret":"secret","project_id":"test-project"}'
```

---

## Documentation

- **Full API Docs**: http://localhost:8000/docs
- **OpenAPI Spec**: http://localhost:8000/openapi.json
- **Implementation Summary**: `PHASE4_IMPLEMENTATION_SUMMARY.md`

---

**Last Updated**: January 12, 2026
**API Version**: 1.0.0
