#!/bin/bash

echo "🚀 Starting Leanext RAG FastAPI Backend..."

# Render provides PORT automatically; fall back to 8000 for local debugging
PORT=${PORT:-8000}

# Use Gunicorn with Uvicorn workers → production safe & Render recommended
exec gunicorn app.main:app \
    --workers 1 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:$PORT \
    --timeout 180 \
    --log-level info
