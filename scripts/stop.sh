#!/usr/bin/env bash
# ==============================================================================
# AutoHeal Graceful Shutdown Script
# Stops AutoHeal control plane and frontend processes cleanly.
# Does NOT stop or modify RideNow Redis or PostgreSQL.
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[+] Stopping AutoHeal frontend on port 5173..."
if [ -f "${ROOT_DIR}/.frontend.pid" ]; then
    PID=$(cat "${ROOT_DIR}/.frontend.pid")
    if ps -p "$PID" >/dev/null 2>&1; then
        kill "$PID" || true
    fi
    rm -f "${ROOT_DIR}/.frontend.pid"
fi
# Secondary cleanup by port
lsof -ti :5173 | xargs kill -9 2>/dev/null || true

echo "[+] Stopping AutoHeal backend on port 8000..."
if [ -f "${ROOT_DIR}/.backend.pid" ]; then
    PID=$(cat "${ROOT_DIR}/.backend.pid")
    if ps -p "$PID" >/dev/null 2>&1; then
        kill "$PID" || true
    fi
    rm -f "${ROOT_DIR}/.backend.pid"
fi
# Secondary cleanup by port
lsof -ti :8000 | xargs kill -9 2>/dev/null || true

# Clear any lingering demo failure flag
rm -f /tmp/autoheal_demo_recovery_failure.flag

echo "[✓] AutoHeal control plane and frontend shut down cleanly."
