#!/bin/bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)
cd "$PROJECT_ROOT"
export PROJECT_ROOT

VENV_DIR="${VENV_DIR:-.venv}"

if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "Created .env from .env.example"
    else
        echo "Missing .env.example; aborting."
        exit 1
    fi
fi

pick_python() {
    if command -v python3.11 >/dev/null 2>&1; then
        echo "python3.11"
        return 0
    fi
    if command -v python3 >/dev/null 2>&1; then
        echo "python3"
        return 0
    fi
    return 1
}

PYTHON_BIN=$(pick_python || true)
if [ -z "$PYTHON_BIN" ]; then
    echo "Python not found (need python3.11 or python3)."
    exit 1
fi

if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment at $VENV_DIR..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

source "$VENV_DIR/bin/activate"

if [[ "${1:-}" == "--interactive" ]]; then
    set_env_value() {
        local key="$1"
        local value="$2"
        if grep -q "^${key}=" .env; then
            local escaped
            escaped=$(printf '%s' "$value" | sed 's/[&/]/\\&/g')
            sed -i.bak "s/^${key}=.*/${key}=${escaped}/" .env && rm -f .env.bak
        else
            echo "${key}=${value}" >> .env
        fi
    }

    get_env_value() {
        local key="$1"
        grep -E "^${key}=" .env | tail -n 1 | cut -d= -f2-
    }

    echo "Interactive setup (press Enter to keep current value):"
    for key in YOUTUBE_API_KEYS ANTHROPIC_API_KEY DATA_ROOT VAULT_ROOT TENANT_ID; do
        current=$(get_env_value "$key")
        read -r -p "$key [$current]: " input
        if [ -n "$input" ]; then
            set_env_value "$key" "$input"
        fi
    done
fi

echo "Installing dependencies..."
pip install -r requirements.txt

echo ""
echo "Bootstrap complete."
echo "Next steps:"
echo "  1) Edit .env if needed"
echo "  2) Start the API: make dev"
echo "  3) Create a tenant: make tenant"
echo "  4) Add a channel: make channel"
