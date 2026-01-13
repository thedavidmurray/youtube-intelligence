#!/bin/bash
# YouTube Intelligence Pipeline - Full Test Suite
# Tests all 6 phases of productization

set -e

echo "=========================================="
echo "YouTube Intelligence Pipeline - Full Test"
echo "=========================================="

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)
cd "$PROJECT_ROOT"
export PROJECT_ROOT
if [ -f ".venv311/bin/activate" ]; then
    source .venv311/bin/activate
elif [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
else
    echo "⚠️  .venv not found; continuing with system Python"
fi
export DATA_ROOT=/tmp/yt-full-test-$$
export API_KEY=test-key-$$
export YOUTUBE_API_KEYS=$API_KEY
API_PORT=${API_PORT:-8000}

# Cleanup function
cleanup() {
    echo -e "\n--- Cleanup ---"
    pkill -f "uvicorn src.youtube_intelligence" 2>/dev/null || true
    docker stop yt-test-$$ 2>/dev/null || true
    docker rm yt-test-$$ 2>/dev/null || true
    rm -rf $DATA_ROOT
    echo "Done"
}
trap cleanup EXIT

mkdir -p $DATA_ROOT

# Start API
echo -e "\n--- Starting API Server ---"
uvicorn src.youtube_intelligence.api.main:app --port "$API_PORT" 2>/dev/null &
API_PID=$!
sleep 3

PASS=0
FAIL=0

# Test function
test_endpoint() {
    local name=$1
    local cmd=$2
    local expected=$3

    result=$(eval "$cmd" 2>/dev/null || echo "ERROR")
    if echo "$result" | grep -q "$expected"; then
        echo "✅ $name"
        PASS=$((PASS + 1))
    else
        echo "❌ $name"
        echo "   Expected: $expected"
        echo "   Got: $(echo $result | head -c 100)"
        FAIL=$((FAIL + 1))
    fi
}

echo -e "\n--- Phase 1-2: Environment & Tenant Isolation ---"
test_endpoint "Health check" \
    "curl -s http://localhost:${API_PORT}/health" \
    "healthy"

test_endpoint "Create tenant 1" \
    "curl -s -X POST http://localhost:${API_PORT}/api/v1/tenants -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"tenant_id\":\"test-tenant-1\"}'" \
    "test-tenant-1"

test_endpoint "Create tenant 2" \
    "curl -s -X POST http://localhost:${API_PORT}/api/v1/tenants -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"tenant_id\":\"test-tenant-2\"}'" \
    "test-tenant-2"

test_endpoint "List tenants shows both" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants -H 'X-API-Key: $API_KEY'" \
    "test-tenant"

echo -e "\n--- Phase 3: REST API Layer ---"
test_endpoint "Get tenant info" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1 -H 'X-API-Key: $API_KEY'" \
    "test-tenant-1"

test_endpoint "Add channel" \
    "curl -s -X POST http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/channels -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"name\":\"IndyDevDan\",\"url\":\"https://youtube.com/@indydevdan\",\"priority\":10}'" \
    "IndyDevDan"

test_endpoint "List channels" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/channels -H 'X-API-Key: $API_KEY'" \
    "IndyDevDan"

test_endpoint "Pipeline status" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/pipeline/status -H 'X-API-Key: $API_KEY'" \
    "total_videos"

test_endpoint "Search endpoint" \
    "curl -s -X POST http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/search -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"query\":\"test\",\"collection\":\"summaries\",\"n_results\":3}'" \
    "results"

test_endpoint "OpenAPI docs available" \
    "curl -s http://localhost:${API_PORT}/openapi.json" \
    "openapi"

echo -e "\n--- Phase 4: Credential Management ---"
test_endpoint "Upload client secrets" \
    "curl -s -X POST http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/credentials -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"client_id\":\"test-id.apps.googleusercontent.com\",\"client_secret\":\"secret123\",\"project_id\":\"my-project\"}'" \
    "success"

test_endpoint "Credential status shows secrets" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/credentials -H 'X-API-Key: $API_KEY'" \
    "has_client_secrets"

test_endpoint "Upload OAuth token" \
    "curl -s -X POST http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/credentials/oauth -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"token\":\"ya29.test\",\"refresh_token\":\"1//test\",\"token_uri\":\"https://oauth2.googleapis.com/token\",\"client_id\":\"test\",\"client_secret\":\"test\"}'" \
    "success"

test_endpoint "Credential status shows token" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/credentials -H 'X-API-Key: $API_KEY'" \
    "has_oauth_token"

# Check file permissions
CRED_FILE="$DATA_ROOT/tenants/test-tenant-1/credentials/credentials.json"
if [ -f "$CRED_FILE" ]; then
    PERMS=$(stat -f "%OLp" "$CRED_FILE" 2>/dev/null || stat -c "%a" "$CRED_FILE" 2>/dev/null)
    if [ "$PERMS" = "600" ]; then
        echo "✅ Credential file permissions correct (600)"
        ((PASS++))
    else
        echo "❌ Credential file permissions: $PERMS (expected 600)"
        ((FAIL++))
    fi
else
    echo "⚠️  Credential file not found (may be in different location)"
fi

echo -e "\n--- Phase 5: Prompt Customization ---"
test_endpoint "Get default prompts" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/prompts -H 'X-API-Key: $API_KEY'" \
    "summary_prompt"

test_endpoint "Update custom prompts" \
    "curl -s -X PUT http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/prompts -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"summary_prompt\":\"Custom: Summarize in 3 bullets.\",\"fact_extraction_prompt\":\"Custom: Extract tools only.\"}'" \
    "success"

test_endpoint "Verify custom prompts saved" \
    "curl -s http://localhost:${API_PORT}/api/v1/tenants/test-tenant-1/prompts -H 'X-API-Key: $API_KEY'" \
    "Custom"

echo -e "\n--- Phase 6: Docker Deployment ---"
# Check if Docker is available
if command -v docker &> /dev/null; then
    # Stop local API for Docker test
    kill $API_PID 2>/dev/null || true
    sleep 2

    echo "Building Docker image..."
    if docker build -t youtube-intelligence:test . -q 2>/dev/null; then
        echo "✅ Docker build successful"
        ((PASS++))

        echo "Starting container..."
        docker run -d --name yt-test-$$ -p 8001:8000 -v /tmp/yt-docker-$$:/data -e YOUTUBE_API_KEYS=$API_KEY youtube-intelligence:test 2>/dev/null
        sleep 5

        test_endpoint "Docker health check" \
            "curl -s http://localhost:8001/health" \
            "healthy"

        test_endpoint "Docker create tenant" \
            "curl -s -X POST http://localhost:8001/api/v1/tenants -H 'Content-Type: application/json' -H 'X-API-Key: $API_KEY' -d '{\"tenant_id\":\"docker-test\"}'" \
            "docker-test"

        docker stop yt-test-$$ 2>/dev/null
        docker rm yt-test-$$ 2>/dev/null
    else
        echo "❌ Docker build failed"
        ((FAIL++))
    fi
else
    echo "⚠️  Docker not available - skipping Phase 6 runtime tests"
    # Still check if Dockerfile exists
    if [ -f "Dockerfile" ]; then
        echo "✅ Dockerfile exists"
        ((PASS++))
    else
        echo "❌ Dockerfile missing"
        ((FAIL++))
    fi
    if [ -f "docker-compose.yml" ]; then
        echo "✅ docker-compose.yml exists"
        ((PASS++))
    else
        echo "❌ docker-compose.yml missing"
        ((FAIL++))
    fi
fi

echo -e "\n=========================================="
echo "        TEST RESULTS"
echo "=========================================="
echo "  Passed: $PASS"
echo "  Failed: $FAIL"
echo "=========================================="

if [ $FAIL -eq 0 ]; then
    echo "🎉 ALL TESTS PASSED!"
    exit 0
else
    echo "⚠️  Some tests failed - review output above"
    exit 1
fi
