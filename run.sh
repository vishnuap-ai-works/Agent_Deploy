#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FRONTEND_DIR="$SCRIPT_DIR/frontend"

API_PORT="${API_PORT:-}"
if [ -z "$API_PORT" ] && [ -f "$BACKEND_DIR/.env" ]; then
    API_PORT="$(awk -F= '/^[[:space:]]*API_PORT[[:space:]]*=/{gsub(/[[:space:]]/, "", $2); print $2}' "$BACKEND_DIR/.env" | tail -n 1 || true)"
fi
API_PORT="${API_PORT:-8001}"

while curl -sf "http://127.0.0.1:${API_PORT}/" >/dev/null 2>&1 || curl -s -o /dev/null "http://127.0.0.1:${API_PORT}/" 2>/dev/null; do
    echo "Port $API_PORT is busy; trying $((API_PORT + 1))..."
    API_PORT=$((API_PORT + 1))
done
export API_PORT

BACKEND_PID=""
FRONTEND_PID=""
cleanup() {
    if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
        echo "Stopping frontend service (PID $FRONTEND_PID)..."
        kill "$FRONTEND_PID" 2>/dev/null || true
        wait "$FRONTEND_PID" 2>/dev/null || true
    fi
    if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo "Stopping FastAPI backend (PID $BACKEND_PID)..."
        kill "$BACKEND_PID" 2>/dev/null || true
        wait "$BACKEND_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

sh "$BACKEND_DIR/run.sh" &
BACKEND_PID=$!

echo "Waiting for FastAPI backend on http://127.0.0.1:$API_PORT..."
READY=0
i=0
while [ "$i" -lt 120 ]; do
    if curl -sf "http://127.0.0.1:${API_PORT}/openapi.json" >/dev/null 2>&1; then
        READY=1
        break
    fi
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo "Error: Backend service exited before becoming ready." >&2
        exit 1
    fi
    i=$((i + 1))
    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "Error: Backend service did not respond at http://127.0.0.1:${API_PORT}/openapi.json in time." >&2
    exit 1
fi

export BACKEND_URL="${BACKEND_URL:-http://127.0.0.1:$API_PORT}"
sh "$FRONTEND_DIR/run.sh" "$@" &
FRONTEND_PID=$!
wait "$FRONTEND_PID"
