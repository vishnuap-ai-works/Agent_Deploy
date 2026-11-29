#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"
REQ_FILE="$SCRIPT_DIR/requirements.txt"
STAMP_FILE="$VENV_DIR/.requirements.stamp"

find_python() {
    for candidate in \
        python3.13 \
        python3.12 \
        python3.11 \
        python3.10 \
        python3 \
        /opt/homebrew/bin/python3.13 \
        /opt/homebrew/bin/python3.12 \
        /opt/homebrew/bin/python3.11 \
        /opt/homebrew/bin/python3.10 \
        /opt/homebrew/bin/python3 \
        /usr/local/bin/python3.13 \
        /usr/local/bin/python3.12 \
        /usr/local/bin/python3.11 \
        /usr/local/bin/python3.10 \
        /usr/local/bin/python3
    do
        if command -v "$candidate" >/dev/null 2>&1; then
            if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
                command -v "$candidate"
                return 0
            fi
        elif [ -x "$candidate" ]; then
            if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
                echo "$candidate"
                return 0
            fi
        fi
    done
    return 1
}

if [ ! -f "$REQ_FILE" ]; then
    echo "Error: requirements.txt not found at $REQ_FILE" >&2
    exit 1
fi

if [ ! -f "$SCRIPT_DIR/.env" ] && [ -f "$SCRIPT_DIR/.env.example" ]; then
    cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
    echo "Created frontend/.env from frontend/.env.example"
fi

if [ ! -x "$VENV_DIR/bin/python" ]; then
    PYTHON_BIN="$(find_python || true)"
    if [ -z "$PYTHON_BIN" ]; then
        echo "Error: Python 3.10 or newer is required, but was not found." >&2
        exit 1
    fi
    echo "Creating frontend virtual environment at $VENV_DIR using $PYTHON_BIN..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

REQ_HASH="$(cksum "$REQ_FILE" | awk '{print $1 "-" $2}')"
NEEDS_INSTALL=0

if ! "$VENV_DIR/bin/python" -c "import streamlit, httpx, dotenv" >/dev/null 2>&1; then
    NEEDS_INSTALL=1
elif [ ! -f "$STAMP_FILE" ] || [ "$(cat "$STAMP_FILE")" != "$REQ_HASH" ]; then
    NEEDS_INSTALL=1
fi

if [ "$NEEDS_INSTALL" -eq 1 ]; then
    echo "Installing frontend packages from requirements.txt..."
    "$VENV_DIR/bin/python" -m pip install --upgrade pip
    "$VENV_DIR/bin/pip" install -r "$REQ_FILE"
    printf '%s\n' "$REQ_HASH" > "$STAMP_FILE"
else
    echo "Frontend virtual environment and packages already exist; skipping install."
fi

SERVER_ADDRESS="${STREAMLIT_SERVER_ADDRESS:-}"
SERVER_PORT="${STREAMLIT_SERVER_PORT:-}"
if [ -f "$SCRIPT_DIR/.env" ]; then
    if [ -z "$SERVER_ADDRESS" ]; then
        SERVER_ADDRESS="$(awk -F= '/^[[:space:]]*STREAMLIT_SERVER_ADDRESS[[:space:]]*=/{gsub(/[[:space:]]/, "", $2); print $2}' "$SCRIPT_DIR/.env" | tail -n 1 || true)"
    fi
    if [ -z "$SERVER_PORT" ]; then
        SERVER_PORT="$(awk -F= '/^[[:space:]]*STREAMLIT_SERVER_PORT[[:space:]]*=/{gsub(/[[:space:]]/, "", $2); print $2}' "$SCRIPT_DIR/.env" | tail -n 1 || true)"
    fi
fi
SERVER_ADDRESS="${SERVER_ADDRESS:-0.0.0.0}"
SERVER_PORT="${SERVER_PORT:-8501}"

while curl -s -o /dev/null "http://127.0.0.1:${SERVER_PORT}/" 2>/dev/null; do
    echo "Port $SERVER_PORT is busy; trying $((SERVER_PORT + 1))..."
    SERVER_PORT=$((SERVER_PORT + 1))
done

echo "Starting Streamlit frontend service on http://127.0.0.1:$SERVER_PORT..."
exec "$VENV_DIR/bin/python" -m streamlit run "$SCRIPT_DIR/app.py" \
    --server.address "$SERVER_ADDRESS" \
    --server.port "$SERVER_PORT" \
    --server.headless true \
    --browser.gatherUsageStats false "$@"
