#!/bin/bash
set -e

echo "=== YouTube Intelligence Pipeline - Container Initialization ==="

# Ensure data directories exist with correct permissions
echo "Creating data directories..."
mkdir -p /data/tenants
mkdir -p /data/shared
mkdir -p /app/logs

# Copy default prompts if not present
if [ ! -f /data/shared/default_prompts.yaml ]; then
    echo "Copying default prompts to /data/shared/..."
    cp /app/data/shared/default_prompts.yaml /data/shared/
fi

# Copy example prompts if present in the image
if [ ! -f /data/shared/prompts.example.yaml ]; then
    if [ -f /app/data/shared/prompts.example.yaml ]; then
        echo "Copying example prompts to /data/shared/..."
        cp /app/data/shared/prompts.example.yaml /data/shared/
    else
        echo "No prompts.example.yaml bundled; skipping."
    fi
fi

# Verify Python environment
echo "Python version: $(python --version)"
echo "Python path: $PYTHONPATH"
echo "Data root: $DATA_ROOT"

# Test imports
echo "Testing critical imports..."
python -c "
import sys
sys.path.insert(0, '/app')
try:
    from src.youtube_intelligence.api.main import app
    print('✓ API module imports OK')
except ImportError as e:
    print(f'✗ API import failed: {e}')
    sys.exit(1)
"

# Check if running as API or worker
if [[ "$1" == "celery" ]]; then
    echo "Starting Celery worker..."
elif [[ "$1" == "uvicorn" ]]; then
    echo "Starting FastAPI server..."
    echo "Listening on http://0.0.0.0:8000"
fi

echo "=== Initialization complete. Starting application... ==="
echo ""

# Execute the main command
exec "$@"
