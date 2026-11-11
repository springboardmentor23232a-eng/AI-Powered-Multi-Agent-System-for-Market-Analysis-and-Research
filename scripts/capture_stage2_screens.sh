#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DIR"

# Kill any stale servers on ports 8001 and 5173
fuser -k 8001/tcp 2>/dev/null || true
fuser -k 5173/tcp 2>/dev/null || true

# Seed the demo data through the real pipeline (synthetic provider)
PYTHONPATH=backend DATABASE_URL="postgresql+psycopg2://chandu@/veritas_test?host=/tmp&port=5433" .venv/bin/python scripts/seed_demo_real_pipeline.py

# Start backend on 8001 with synthetic provider
DATA_PROVIDER=synthetic NEWS_PROVIDER=synthetic DATABASE_URL="postgresql+psycopg2://chandu@/veritas_test?host=/tmp&port=5433" PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 &
BACKEND_PID=$!

# Build frontend targeting port 8001
cd frontend
VITE_API_URL=http://127.0.0.1:8001 npm run build
npx vite preview --host 127.0.0.1 --port 5173 &
FRONTEND_PID=$!
cd "$DIR"

cleanup() {
  echo "Cleaning up processes..."
  kill -9 $BACKEND_PID 2>/dev/null || true
  kill -9 $FRONTEND_PID 2>/dev/null || true
  fuser -k 8001/tcp 2>/dev/null || true
  fuser -k 5173/tcp 2>/dev/null || true
}
trap cleanup EXIT

echo "Waiting for services to become healthy..."
for i in {1..30}; do
  if curl -s http://127.0.0.1:8001/docs >/dev/null 2>&1 && curl -s http://127.0.0.1:5173/ >/dev/null 2>&1; then
    echo "Services ready after $i seconds!"
    break
  fi
  sleep 1
done

# Run Electron screenshotter
env -u ELECTRON_RUN_AS_NODE /usr/lib/electron39/electron --no-sandbox --ozone-platform=headless --disable-gpu /tmp/capture_all_panels.js

echo "All done!"
