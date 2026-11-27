#!/usr/bin/env bash
# ==============================================================================
# AutoHeal One-Command Development & Demo Startup
# Starts backend control plane, frontend dashboard, and verifies connectivity.
# Does NOT modify or restart RideNow Redis or PostgreSQL.
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="${ROOT_DIR}/backend"
FRONTEND_DIR="${ROOT_DIR}/frontend"

echo "============================================================"
echo " Starting AutoHeal Autonomous SRE Platform"
echo " Working Directory: ${ROOT_DIR}"
echo "============================================================"

# 1. Check Python virtual environment
if [ ! -d "${BACKEND_DIR}/.venv" ]; then
    echo "[-] Error: Backend virtual environment not found in ${BACKEND_DIR}/.venv"
    echo "    Please create it using: python3 -m venv ${BACKEND_DIR}/.venv && ${BACKEND_DIR}/.venv/bin/pip install -r requirements.txt"
    exit 1
fi

# 2. Check Node & Frontend dependencies
if [ ! -d "${FRONTEND_DIR}/node_modules" ]; then
    echo "[-] Installing frontend dependencies in ${FRONTEND_DIR}..."
    (cd "${FRONTEND_DIR}" && npm install)
fi

# 3. Initialize SQLite Database & Migrations
echo "[+] Initializing AutoHeal database and running migrations..."
(cd "${BACKEND_DIR}" && PYTHONPATH=. .venv/bin/python -c "from app.database.database import init_db; init_db()")

# 4. Start Backend Daemon on port 8000
echo "[+] Starting FastAPI backend on http://127.0.0.1:8000..."
if lsof -i :8000 >/dev/null 2>&1; then
    echo "    Backend port 8000 is already active."
else
    (cd "${BACKEND_DIR}" && PYTHONPATH=. nohup .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 > "${ROOT_DIR}/backend.log" 2>&1 &)
    echo $! > "${ROOT_DIR}/.backend.pid"
fi

# Wait for backend health
echo "[+] Waiting for backend health check..."
for i in {1..20}; do
    if curl -s http://127.0.0.1:8000/health | grep -q "healthy"; then
        echo "    Backend is healthy!"
        break
    fi
    sleep 0.5
done

# 5. Start Frontend Dev Server on port 5173
echo "[+] Starting React + Vite frontend on http://127.0.0.1:5173..."
if lsof -i :5173 >/dev/null 2>&1; then
    echo "    Frontend port 5173 is already active."
else
    (cd "${FRONTEND_DIR}" && nohup npm run dev -- --host 127.0.0.1 --port 5173 > "${ROOT_DIR}/frontend.log" 2>&1 &)
    echo $! > "${ROOT_DIR}/.frontend.pid"
fi

echo "============================================================"
echo " AutoHeal Platform Online & Ready"
echo " Dashboard UI:   http://127.0.0.1:5173"
echo " API Docs:       http://127.0.0.1:8000/docs"
echo " Demo Target:    http://127.0.0.1:8001"
echo " Health Status:  http://127.0.0.1:8000/health"
echo "============================================================"
echo " To stop services gracefully, run: ./scripts/stop.sh"
