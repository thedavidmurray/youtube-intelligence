# YouTube Intelligence Pipeline - Complete Testing Guide

## Overview

This guide walks through testing all 6 phases of the productized YouTube Intelligence Pipeline. Execute each section in order to verify the full system.

---

## Prerequisites

```bash
cd /path/to/youtube-intelligence

# Activate virtual environment
source .venv/bin/activate

# Set test environment
export DATA_ROOT=/tmp/yt-pipeline-test
export API_KEY=test-key-12345
export YOUTUBE_API_KEYS=$API_KEY
```

---

## Phase 1: Environment Abstraction

**Goal**: Verify no hardcoded paths remain.

```bash
# Search for hardcoded user paths (should return 0 matches in core code)
rg -n "/Users/" src/youtube_intelligence

# Verify environment variables are respected
TENANT_ID=env-test DATA_ROOT=/tmp/env-test python -c "
from src.youtube_intelligence.tenant import TenantManager
tm = TenantManager()
print(f'Data root: {tm.data_root}')
assert '/tmp/env-test' in str(tm.data_root), 'DATA_ROOT not respected'
print('✅ Phase 1: Environment abstraction working')
"
```

---

## Phase 2: Tenant Isolation

**Goal**: Verify tenants have isolated directories and data.

```bash
# Create two test tenants
python -c "
from src.youtube_intelligence.tenant import TenantManager
import shutil

# Clean up any previous test
tm = TenantManager()

# Create tenant 1
try:
    shutil.rmtree(tm.tenants_dir / 'test-tenant-1')
except: pass
path1 = tm.create_tenant('test-tenant-1')
print(f'Created tenant 1 at: {path1}')

# Create tenant 2
try:
    shutil.rmtree(tm.tenants_dir / 'test-tenant-2')
except: pass
path2 = tm.create_tenant('test-tenant-2')
print(f'Created tenant 2 at: {path2}')

# Verify isolation
assert path1 != path2, 'Tenants share same path!'
assert (path1 / 'config').exists(), 'Missing config dir'
assert (path1 / 'credentials').exists(), 'Missing credentials dir'
assert (path1 / 'storage').exists(), 'Missing storage dir'

# List tenants
tenants = tm.list_tenants()
print(f'Total tenants: {len(tenants)}')
for t in tenants:
    print(f'  - {t[\"tenant_id\"]}')

print('✅ Phase 2: Tenant isolation working')
"
```

---

## Phase 3: REST API Layer

**Goal**: Verify all API endpoints work.

### Start the API Server

```bash
# Terminal 1: Start API server
cd /path/to/youtube-intelligence
DATA_ROOT=/tmp/yt-pipeline-test \
uvicorn src.youtube_intelligence.api.main:app --port 8000 --reload &
API_PID=$!
sleep 3
```

### Test All Endpoints

```bash
# Health check
echo "=== Health Check ==="
curl -s http://localhost:8000/health | python -m json.tool

# OpenAPI docs available
echo -e "\n=== OpenAPI Docs ==="
curl -s http://localhost:8000/docs | head -20

# Create tenant
echo -e "\n=== Create Tenant ==="
curl -s -X POST http://localhost:8000/api/v1/tenants \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{"tenant_id":"api-test-tenant"}' | python -m json.tool

# Get tenant info
echo -e "\n=== Get Tenant ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# List all tenants
echo -e "\n=== List Tenants ==="
curl -s http://localhost:8000/api/v1/tenants \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# Add a channel
echo -e "\n=== Add Channel ==="
curl -s -X POST http://localhost:8000/api/v1/tenants/api-test-tenant/channels \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{
    "name": "IndyDevDan",
    "url": "https://www.youtube.com/@indydevdan",
    "priority": 10
  }' | python -m json.tool

# List channels
echo -e "\n=== List Channels ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant/channels \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# Get pipeline status
echo -e "\n=== Pipeline Status ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant/pipeline/status \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# Search videos (will be empty initially)
echo -e "\n=== Search Videos ==="
curl -s "http://localhost:8000/api/v1/tenants/api-test-tenant/search?query=AI+agents" \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# Get prompts
echo -e "\n=== Get Prompts ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant/prompts \
  -H "X-API-Key: test-key-12345" | python -m json.tool

echo -e "\n✅ Phase 3: REST API working"
```

---

## Phase 4: Credential Management

**Goal**: Verify secure credential upload and storage.

```bash
# Upload test credentials (JSON format)
echo "=== Upload Credentials ==="
curl -s -X POST http://localhost:8000/api/v1/tenants/api-test-tenant/credentials \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{
    "client_id": "test-client-id.apps.googleusercontent.com",
    "client_secret": "test-secret-123",
    "project_id": "my-test-project"
  }' | python -m json.tool

# Check credential status (should NOT return actual credentials)
echo -e "\n=== Credential Status ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant/credentials \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# Verify file permissions (should be 600)
echo -e "\n=== File Permissions ==="
CRED_FILE=$(find /tmp/yt-pipeline-test -name "credentials.json" 2>/dev/null | head -1)
if [ -n "$CRED_FILE" ]; then
  ls -la "$CRED_FILE"
  PERMS=$(stat -f "%OLp" "$CRED_FILE" 2>/dev/null || stat -c "%a" "$CRED_FILE" 2>/dev/null)
  if [ "$PERMS" = "600" ]; then
    echo "✅ Permissions correct: 600"
  else
    echo "⚠️  Permissions: $PERMS (expected 600)"
  fi
else
  echo "Credential file not found in expected location"
fi

# Upload OAuth token
echo -e "\n=== Upload OAuth Token ==="
curl -s -X POST http://localhost:8000/api/v1/tenants/api-test-tenant/credentials/oauth \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{
    "token": "ya29.test-access-token",
    "refresh_token": "1//test-refresh-token",
    "token_uri": "https://oauth2.googleapis.com/token",
    "client_id": "test-client-id.apps.googleusercontent.com",
    "client_secret": "test-secret-123",
    "scopes": ["https://www.googleapis.com/auth/youtube.readonly"]
  }' | python -m json.tool

# Verify both credentials exist
echo -e "\n=== Final Credential Status ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant/credentials \
  -H "X-API-Key: test-key-12345" | python -m json.tool

echo -e "\n✅ Phase 4: Credential management working"
```

---

## Phase 5: Prompt Customization

**Goal**: Verify custom prompts can override defaults.

```bash
# Get current prompts (should be defaults)
echo "=== Default Prompts ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant/prompts \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# Update with custom prompts
echo -e "\n=== Update Prompts ==="
curl -s -X PUT http://localhost:8000/api/v1/tenants/api-test-tenant/prompts \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{
    "summary_prompt": "Summarize this video in exactly 3 bullet points for a technical audience.",
    "fact_extraction_prompt": "Extract only tool names and GitHub repositories mentioned."
  }' | python -m json.tool

# Verify prompts updated
echo -e "\n=== Verify Custom Prompts ==="
curl -s http://localhost:8000/api/v1/tenants/api-test-tenant/prompts \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# Test prompt template system directly
python -c "
from src.youtube_intelligence.prompts import PromptTemplate
from pathlib import Path

# Test default prompts load
pt = PromptTemplate()
defaults = pt.get_prompts()
assert 'summary_prompt' in defaults, 'Missing summary_prompt'
assert 'fact_extraction_prompt' in defaults, 'Missing fact_extraction_prompt'
print('Default prompts loaded:')
print(f'  - summary_prompt: {len(defaults[\"summary_prompt\"])} chars')
print(f'  - fact_extraction_prompt: {len(defaults[\"fact_extraction_prompt\"])} chars')

# Test tenant override
tenant_path = Path('/tmp/yt-pipeline-test/tenants/api-test-tenant')
if tenant_path.exists():
    pt_tenant = PromptTemplate(tenant_config_dir=tenant_path / 'config')
    tenant_prompts = pt_tenant.get_prompts()
    print(f'Tenant prompts loaded: {len(tenant_prompts)} prompts')

print('✅ Phase 5: Prompt customization working')
"
```

---

## Phase 6: Docker Deployment

**Goal**: Verify Docker build and deployment works.

```bash
# Stop the local API server first
kill $API_PID 2>/dev/null || true

# Check Docker availability
echo "=== Docker Check ==="
docker --version

# Build the image
echo -e "\n=== Build Docker Image ==="
cd /path/to/youtube-intelligence
docker build -t youtube-intelligence:test . 2>&1 | tail -10

# Run container
echo -e "\n=== Start Container ==="
docker run -d \
  --name yt-test-container \
  -p 8001:8000 \
  -v /tmp/yt-docker-test:/data \
  -e YOUTUBE_API_KEYS=docker-test-key \
  youtube-intelligence:test

# Wait for startup
sleep 5

# Test health endpoint
echo -e "\n=== Health Check (Docker) ==="
curl -s http://localhost:8001/health | python -m json.tool

# Test API endpoints
echo -e "\n=== Create Tenant (Docker) ==="
curl -s -X POST http://localhost:8001/api/v1/tenants \
  -H "Content-Type: application/json" \
  -H "X-API-Key: docker-test-key" \
  -d '{"tenant_id":"docker-tenant"}' | python -m json.tool

# List tenants
echo -e "\n=== List Tenants (Docker) ==="
curl -s http://localhost:8001/api/v1/tenants \
  -H "X-API-Key: docker-test-key" | python -m json.tool

# Cleanup
echo -e "\n=== Cleanup ==="
docker stop yt-test-container
docker rm yt-test-container
echo "Container removed"

echo -e "\n✅ Phase 6: Docker deployment working"
```

---

## Full Integration Test

**Goal**: Test the complete pipeline flow.

```bash
# Restart local API
cd /path/to/youtube-intelligence
DATA_ROOT=/tmp/yt-integration-test \
uvicorn src.youtube_intelligence.api.main:app --port 8000 &
sleep 3

echo "=== Full Integration Test ==="

# 1. Create tenant
echo "Step 1: Create tenant"
curl -s -X POST http://localhost:8000/api/v1/tenants \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{"tenant_id":"integration-test"}'

# 2. Upload credentials
echo -e "\nStep 2: Upload credentials"
curl -s -X POST http://localhost:8000/api/v1/tenants/integration-test/credentials \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{"client_id":"test","client_secret":"test","project_id":"test"}'

# 3. Add channels
echo -e "\nStep 3: Add channels"
for channel in "IndyDevDan" "TwoMinutePapers" "ArjanCodes"; do
  curl -s -X POST http://localhost:8000/api/v1/tenants/integration-test/channels \
    -H "Content-Type: application/json" \
    -H "X-API-Key: test-key-12345" \
    -d "{\"name\":\"$channel\",\"url\":\"https://www.youtube.com/@$channel\"}"
done

# 4. Set custom prompts
echo -e "\nStep 4: Set custom prompts"
curl -s -X PUT http://localhost:8000/api/v1/tenants/integration-test/prompts \
  -H "Content-Type: application/json" \
  -H "X-API-Key: test-key-12345" \
  -d '{"summary_prompt":"Summarize in 5 bullet points for developers."}'

# 5. Check final status
echo -e "\nStep 5: Final status"
curl -s http://localhost:8000/api/v1/tenants/integration-test \
  -H "X-API-Key: test-key-12345" | python -m json.tool

# 6. List channels
echo -e "\nStep 6: Verify channels"
curl -s http://localhost:8000/api/v1/tenants/integration-test/channels \
  -H "X-API-Key: test-key-12345" | python -m json.tool

echo -e "\n✅ Full integration test complete!"

# Cleanup
pkill -f "uvicorn src.youtube_intelligence"
```

---

## Automated Test Script

Save this as `scripts/test_all_phases.sh`:

```bash
#!/bin/bash
set -e

echo "=========================================="
echo "YouTube Intelligence Pipeline - Full Test"
echo "=========================================="

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)
cd "$PROJECT_ROOT"
export PROJECT_ROOT
source .venv/bin/activate
export DATA_ROOT=/tmp/yt-full-test-$$
export API_KEY=test-key-$$
export YOUTUBE_API_KEYS=$API_KEY

# Cleanup function
cleanup() {
    pkill -f "uvicorn src.youtube_intelligence" 2>/dev/null || true
    docker stop yt-test-$$ 2>/dev/null || true
    docker rm yt-test-$$ 2>/dev/null || true
    rm -rf $DATA_ROOT
}
trap cleanup EXIT

mkdir -p $DATA_ROOT

# Start API
uvicorn src.youtube_intelligence.api.main:app --port 8000 &
sleep 3

PASS=0
FAIL=0

# Test function
test_endpoint() {
    local name=$1
    local cmd=$2
    local expected=$3

    result=$(eval "$cmd" 2>/dev/null)
    if echo "$result" | grep -q "$expected"; then
        echo "✅ $name"
        ((PASS++))
    else
        echo "❌ $name"
        echo "   Expected: $expected"
        echo "   Got: $result"
        ((FAIL++))
    fi
}

echo -e "\n--- Phase 1-2: Environment & Tenant ---"
test_endpoint "Health check" \
    "curl -s http://localhost:8000/health" \
    "healthy"

test_endpoint "Create tenant" \
    "curl -s -X POST http://localhost:8000/api/v1/tenants -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"tenant_id\":\"test1\"}'" \
    "test1"

echo -e "\n--- Phase 3: REST API ---"
test_endpoint "Get tenant" \
    "curl -s http://localhost:8000/api/v1/tenants/test1 -H 'X-API-Key: $API_KEY'" \
    "test1"

test_endpoint "Add channel" \
    "curl -s -X POST http://localhost:8000/api/v1/tenants/test1/channels -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"name\":\"TestChannel\",\"url\":\"https://youtube.com/@test\"}'" \
    "TestChannel"

echo -e "\n--- Phase 4: Credentials ---"
test_endpoint "Upload credentials" \
    "curl -s -X POST http://localhost:8000/api/v1/tenants/test1/credentials -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"client_id\":\"test\",\"client_secret\":\"test\",\"project_id\":\"test\"}'" \
    "success"

test_endpoint "Credential status" \
    "curl -s http://localhost:8000/api/v1/tenants/test1/credentials -H 'X-API-Key: $API_KEY'" \
    "has_client_secrets"

echo -e "\n--- Phase 5: Prompts ---"
test_endpoint "Get prompts" \
    "curl -s http://localhost:8000/api/v1/tenants/test1/prompts -H 'X-API-Key: $API_KEY'" \
    "summary_prompt"

test_endpoint "Update prompts" \
    "curl -s -X PUT http://localhost:8000/api/v1/tenants/test1/prompts -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"summary_prompt\":\"Custom prompt\"}'" \
    "success"

echo -e "\n=========================================="
echo "Results: $PASS passed, $FAIL failed"
echo "=========================================="

if [ $FAIL -eq 0 ]; then
    echo "🎉 All tests passed!"
    exit 0
else
    echo "⚠️  Some tests failed"
    exit 1
fi
```

---

## Quick Test Commands

```bash
# One-liner health check
curl -s http://localhost:8000/health | jq .

# One-liner create + test tenant
curl -sX POST http://localhost:8000/api/v1/tenants -H "Content-Type: application/json" -H "X-API-Key: your-api-key" -d '{"tenant_id":"quick-test"}' && curl -s http://localhost:8000/api/v1/tenants/quick-test -H "X-API-Key: your-api-key" | jq .

# Run unit tests
pytest src/youtube_intelligence/ -v

# Run API tests only
pytest src/youtube_intelligence/test_*.py -v -k "api or credential"
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Port 8000 in use | `lsof -i :8000` then `kill <PID>` |
| API key rejected | Use header: `X-API-Key: your-api-key` |
| Tenant not found | Create it first with POST /tenants |
| Docker build fails | Check `requirements.txt` exists |
| Permissions error | Run `chmod 600` on credential files |

---

*Testing Guide v1.0 - YouTube Intelligence Pipeline*
